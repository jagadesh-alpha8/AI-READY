"""Edge shapes, offline: the whole chain on assessments in extreme shapes, with a stand-in model that checks every
request before it answers and fails the way a real model does. No network, no model calls.

Run 4 on live found one bug a day in the writing stages (1-3 Dec 2026): an empty list in a response format (400 Bad
Request), a pillar too big for one reply (cut off at the output allowance), pillars 8 and 9 short of calls. All
three are visible before any model answers, in the request itself or in how the calls are shared out, so they can be
found here, on shapes run 4 never had:

- every practice evidenced, one practice open in each pillar, and none evidenced (no quotation anywhere);
- a writer that leaves out the dimension summaries until it is asked one dimension at a time (the #158 shape);
- a writer that leaves out every other practice in any request covering more than one dimension;
- replies cut off whenever a request asks for more than a few entries (the #154 shape, in every stage at once);
- a model that never answers in the right shape, and one whose requests keep failing;
- long documents (long passages and quotations).

For each: the assessment, then the explanations, the next steps and the plan as the live jobs run them, then the
readiness check, every report and every duration on "Choose a pace". Every request must pass request_problems()
(the response format as Claude would receive it); every job must complete; every practice must end with text
(written or plain); every pillar with open practices must get tasks; the calls must stay inside each stage's cap.
"""
import json
from types import SimpleNamespace

from django.test import SimpleTestCase, override_settings
from rest_framework.test import APITestCase

from apps.extraction.services.anthropic_client import json_output_schema

from . import test_product_flow as flow
from .capability import next_steps as ns
from .capability import transformation_plan as tp
from .capability.engine import release
from .models import CapabilityExecution, CapabilityTransformationPlan

CUT_OFF = 'cut_off'
# A request's prompt and content together, in characters: about 150,000 tokens at three characters a token, well
# inside Claude's context window. Nothing the writers send should come near it; one that does has stopped trimming.
MAX_REQUEST_CHARS = 450_000
FAILED = 'failed'


# ---------------------------------------------------------------- the request check

def request_problems(schema):
    """What would make Claude refuse this response format (anthropic_client.json_output_schema converts it first):
    an empty enum (3 Dec 2026, run 4: 400 Bad Request), a required field that is not a property (no answer could
    satisfy it), or a schema that is not valid JSON Schema at all."""
    from jsonschema import Draft202012Validator
    from jsonschema.exceptions import SchemaError
    sent = json_output_schema(schema)
    problems = []

    def walk(node, path):
        if isinstance(node, dict):
            if node.get('enum') == []:
                problems.append(f'{path or "/"}: empty enum')
            missing = set(node.get('required') or []) - set(node.get('properties') or {})
            if missing:
                problems.append(f'{path or "/"}: required but not a property: {sorted(missing)}')
            for key, value in node.items():
                walk(value, f'{path}/{key}')
        elif isinstance(node, list):
            for n, value in enumerate(node):
                walk(value, f'{path}/{n}')
    walk(sent, '')
    try:
        Draft202012Validator.check_schema(sent)
    except SchemaError as exc:
        problems.append(f'not a valid schema: {exc.message}')
    return problems


def asked_for(name, payload):
    """How many entries a request asks the model to write: what decides whether a real reply fits the allowance."""
    if name == 'score_explanations':
        return sum(1 + len(i.get('requirements') or []) for i in payload.get('indicators') or [])
    if name == 'transformation_plan':
        return sum(len(ph['practices']) for ph in payload.get('phases') or [])
    if name == 'transformation_steps':
        return len(payload.get('tasks') or [])
    return 1


class RequestCheckTests(SimpleTestCase):
    def test_the_check_finds_what_the_api_refuses(self):
        from .capability import explanations
        self.assertEqual(request_problems(explanations.schema(['AIQIF-C1.1.F1'], ['AIQIF-C1.1'])), [])
        bad = {'type': 'object', 'required': ['a', 'b'], 'properties': {
            'a': {'type': 'array', 'items': {'type': 'string', 'enum': []}}}}
        self.assertEqual(sorted(request_problems(bad)), ["/: required but not a property: ['b']",
                                                         '/properties/a/items: empty enum'])
        self.assertTrue(request_problems({'type': 'nonsense'}))


# ---------------------------------------------------------------- the chain on each shape

# The live server's second-layer budget (run 4: 400 calls), not the product flow's 108.
@override_settings(**{**flow.SETTINGS, 'SECOND_LAYER_MAX_HTTP_CALLS': 400})
class EdgeShapeTests(APITestCase):
    """Each test: one assessment shape and one way the model behaves, through the whole chain."""
    setUp_flow = flow.ProductFlowTests.setUp
    for _name in [n for n in dir(flow.ProductFlowTests) if n.startswith('reply_') or n in (
            'service', 'post', 'run_queued', 'document', 'reports')]:
        locals()[_name] = getattr(flow.ProductFlowTests, _name)
    del _name

    def setUp(self):
        self.setUp_flow()
        self.requests = []      # (name, entries asked for, problems)
        self.pillars_asked = {}   # request name -> the pillars its requests were for (the plan's)
        self.behaviour = None   # (name, payload, n) -> CUT_OFF, FAILED, a body, or None for the careful writer

    # ------------------------------------------------------------ the stand-in model

    def model(self, **kwargs):
        name = kwargs['response_format']['json_schema']['name']
        schema = kwargs['response_format']['json_schema']['schema']
        payload = json.loads(kwargs['messages'][1]['content'])
        self.schemas.append(name)
        problems = request_problems(schema)
        size = sum(len(m['content']) for m in kwargs['messages'])
        if size > MAX_REQUEST_CHARS:
            problems = problems + [f'request of {size} characters']
        self.requests.append((name, asked_for(name, payload), problems))
        self.pillars_asked.setdefault(name, set()).add(payload.get('pillar') if isinstance(payload, dict) else None)
        body = self.behaviour(name, payload, len(self.requests)) if self.behaviour else None
        finish = 'stop'
        if body == CUT_OFF:
            body, finish = {}, 'length'
        elif body == FAILED:
            body, finish = {}, 'content_filter'
        elif body is None:
            body = getattr(self, 'reply_' + name)(payload)
            # A real reply holds only what its format allows: a list the format leaves out is not written.
            if isinstance(body, dict) and schema.get('properties'):
                body = {k: v for k, v in body.items() if k in schema['properties']}
        return SimpleNamespace(model='actual-test-model',
                               usage=SimpleNamespace(prompt_tokens=400, completion_tokens=200, prompt_tokens_details=None,
                                                     completion_tokens_details=None, total_tokens=600),
                               choices=[SimpleNamespace(finish_reason=finish, message=SimpleNamespace(
                                   content=json.dumps(body), refusal=None))])

    # ------------------------------------------------------------ a careful writer whose words differ task to task

    def phrase(self, text):
        """A few whole words from a quotation that a reader can make sense of (the writers' mid-phrase check)."""
        from .capability.explanations import _cut_off
        words = text.split()
        for start in range(len(words)):
            if not words[start][:1].isupper():
                continue
            for length in (7, 6, 5, 4, 3):
                span = ' '.join(words[start:start + length]).rstrip('.,;:')
                if len(span.split()) == length and not _cut_off(span):
                    return span
        return ' '.join(words[:3])

    def reply_score_explanations(self, payload):
        body = flow.ProductFlowTests.reply_score_explanations(self, payload)
        quotes = {r['condition_id']: r['quotations'] for i in payload['indicators'] for r in i['requirements']}
        word = payload['institution_word']
        for entry in body['requirements']:
            if entry['quote_ids']:
                entry['found'] = f'The {word} has this on record: "{self.phrase(quotes[entry["condition_id"]][0]["text"])}".'
        return body

    def reply_score_explanations_card(self, payload):
        from .test_explanations import card_from_input
        card = card_from_input(payload)
        practices = {p['condition_id']: p for d in payload['dimensions'] for p in d['practices']}
        for s in card['strengths']:
            quote = next(q for q in practices[s['condition_id']]['quotations'] if q['id'] == s['quote_id'])
            s['text'] = f'It has this on record: "{self.phrase(quote["text"])}".'
        return card

    WORDS = ('library', 'hostel', 'canteen', 'laboratory', 'admissions', 'examinations', 'placements', 'alumni',
             'sports', 'transport', 'timetable', 'attendance', 'syllabus', 'internships', 'scholarships', 'grievances',
             'mentoring', 'outreach', 'seminars', 'workshops', 'archives', 'website', 'helpdesk', 'counselling',
             'induction', 'convocation', 'feedback', 'clubs', 'fieldwork', 'tutorials', 'orientation', 'publications',
             'patents', 'consultancy', 'extension', 'hackathons', 'newsletters', 'museum', 'garden', 'auditorium',
             'dispensary', 'bookshop', 'gymnasium', 'studio', 'workshop', 'greenhouse', 'observatory')

    def own_words(self):
        """Three words no other task in the run has (a real writer's tasks differ; the stand-in's templates don't)."""
        self.used = getattr(self, 'used', -1) + 1
        n, w = self.used, self.WORDS
        return f'{w[n % len(w)]} {w[(n // len(w) + 7 * n + 3) % len(w)]} {w[(n * 13 + 5) % len(w)]}'

    def reply_transformation_plan(self, payload):
        body = flow.ProductFlowTests.reply_transformation_plan(self, payload)
        for task in body['tasks']:
            mine = self.own_words()
            task['action'] = task['action'].rstrip('.') + f', starting with the {mine} records.'
            task['how'] = task['how'].rstrip('.') + f', beginning with the {mine} records.'
        return body

    def reply_transformation_steps(self, payload):
        out = []
        for t in payload['tasks']:
            what = self.own_words()
            steps = [{'step': f'Ask the quality office to name a lead for the {what} work.', 'submit': f'the named lead for the {what} work'},
                     {'step': f'Draft a short note on how the {what} work runs today.', 'submit': f'the draft note on the {what} work'},
                     {'step': f'File the approved note on the {what} work with the quality office.',
                      'submit': f'the approved note on the {what} work'}]
            out.append({'task_id': t['id'], 'first_step_submit': 'the written record of it' if t.get('first_step') else '',
                        'steps': steps[1:] if t.get('first_step') else steps})
        return {'tasks': out}

    WRITING = ('score_explanations', 'score_explanations_card', 'executive_summary', 'next_step', 'transformation_plan',
               'transformation_steps')

    # ------------------------------------------------------------ the chain

    def assess(self):
        flow.ProductFlowTests.assess(self)
        return CapabilityExecution.objects.latest('created_at').run

    def chain(self, credited=None, pages=None):
        """The assessment, then explain, next steps and plan as the live jobs run them. Returns the run and the three
        jobs."""
        if credited is not None:
            self.credited = set(credited)
        if pages is not None:
            from apps.extraction.models import DocumentPage
            DocumentPage.objects.all().delete()
            from apps.documents.models import Document
            ssr = Document.objects.get(sprint=self.sprint, document_type='naac_ssr')
            for n, text in enumerate(pages, 1):
                DocumentPage.objects.create(document=ssr, page_number=n, text=text)
        run = self.assess()
        jobs = {}
        for operation in ('explain', 'next_steps', 'plan'):
            self.post(f'{self.base}/{run.pk}/second-layer/jobs', {'operation': operation}, key=operation, expect=202)
            ran = self.run_queued()   # asserts every job completed
            jobs[operation] = next(j for j in ran if j.operation == operation)
        return run, jobs

    def check_chain(self, run, jobs, *, written=True):
        """What must hold for every shape. written: the careful writer was let through, so nothing should be plain."""
        refused = [(name, p) for name, _, p in self.requests if p]
        self.assertEqual(refused, [], 'a request Claude would refuse')
        rubric = release()
        practices = [c['id'] for i in rubric['indicators'] for c in i['conditions']]

        explain = jobs['explain'].result
        self.assertEqual(explain['explained'], len(practices))   # every practice has text, written or plain
        if written:
            from .models import CapabilityExplanation
            stored = CapabilityExplanation.objects.get(job=jobs['explain']).payload
            self.assertEqual(explain['fallbacks'], 0, {a: e[:6] for a, e in stored['errors'].items()})

        steps = jobs['next_steps'].result
        self.assertLessEqual(steps['calls'], 27)
        if written:
            self.assertEqual(steps['fallbacks'], 0, steps)

        plan_job = jobs['plan']
        self.assertLessEqual(plan_job.result['calls'], tp.MAX_CALLS)
        plan = CapabilityTransformationPlan.objects.get(job=plan_job).payload
        records = {r['condition_id']: r for r in run.events.get(state='completed').payload['records']}
        open_ids = {cid for cid in practices if ns.credit_of(records.get(cid)) < 1}
        tasked = {cid for p in plan['pillars'].values() for t in p['tasks'] for cid in t['practice_ids']}
        self.assertEqual(open_ids - tasked, set(), 'an open practice with no task')
        # Every pillar with open practices was asked for its tasks and their steps: none left short of calls (run 4 on
        # #155, 3 Dec 2026: pillars 1 to 7 used the 90 calls and pillars 8 and 9 got almost no steps).
        # (A pillar whose only open practice is its recommended next step has no tasks to write, only steps.)
        expected = {'transformation_plan': {p for p, e in plan['pillars'].items()
                                            if any(not t.get('recommended') for t in e['tasks'])},
                    'transformation_steps': {p for p, e in plan['pillars'].items() if e['tasks']}}
        for name, pillars in expected.items():
            self.assertEqual(len(self.pillars_asked.get(name, set()) - {None}), len(pillars),
                             f'{name}: a pillar with open practices was never asked')
        for code, pillar in plan['pillars'].items():
            if pillar['tasks'] and written:
                self.assertTrue(all(t.get('steps') for t in pillar['tasks']), (code, (plan['errors'].get(code) or [])[:6]))

        # The staff panel's ready-or-draft check, the reports and every duration on "Choose a pace".
        from .capability.publication import _readiness
        from .capability.run_view import ensure
        execution = CapabilityExecution.objects.get(run_id=run.pk)
        ready = _readiness(execution, ensure(run.pk))
        if written:
            self.assertEqual(ready['reasons'], [], ready)
        self.reports(run)
        self.assertEqual(len(tp.durations(run.pk)), len(tp.PACES))
        for name, *_ in tp.PACES:
            shown = tp.view(run.pk, name)
            self.assertIsNotNone(shown, name)
        return ready

    # ------------------------------------------------------------ the shapes

    def test_every_practice_evidenced(self):
        """Nothing left to recommend: no next steps to write, no plan tasks, every dimension's practices all passed."""
        run, jobs = self.chain(credited=[i['code'] for i in release()['indicators']])
        self.check_chain(run, jobs)
        self.assertEqual(jobs['plan'].result['tasks'], 0)

    def test_one_practice_open_in_each_pillar(self):
        """Each pillar's plan, next step and repair asked for a single practice; the rest of every dimension passed."""
        def behaviour(name, payload, n):
            if name != 'capability_parts':
                return None
            body = self.reply_capability_parts(payload)
            if payload['indicator']['code'].endswith('.1'):
                first = payload['indicator']['conditions'][0]
                body['conditions'][first['id']]['findings'] = [
                    {'part_id': part['id'], 'finding': 'not_found', 'citations': []} for part in first['parts']]
            return body
        self.behaviour = behaviour
        run, jobs = self.chain(credited=[i['code'] for i in release()['indicators']])
        self.check_chain(run, jobs)
        plan = CapabilityTransformationPlan.objects.get(job=jobs['plan']).payload
        self.assertEqual({code: sum(len(t['practice_ids']) for t in p['tasks']) for code, p in plan['pillars'].items()
                          if p['tasks']}, {code: 1 for code in plan['pillars']})

    def test_nothing_evidenced(self):
        """No quotation anywhere: cards with no strengths, every practice of every pillar in the plan."""
        run, jobs = self.chain(credited=[])
        self.check_chain(run, jobs)
        self.assertGreater(jobs['plan'].result['tasks'], 0)

    def test_dimension_summaries_left_out_until_asked_one_at_a_time(self):
        """Run 4 on #157 (3 Dec 2026): the practices of a dimension all passed, only its summary was missing, and the
        repair request sent an empty enum. Here the writer leaves out the summaries of every request covering more
        than one dimension, so every dimension of every pillar goes through that repair."""
        def behaviour(name, payload, n):
            if name == 'score_explanations' and len(payload['indicators']) > 1:
                body = self.reply_score_explanations(payload)
                return {**body, 'indicators': []}
            return None
        self.behaviour = behaviour
        run, jobs = self.chain()
        self.check_chain(run, jobs)
        repairs = [k for name, k, _ in self.requests if name == 'score_explanations' and k == 1]
        self.assertTrue(repairs, 'no dimension was asked for its summary alone')

    def test_every_other_practice_left_out_of_large_requests(self):
        """Run 4 (1 and 3 Dec 2026): Haiku left out most of a big pillar's rows twice. Smaller requests must catch
        them up."""
        def behaviour(name, payload, n):
            if name == 'score_explanations' and len(payload['indicators']) > 1:
                body = self.reply_score_explanations(payload)
                return {**body, 'requirements': body['requirements'][::2]}
            return None
        self.behaviour = behaviour
        run, jobs = self.chain(credited=list(self.credited) + [i['code'] for i in release()['indicators']][10:14])
        self.check_chain(run, jobs)

    def test_replies_cut_off_whenever_a_request_asks_for_much(self):
        """Run 4 on #151 (2 Dec 2026): a pillar's tasks ran past the output allowance and the command stopped. Here
        every stage's replies are cut off above a few entries, and nothing else may be lost: the requests split, and
        every pillar keeps its own share of the calls."""
        limits = {'score_explanations': 6, 'transformation_plan': 4, 'transformation_steps': 3}

        def behaviour(name, payload, n):
            return CUT_OFF if asked_for(name, payload) > limits.get(name, 10 ** 6) else None
        self.behaviour = behaviour
        run, jobs = self.chain(credited=[])
        ready = self.check_chain(run, jobs, written=False)
        # Every request that went out after the cut-offs fitted; the plan reached every pillar with practices.
        plan = CapabilityTransformationPlan.objects.get(job=jobs['plan']).payload
        written = {code for code, p in plan['pillars'].items() if any(t.get('written') for t in p['tasks'])}
        self.assertEqual(written, set(plan['pillars']), 'a pillar the plan never reached')
        self.assertIsInstance(ready['reasons'], list)

    def test_a_model_that_never_answers_in_the_right_shape(self):
        """Every reply empty: every stage falls back to its plain text, every job still completes, the reports still
        render, and the readiness check says why the result is a draft instead of failing."""
        self.behaviour = lambda name, payload, n: {} if name in self.WRITING else None
        run, jobs = self.chain()
        ready = self.check_chain(run, jobs, written=False)
        self.assertFalse(ready['ready'])
        self.assertTrue(ready['reasons'])

    def test_writing_requests_that_keep_failing(self):
        """Every third writing request fails (the provider refuses it): what it was for falls back, nothing else."""
        def behaviour(name, payload, n):
            return FAILED if name in self.WRITING and n % 3 == 0 else None
        self.behaviour = behaviour
        run, jobs = self.chain()
        self.check_chain(run, jobs, written=False)

    def test_long_documents(self):
        """Long pages: long passages and quotations, cut to their limits before they reach a request."""
        sentence = ('The Internal Quality Assurance Cell approved the Artificial Intelligence and Machine Learning '
                    'policy in 2024-25 for teaching, research and administration across every department, with '
                    'training registers and annual reviews kept by the Centre for Teaching Excellence. ')
        pages = [sentence * 60 + text for text in flow.PAGES] + [sentence * 80] * 6
        run, jobs = self.chain(pages=pages)
        self.check_chain(run, jobs)
