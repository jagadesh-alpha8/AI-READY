"""The transformation plan's code side and checks (capability/transformation_plan.py), without the product flow."""
import json

from django.test import SimpleTestCase

from apps.scoring.capability import transformation_plan as tp
from apps.scoring.capability.engine import release


def _records(credits):
    return {cid: {'condition_id': cid, 'credit': credit, 'state': 'met' if credit >= 1 else 'not_met'}
            for cid, credit in credits.items()}


class SelectionTests(SimpleTestCase):
    def setUp(self):
        self.rubric = release()
        self.ids = [c['id'] for i in self.rubric['indicators'] for c in i['conditions']]

    def test_every_open_practice_of_every_pillar_and_nothing_else(self):
        # Half the practices in full, a quarter in part, the rest not at all.
        credits = {cid: (1 if n % 4 < 2 else 0.5 if n % 4 == 2 else 0) for n, cid in enumerate(self.ids)}
        pillars = tp.selection(self.rubric, _records(credits))
        self.assertEqual([p['number'] for p in pillars], list(range(1, 10)))
        listed = [p['id'] for pillar in pillars for p in pillar['practices']]
        self.assertEqual(sorted(listed), sorted(cid for cid, c in credits.items() if c < 1))
        for pillar in pillars:
            for p in pillar['practices']:
                self.assertIn(p['stage'], tp.STAGES)
                self.assertEqual(p['status'], 'partly' if credits[p['id']] == 0.5 else 'not_shown')
                self.assertTrue(p['label'] and p['done_when'])

    def test_the_written_next_step_is_the_pillars_first_task(self):
        open_ids = self.ids[:12]
        pillars = tp.selection(self.rubric, _records({cid: 0 for cid in open_ids}),
                               {'actions': {f'{open_ids[0].rsplit(".", 1)[0]}:{open_ids[0]}': {
                                   'action': 'Extend the Plagiarism Policy to cover AI use.', 'first_step': 'Draft it.',
                                   'builds_on': 'the Plagiarism Policy', 'owner': {'name': 'the IQAC', 'suggested': False}}}},
                               [{'code': open_ids[0].rsplit('.', 1)[0], 'area_code': open_ids[0].split('.')[0],
                                 'conditions': [{'id': open_ids[0]}]}])
        pillar = next(p for p in pillars if p['step'])
        task = tp.step_task(pillar)
        self.assertEqual(task['practice_ids'], [open_ids[0]])
        self.assertTrue(task['recommended'] and task['written'])
        self.assertEqual(task['action'], 'Extend the Plagiarism Policy to cover AI use.')
        # The writer then covers the rest of the pillar, never the pinned practice again.
        result = tp.write_pillar(pillar, {'college': {}}, None, lambda: True)
        self.assertEqual({k: v for k, v in result['tasks'][0].items() if k not in ('steps', 'spending')}, task)
        self.assertEqual(result['tasks'][0]['steps'], [])   # no model, no suggested implementation
        covered = [c for t in result['tasks'] for c in t['practice_ids']]
        self.assertEqual(sorted(covered), sorted(p['id'] for p in pillar['practices']))
        self.assertEqual(len(covered), len(set(covered)))

    def test_projection_grows_with_the_horizon(self):
        records = _records({cid: 0 for cid in self.ids})
        result = {'indicators': [{'code': i['code'], 'weight_units': i['weight_units'],
                                  'conditions': i['conditions']} for i in self.rubric['indicators']]}
        scores = [tp.projection(result, records, {s for s, _, _ in phases})[0] for _, _, _, phases in tp.PACES]
        self.assertTrue(0 < scores[0] < scores[1] < scores[2])
        self.assertAlmostEqual(scores[2], 100.0)
        self.assertAlmostEqual(tp.projection(result, records, set())[0], 0.0)


class ValidationTests(SimpleTestCase):
    def given(self):
        given = {'college': {'name': 'Sample College'}, 'pillar': 'Pillar 2: AI Governance and Ethics',
                 'phases': [{'phase': 'foundations', 'practices': [
                     {'id': 'R1', 'topic': 'Policy', 'label': 'AI use policy', 'standard': 'A policy covers AI use.',
                      'done_when': 'Done when an approved policy covers AI use.', 'status': 'Not found'},
                     {'id': 'R2', 'topic': 'Policy', 'label': 'Policy owner', 'standard': 'The policy has an owner.',
                      'done_when': 'Done when the policy names who is responsible.', 'status': 'Not found'}]},
                     {'phase': 'practice', 'practices': [
                         {'id': 'R3', 'topic': 'Policy', 'label': 'Policy applied', 'standard': 'The policy is applied.',
                          'done_when': 'Done when records show the policy applied.', 'status': 'Partly in place'}]}],
                 'passages': [{'id': 'P1', 'role': 'related', 'where': 'Self-Study Report, page 141', 'close': True,
                               'text': 'The Plagiarism Policy is administered by the Internal Quality Assurance Cell.'}]}
        back = {'R1': 'AIQIF-C2.1.F1', 'R2': 'AIQIF-C2.1.F2', 'R3': 'AIQIF-C2.1.A1'}
        return given, back

    def answer(self, **change):
        out = {'aims': [{'phase': 'foundations', 'text': 'The responsible use of AI is governed by an approved policy.'},
                        {'phase': 'practice', 'text': 'The policy is applied and its use is recorded.'}],
               'tasks': [{'practice_ids': ['R1', 'R2'], 'kind': 'extend', 'scope': '',
                          'action': 'Extend the Plagiarism Policy to cover the use of AI.',
                          'how': 'Add a section on AI use and name who keeps it up to date.',
                          'builds_on': 'the Plagiarism Policy',
                          'owner': {'name': 'Internal Quality Assurance Cell', 'kind': 'named_in_documents',
                                    'passage_id': 'P1'}},
                         {'practice_ids': ['R3'], 'kind': 'extend', 'scope': 'two departments, in the next semester',
                          'action': 'Record each review under the extended policy.',
                          'how': 'Keep a short log of each review and its outcome.', 'builds_on': '',
                          'owner': {'name': 'the office responsible for quality assurance', 'kind': 'suggested_role',
                                    'passage_id': ''}}]}
        out.update(change)
        return out

    def test_a_good_answer_passes(self):
        given, back = self.given()
        aims, tasks, problems = tp.validate(given, back, self.answer())
        self.assertEqual(problems, [])
        self.assertEqual(set(aims), {'F', 'A'})
        self.assertEqual(tasks[0]['practice_ids'], ['AIQIF-C2.1.F1', 'AIQIF-C2.1.F2'])
        self.assertEqual(tasks[0]['stage'], 'F')
        self.assertEqual(tasks[0]['owner'], {'name': 'Internal Quality Assurance Cell', 'suggested': False,
                                             'source': 'Self-Study Report, page 141'})
        self.assertTrue(tasks[1]['owner']['suggested'])

    def test_quotations_invented_names_and_coverage_are_refused(self):
        given, back = self.given()
        answer = self.answer()
        answer['tasks'][1]['how'] = 'Use the "review log" kept by the Turnitin Office.'
        aims, tasks, problems = tp.validate(given, back, answer)
        self.assertTrue(any('no quotations' in p for p in problems), problems)
        self.assertTrue(any('Turnitin' in p for p in problems), problems)
        self.assertEqual(len(tasks), 1)   # the failing task is left out; the good one stays (fail small)

        answer = self.answer()
        answer['tasks'] = answer['tasks'][:1]
        _, _, problems = tp.validate(given, back, answer)
        self.assertTrue(any('in no task' in p for p in problems), problems)

        answer = self.answer()
        answer['tasks'][1]['practice_ids'] = ['R2', 'R3']
        _, tasks, problems = tp.validate(given, back, answer)
        self.assertTrue(any('one phase only' in p for p in problems), problems)
        self.assertTrue(any('more than one task' in p for p in problems), problems)
        self.assertEqual(tasks, [])

    def test_kinds_and_scope(self):
        """Harsha, 2 Dec: check first where it may already be done; a proposed scope with small numbers only."""
        given, back = self.given()
        answer = self.answer()
        answer['tasks'][0].update(kind='check_first', action='Confirm whether an approved policy covers the use of AI.',
                                  how='Ask the Internal Quality Assurance Cell whether the Plagiarism Policy covers AI.')
        _, tasks, problems = tp.validate(given, back, answer)
        self.assertEqual(problems, [])
        self.assertEqual((tasks[0]['kind'], tasks[1]['scope']), ('check_first', 'two departments, in the next semester'))
        for change, expect in [
                ({'kind': 'check_first'}, 'opens with Confirm, Check or Verify'),   # "Extend ..." is not a check
                ({'kind': 'start'}, 'builds_on must be empty for a start'),
                ({'kind': 'later'}, 'kind must be one of'),
                ({'scope': '25 departments'}, 'the number 25'),
                ({'action': 'Extend the Plagiarism Policy to two departments.'}, 'the number "two"')]:
            answer = self.answer()
            answer['tasks'][0].update(change)
            _, _, problems = tp.validate(given, back, answer)
            self.assertTrue(any(expect in p for p in problems), (change, problems))
        answer = self.answer()
        answer['tasks'][1].update(kind='check_first', action='Check the review log.')
        _, _, problems = tp.validate(given, back, answer)
        self.assertTrue(any('one partly in place is extend' in p for p in problems), problems)
        # Check first only where nothing was found, and never on a final result (the follow-ups already asked).
        check = self.answer()
        check['tasks'][0].update(kind='check_first', action='Confirm whether an approved policy covers the use of AI.',
                                 how='Ask the Internal Quality Assurance Cell whether the Plagiarism Policy covers AI.')
        related = json.loads(json.dumps(given))
        related['phases'][0]['practices'][0]['found'] = 'something related'
        _, _, problems = tp.validate(related, back, check)
        self.assertTrue(any('only for requirements where nothing was found' in p for p in problems), problems)
        _, _, problems = tp.validate({**given, 'result': 'final result'}, back, check)
        self.assertTrue(any('this is the final result' in p for p in problems), problems)

    def test_what_the_judge_found_for_a_practice_without_credit(self):
        part = lambda *kinds: [{'id': f'p{n}', 'credited_as': k} for n, k in enumerate(kinds, 1)]
        self.assertEqual(tp.found_in({'parts': part('not_found', 'not_found'), 'citations': []}), 'nothing')
        self.assertEqual(tp.found_in(None), 'nothing')
        self.assertEqual(tp.found_in({'parts': part('related', 'not_found')}), 'related')
        self.assertEqual(tp.found_in({'parts': part('digital_only', 'not_found')}), 'digital_only')
        self.assertEqual(tp.found_in({'parts': part('full', 'not_found')}), 'related')
        self.assertEqual(tp.found_in({'parts': part('not_found'), 'citations': [{'quote': 'x'}]}), 'related')

    def test_a_pillar_whose_answers_keep_failing_gets_plain_tasks(self):
        pillar = {'code': 'AIQIF-C2', 'number': 2, 'name': 'AI Governance and Ethics', 'step': None, 'practices': [
            {'id': 'AIQIF-C2.1.F1', 'stage': 'F', 'topic': 'Policy', 'topic_code': 'AIQIF-C2.1', 'label': 'AI use policy',
             'looked_for': 'A policy covers AI use.', 'done_when': 'an approved policy covers AI use.', 'text': 'x',
             'status': 'not_shown'}]}
        calls = []

        def model(system, content, schema, name):
            calls.append(name)
            return {'aims': [], 'tasks': []}
        target = {'college': {'name': 'Sample College'}}
        from unittest.mock import patch
        with patch.object(tp, 'pillar_packet', return_value=({'college': {'name': 'Sample College'},
                                                              'pillar': 'Pillar 2', 'passages': [], 'phases': [
                {'phase': 'foundations', 'practices': [{'id': 'R1', 'topic': 'Policy', 'label': 'AI use policy',
                                                        'standard': 'x', 'done_when': 'Done when x',
                                                        'status': 'Not found'}]}]}, {'R1': 'AIQIF-C2.1.F1'})):
            result = tp.write_pillar(pillar, target, model, lambda: True)
        self.assertEqual([c for c in calls if c == 'transformation_plan'], ['transformation_plan'] * 3)
        self.assertEqual(result['fallbacks'], ['AIQIF-C2.1.F1'])
        self.assertEqual(result['tasks'][0]['action'], 'Make sure a policy covers AI use.')
        self.assertFalse(result['tasks'][0]['written'])
        self.assertTrue(result['tasks'][0]['owner']['suggested'])


class SpellOutTests(SimpleTestCase):
    def test_an_abbreviation_is_spelled_out_where_first_used_in_a_pillar(self):
        aims = [{'stage': 'F', 'phase': 'Foundations', 'text': 'The IQAC owns the policy.'}]
        tasks = [{'action': 'Ask the IQAC to approve it.', 'how': 'Table it at the IQAC meeting.', 'builds_on': '',
                  'owner': {'name': 'IQAC', 'suggested': False}}]
        original = dict(tasks[0]['owner'])
        tp.spell_out_pillar(aims, tasks)
        self.assertEqual(aims[0]['text'], 'The Internal Quality Assurance Cell (IQAC) owns the policy.')
        self.assertEqual(tasks[0]['action'], 'Ask the IQAC to approve it.')
        self.assertEqual(original, {'name': 'IQAC', 'suggested': False})   # the stored owner is not changed


class StepsTests(SimpleTestCase):
    def given(self):
        return {'college': {'name': 'Sample College'}, 'pillar': 'Pillar 2: AI Governance and Ethics',
                'passages': [{'id': 'P1', 'role': 'related', 'where': 'Self-Study Report, page 141', 'close': True,
                              'text': 'The Plagiarism Policy is administered by the Internal Quality Assurance Cell.'}],
                'tasks': [{'id': 'T1', 'action': 'Extend the Plagiarism Policy to cover the use of AI.',
                           'approach': 'Add a section on AI use.', 'builds_on': 'the Plagiarism Policy',
                           'led_by': 'Internal Quality Assurance Cell',
                           'practices': [{'standard': 'An approved policy addresses the use of AI.',
                                          'done_when': 'Done when an approved policy covers AI use.'}]},
                          {'id': 'T2', 'action': 'Record each review under the extended policy.',
                           'approach': 'Keep a short log.', 'builds_on': '', 'led_by': 'the office responsible for quality assurance (suggested)',
                           'practices': [{'standard': 'Records show the policy applied.',
                                          'done_when': 'Done when records show the policy applied.'}]}]}

    def good(self):
        s = lambda step, submit: {'step': step, 'submit': submit}
        return {'tasks': [
            {'task_id': 'T1', 'first_step_submit': '', 'steps': [
                s('Ask the Internal Quality Assurance Cell to add an AI section to the Plagiarism Policy draft.',
                  'the draft AI section'),
                s('Circulate the draft to heads of department for comment at their next meeting.',
                  'the comments received'),
                s('File the approved policy with the Internal Quality Assurance Cell records.', 'the approved policy')]},
            {'task_id': 'T2', 'first_step_submit': '', 'steps': [
                s('Use the approved AI use policy as the checklist for each departmental review.', 'the checklist'),
                s('Record each review outcome in a shared log kept by the office responsible for quality assurance.',
                  'the review log')]}]}

    def test_good_steps_pass(self):
        passed, problems = tp.validate_steps(self.given(), self.good(), ['T1', 'T2'])
        self.assertEqual(problems, [])
        self.assertEqual(set(passed), {'T1', 'T2'})

    def test_guardrails(self):
        bad = self.good()
        bad['tasks'][0]['steps'][0] = {'step': 'Buy a Turnitin AI licence for 25 departments.', 'submit': 'the licence'}
        bad['tasks'][1]['steps'] = [{'step': 'The office will check it.', 'submit': ''}]
        passed, problems = tp.validate_steps(self.given(), bad, ['T1', 'T2'])
        self.assertEqual(passed, {})
        self.assertTrue(any('Turnitin' in p for p in problems), problems)
        self.assertTrue(any('25' in p for p in problems), problems)
        self.assertTrue(any('open with what to do' in p for p in problems), problems)
        self.assertTrue(any('2 to 6 steps' in p for p in problems), problems)
        self.assertTrue(any('give what it leaves on file' in p for p in problems), problems)

    def test_a_step_repeated_across_tasks_is_sent_back(self):
        bad = self.good()
        bad['tasks'][1]['steps'] = [bad['tasks'][0]['steps'][1],
                                    {'step': 'Record each review outcome in a shared log.', 'submit': 'the log'}]
        passed, problems = tp.validate_steps(self.given(), bad, ['T1', 'T2'])
        self.assertEqual(set(passed), {'T1'})
        self.assertTrue(any('repeats a step of T1' in p for p in problems), problems)

    def test_spending_is_marked(self):
        self.assertTrue(tp.needs_spending(['Propose a small budget line for a pilot to the finance committee.']))
        self.assertTrue(tp.needs_spending(['Check whether the existing licence covers staff use.']))
        self.assertFalse(tp.needs_spending(['Circulate the draft to heads of department.']))
        # Plan-11 (4 Dec 2026): a task about funding decisions spends nothing itself.
        self.assertFalse(tp.needs_spending(['Hold a review of each funding decision on an AI project, and record its cost.']))

    def test_record_phrases_take_one_form(self):
        """Plan-12 (4 Dec 2026): "Record to keep" lines in lower case unless they open with a name, no full stop."""
        self.assertEqual(tp.record_phrase('The draft referral section.'), 'the draft referral section')
        self.assertEqual(tp.record_phrase('Minutes of the Board of Studies'), 'minutes of the Board of Studies')
        self.assertEqual(tp.record_phrase('Board of Studies minutes'), 'Board of Studies minutes')

    def test_a_task_that_creates_an_office_is_led_by_the_body_that_appoints_it(self):
        """Q12 (4 Dec 2026): never the office that does not exist yet."""
        invented = {'name': 'the office responsible for data protection', 'kind': 'suggested_role', 'passage_id': ''}
        passages = {'P1': {'text': 'The Registrar issues office orders for every committee.'}}
        self.assertEqual(tp.appointing_owner(invented, 'Assign in writing responsibility for personal data.', passages),
                         {'name': 'Registrar', 'kind': 'named_in_documents', 'passage_id': 'P1'})
        self.assertEqual(tp.appointing_owner(invented, 'Assign responsibility for personal data.', {})['name'],
                         'the head of the institution')
        self.assertEqual(tp.appointing_owner(invented, 'Extend the data policy to AI tools.', passages), invented)
        named = {'name': 'IQAC', 'kind': 'named_in_documents', 'passage_id': 'P1'}
        self.assertEqual(tp.appointing_owner(named, 'Assign responsibility for personal data.', passages), named)

    def test_steps_that_keep_failing_leave_the_task_without_steps(self):
        calls = []

        def model(system, content, schema, name):
            calls.append(name)
            return {'tasks': [{'task_id': 'T1', 'first_step_submit': '',
                               'steps': [{'step': 'The policy exists.', 'submit': 'it'}]}]}
        tasks = [{'action': 'Extend the policy.', 'how': '', 'builds_on': '', 'owner': {'name': 'x'}, 'practice_ids': []}]
        n, problems = tp.write_steps({'college': {}, 'pillar': 'Pillar 2', 'passages': []}, tasks, {}, model, lambda: True)
        self.assertEqual((n, calls), (3, ['transformation_steps'] * 3))
        self.assertEqual(tasks[0]['steps'], [])
        self.assertFalse(tasks[0]['spending'])
        self.assertTrue(problems)


class OneLayerOfHowToTests(SimpleTestCase):
    """Run 4, 2 Dec: the recommended step's first step, then four steps saying it again. The first step is now
    step 1 and the writer continues from it; a step restating its task is sent back."""

    def pinned(self):
        return {'stage': 'F', 'practice_ids': ['AIQIF-C1.2.F2'], 'recommended': True, 'written': True,
                'action': 'Extend the Enterprise Resource Planning complaint route to digital and AI decisions.',
                'how': 'Document the escalation route for digital and AI decisions, naming who refers to whom.',
                'builds_on': 'the ERP complaint route', 'owner': {'name': 'Internal Quality Assurance Cell'}}

    def practices(self):
        return {'AIQIF-C1.2.F2': {'looked_for': 'There is a set route for referring digital or AI decisions upwards.', 'done_when': 'a defined route exists for escalating digital '
                                                                       'or AI decisions.', 'label': 'x'}}

    def base(self):
        return {'college': {'name': 'Sample College'}, 'pillar': 'Pillar 1',
                'passages': [{'id': 'P1', 'role': 'related', 'where': 'Self-Study Report, page 9', 'close': True,
                              'text': 'The Board of Management approves policies. The Internal Quality Assurance '
                                      'Cell maintains the ERP complaint route.'}]}

    def test_the_recommended_steps_first_step_is_step_one_and_the_writer_continues(self):
        seen = {}

        def model(system, content, schema, name):
            seen.update(json.loads(content))
            return {'tasks': [{'task_id': 'T1', 'first_step_submit': 'the draft escalation route', 'steps': [
                {'step': 'Present the draft route to the Board of Management for approval at its next meeting.',
                 'submit': 'the minutes recording the approval'},
                {'step': 'File the approved route with the Internal Quality Assurance Cell records.',
                 'submit': 'the approved escalation route'}]}]}
        task = self.pinned()
        calls, problems = tp.write_steps(self.base(), [task], self.practices(), model, lambda: True)
        self.assertEqual(problems, [])
        self.assertEqual(seen['tasks'][0]['first_step'], task['how'])
        self.assertEqual(seen['tasks'][0]['approach'], '')
        self.assertEqual(task['steps'][0], {'step': task['how'], 'submit': 'the draft escalation route'})
        self.assertEqual(len(task['steps']), 3)

    def test_a_step_saying_the_first_step_again_is_sent_back(self):
        def model(system, content, schema, name):
            return {'tasks': [{'task_id': 'T1', 'first_step_submit': 'the draft route', 'steps': [
                {'step': 'Document the escalation route for digital and AI decisions, naming who refers to whom.',
                 'submit': 'the route'},
                {'step': 'File the approved route with the Internal Quality Assurance Cell records.',
                 'submit': 'the approved route'}]}]}
        task = self.pinned()
        _, problems = tp.write_steps(self.base(), [task], self.practices(), model, lambda: True)
        self.assertTrue(any('says again what the task already says' in p for p in problems), problems)
        # The first step stays; the failed rest is left out.
        self.assertEqual(task['steps'], [{'step': task['how'], 'submit': ''}])

    def test_a_framework_placeholder_is_sent_back(self):
        def model(system, content, schema, name):
            return {'tasks': [{'task_id': 'T1', 'first_step_submit': 'the draft route', 'steps': [
                {'step': 'Send each unresolved case to the higher body for a decision.', 'submit': 'the decisions'},
                {'step': 'File the approved route with the Internal Quality Assurance Cell records.',
                 'submit': 'the approved route'}]}]}
        task = self.pinned()
        _, problems = tp.write_steps(self.base(), [task], self.practices(), model, lambda: True)
        self.assertTrue(any('the higher body' in p for p in problems), problems)

    def test_a_plain_task_is_an_instruction_from_the_standard(self):
        practice = {'id': 'AIQIF-C1.3.F2', 'stage': 'F', 'label': 'Who the resources serve',
                    'looked_for': 'A resource decision says which group or function it is meant to benefit.'}
        task = tp.fallback_task(practice, 'the office responsible for governance')
        self.assertEqual(task['action'], 'Make sure a resource decision says which group or function it is meant to '
                                         'benefit.')
        self.assertEqual(task['how'], '')
        ai = tp.fallback_task({**practice, 'looked_for': 'AI use is covered by the policy.'}, 'x')
        self.assertEqual(ai['action'], 'Make sure AI use is covered by the policy.')


class RepetitionTests(SimpleTestCase):
    def test_two_tasks_with_the_same_advice(self):
        cases = ValidationTests()
        given, back = cases.given()
        answer = cases.answer()
        answer['tasks'][1]['how'] = answer['tasks'][0]['how']
        _, tasks, problems = tp.validate(given, back, answer)
        self.assertEqual(len(tasks), 1)
        self.assertTrue(any('repeats the advice' in p for p in problems), problems)


class StandingTests(SimpleTestCase):
    """Where each dimension stands (Harsha, 2 Dec): the stage reached, strictly in order."""

    def test_a_stage_is_reached_only_on_top_of_the_ones_before(self):
        rubric = release()
        c12 = [c['id'] for i in rubric['indicators'] if i['code'] == 'AIQIF-C1.2' for c in i['conditions']]
        f = [c for c in c12 if c.rsplit('.', 1)[1].startswith('F')]
        a = [c for c in c12 if c.rsplit('.', 1)[1].startswith('A')]
        dims = {d['code']: d for d in tp.standing(rubric, {**{c: 1.0 for c in f}, a[0]: 0.5})['AIQIF-C1']}
        row = dims['AIQIF-C1.2']
        self.assertEqual((row['reached'], row['next']), ('F', 'A'))
        self.assertEqual((row['evidenced'], row['partly'], row['not_evidenced'], row['practices']), (2, 1, 3, 6))
        self.assertEqual(row['stages'], {'F': 'evidenced', 'A': 'partly', 'O': 'not_evidenced'})
        # Results evidenced over an unfinished foundation: the score counts them, the stage does not.
        o = [c for c in c12 if c.rsplit('.', 1)[1].startswith('O')]
        row = {d['code']: d for d in tp.standing(rubric, {c: 1.0 for c in o})['AIQIF-C1']}['AIQIF-C1.2']
        self.assertEqual((row['reached'], row['next']), (None, 'F'))
        self.assertEqual(len(tp.standing(rubric, {})), 9)

    def test_a_task_comes_after_the_earlier_stage_of_its_dimension(self):
        tasks = [{'stage': 'F', 'practice_ids': ['AIQIF-C2.1.F1'], 'action': 'Adopt a policy.'},
                 {'stage': 'F', 'practice_ids': ['AIQIF-C2.2.F1'], 'action': 'Name a data officer.'},
                 {'stage': 'A', 'practice_ids': ['AIQIF-C2.1.A1'], 'action': 'Apply the policy.'},
                 {'stage': 'O', 'practice_ids': ['AIQIF-C2.1.O1'], 'action': 'Review the policy.'}]
        tp.add_order(tasks)
        self.assertEqual([t['after'] for t in tasks],
                         [[], [], ['Adopt a policy.'], ['Adopt a policy.', 'Apply the policy.']])

    def test_a_partly_evidenced_practice_carries_what_is_missing(self):
        rubric = release()
        cid = 'AIQIF-C1.2.F2'
        record = {'condition_id': cid, 'credit': 0.5, 'parts': [
            {'id': p, 'credited_as': 'full' if n == 0 else 'none'}
            for n, p in enumerate(['p1', 'p2'])]}
        pillars = tp.selection(rubric, {cid: record})
        row = next(p for pl in pillars for p in pl['practices'] if p['id'] == cid)
        self.assertEqual(row['status'], 'partly')
        self.assertEqual(len(row['still_missing']), 1)
        self.assertIn('escalation or referral route', row['still_missing'][0])
        untouched = next(p for pl in pillars for p in pl['practices'] if p['id'] == 'AIQIF-C1.2.F1')
        self.assertEqual(untouched['still_missing'], [])


class TruncationTests(SimpleTestCase):
    """Run 4 on live, 2 Dec: one pillar's reply ran past the output allowance and the whole command stopped. A
    truncated reply now splits the request (phases, then halves; steps in halves) and nothing else is lost."""

    def given(self, per_phase=2):
        rows = lambda stage, start: [
            {'id': f'R{start + n}', 'topic': 'Policy', 'label': f'Practice {start + n}', 'standard': f'Standard {start + n}.',
             'done_when': 'Done when a policy covers it.', 'status': 'Not found', 'found': 'nothing'}
            for n in range(per_phase)]
        given = {'college': {'name': 'Sample College'}, 'result': 'Stage 1 result, before the follow-up questions',
                 'pillar': 'Pillar 2: Responsible and Safe AI',
                 'phases': [{'phase': 'foundations', 'practices': rows('F', 1)},
                            {'phase': 'practice', 'practices': rows('A', per_phase + 1)}],
                 'passages': [{'id': 'P1', 'role': 'related', 'where': 'Self-Study Report, page 4', 'close': True,
                               'text': 'The Internal Quality Assurance Cell maintains the Plagiarism Policy.'}]}
        back = {f'R{n}': f'AIQIF-C2.1.{"F" if n <= per_phase else "A"}{n}' for n in range(1, 2 * per_phase + 1)}
        return given, back

    def model(self, sizes, too_big):
        """Answers each tasks request with one task per practice; a request with more than `too_big` practices is
        truncated. `sizes` records each request's practice count."""
        from apps.extraction.exceptions import AIOutputTruncated

        def call(system, content, schema, name):
            body = json.loads(content)
            ids = [r['id'] for ph in body['phases'] for r in ph['practices']]
            sizes.append(len(ids))
            if len(ids) > too_big:
                raise AIOutputTruncated('truncated')
            work = [('Confirm whether the admissions office screens AI-written statements.',
                     'Ask the admissions office for its screening checklist.'),
                    ('Check that examination rules mention generative tools.',
                     'Read the current examination manual with the controller.'),
                    ('Verify the library lists approved AI databases.',
                     'Collect the subscription list from the librarian.'),
                    ('Confirm hostel wardens know where AI incidents are reported.',
                     'Hold a short briefing with the wardens.'),
                    ('Check research ethics forms cover model training data.',
                     'Compare the ethics form against recent project proposals.'),
                    ('Verify placement drives record AI interview tools used.',
                     'Gather the tool list from the placement cell.'),
                    ('Confirm refund decisions are never automated without review.',
                     'Trace recent refunds through the accounts office.'),
                    ('Check timetabling software logs its automatic changes.',
                     'Export the change log from the timetabling system.')]
            return {'aims': [{'phase': ph['phase'], 'text': f'The {ph["phase"]} work has a clear lead and a record.'}
                             for ph in body['phases']],
                    'tasks': [{'practice_ids': [i], 'kind': 'check_first', 'scope': '',
                               'action': work[int(i[1:]) - 1][0], 'how': work[int(i[1:]) - 1][1],
                               'builds_on': '', 'owner': {'name': 'Internal Quality Assurance Cell',
                                                          'kind': 'named_in_documents', 'passage_id': 'P1'}}
                              for i in ids]}
        return call

    def test_a_truncated_pillar_is_written_phase_by_phase_then_in_halves(self):
        given, back = self.given(per_phase=4)
        sizes = []
        aims, tasks, problems = tp._write_tasks(given, back, self.model(sizes, too_big=2), lambda: True, None,
                                                'institution', {'calls': 0})
        self.assertEqual(sizes, [8, 4, 2, 2, 4, 2, 2])
        self.assertEqual(problems, [])
        self.assertEqual(len(tasks), 8)
        self.assertEqual(set(aims), {'F', 'A'})

    def test_a_big_pillar_is_asked_by_phase_from_the_start(self):
        given, back = self.given(per_phase=4)
        sizes = []
        tp._write_tasks(given, back, self.model(sizes, too_big=99), lambda: True, None, 'institution', {'calls': 0},
                        whole=False)
        self.assertEqual(sizes, [4, 4])

    def test_steps_are_asked_in_batches_and_a_truncated_batch_is_halved(self):
        from apps.extraction.exceptions import AIOutputTruncated
        tasks = [{'stage': 'F', 'practice_ids': [f'AIQIF-C2.1.F{n}'], 'written': True, 'owner': {'name': 'IQAC'},
                  'action': f'Adopt the AI rule for {w} in the Plagiarism Policy.', 'how': '', 'builds_on': ''}
                 for n, w in enumerate(['admissions', 'examinations', 'library', 'hostel', 'ethics', 'placement',
                                        'refunds', 'timetabling', 'transport', 'canteen'], 1)]
        practices = {t['practice_ids'][0]: {'looked_for': 'An approved policy addresses the use of AI.',
                                            'done_when': 'an approved policy covers AI use.'} for t in tasks}
        base = {'college': {'name': 'Sample College'}, 'pillar': 'Pillar 2', 'passages': [
            {'id': 'P1', 'role': 'related', 'where': 'Self-Study Report, page 4', 'close': True,
             'text': 'The Internal Quality Assurance Cell maintains the Plagiarism Policy.'}]}
        sizes = []

        def model(system, content, schema, name):
            asked = json.loads(content)['tasks']
            sizes.append(len(asked))
            if len(asked) > 4:
                raise AIOutputTruncated('truncated')
            words = ['admissions', 'examinations', 'library', 'hostel', 'ethics', 'placement', 'refunds',
                     'timetabling', 'transport', 'canteen']
            return {'tasks': [{'task_id': t['id'], 'first_step_submit': '', 'steps': [
                {'step': f'Draft the {words[int(t["id"][1:]) - 1]} clause with the Internal Quality Assurance Cell.',
                 'submit': f'the draft {words[int(t["id"][1:]) - 1]} clause'},
                {'step': f'Present the {words[int(t["id"][1:]) - 1]} clause to heads of department for approval.',
                 'submit': f'the approved {words[int(t["id"][1:]) - 1]} clause'}]} for t in asked]}
        calls, problems = tp.write_steps(base, tasks, practices, model, lambda: True)
        self.assertEqual(sizes, [8, 4, 4, 2])   # 8 truncated, halved to 4 + 4; then the last 2
        self.assertEqual(problems, [])
        self.assertTrue(all(len(t['steps']) == 2 for t in tasks))


class OwnerAndShareTests(SimpleTestCase):
    """Run 4 on #155 (3 Dec 2026): the owner line was most of the problems left after the retries, and pillars 1 to 7
    used the 90 calls, so pillars 8 and 9 got almost no steps."""

    passages = {'P1': {'text': 'The Internal Quality Assurance Cell reviews the ERP complaints route.', 'where': 'SSR p4'},
                'P2': {'text': 'The Training and Placement Cell arranges drives.', 'where': 'SSR p9'}}

    def test_an_owner_is_repaired_never_a_reason_to_send_the_task_back(self):
        fix = lambda **o: tp.repaired_owner(o, self.passages, 'the office responsible for careers')
        ok = {'name': 'Internal Quality Assurance Cell', 'kind': 'named_in_documents', 'passage_id': 'P1'}
        self.assertEqual(fix(**ok), ok)
        # The right name under the wrong passage: the passage that has it.
        self.assertEqual(fix(name='Training and Placement Cell', kind='named_in_documents', passage_id='P1')['passage_id'],
                         'P2')
        # A plain role may use the documents' own capitals.
        role = {'name': 'the office responsible for the ERP system', 'kind': 'suggested_role', 'passage_id': ''}
        self.assertEqual(fix(**role), role)
        generic = {'name': 'the office responsible for careers', 'kind': 'suggested_role', 'passage_id': ''}
        for bad in [{'name': 'Dean of Innovation', 'kind': 'named_in_documents', 'passage_id': 'P1'},   # not there
                    {'name': 'the office responsible for the MOODLE platform', 'kind': 'suggested_role',
                     'passage_id': ''},                                                                  # not there
                    {'name': 'Dr. K. Rao', 'kind': 'named_in_documents', 'passage_id': 'P1'},           # a person
                    {'name': 'Principal', 'kind': 'other', 'passage_id': ''}]:
            self.assertEqual(fix(**bad), generic, bad)

    def test_every_pillar_gets_its_own_share_of_the_calls(self):
        from unittest import mock
        used = {}

        def greedy(pillar, target, model, take_call, skip_error=None):
            used[pillar['code']] = 0
            while take_call():
                used[pillar['code']] += 1
            return {'aims': {}, 'tasks': [], 'fallbacks': [], 'problems': [], 'calls': used[pillar['code']]}
        target = {'run_id': 'r', 'event_id': 'e', 'selection': [
            {'code': f'AIQIF-C{n}', 'practices': [{'id': 'x'}]} for n in range(1, 10)]}
        with mock.patch.object(tp, 'write_pillar', greedy):
            tp.write(target, object(), max_calls=90)
        self.assertEqual(set(used.values()), {10})
        self.assertEqual(tp.MAX_CALLS // 9, tp.PER_PILLAR)


class FirstTimeScaleTests(SimpleTestCase):
    """Plan-6 (walkthrough audit, 4 Dec 2026): the shortest time scale that takes a step in."""

    def test_by_stage(self):
        from apps.scoring.capability.transformation_plan import first_time_scale
        self.assertEqual(first_time_scale(['AIQIF-C7.3.F1'])['name'], 'Short term')
        self.assertEqual(first_time_scale(['AIQIF-C7.3.A2'])['word'], 'medium-term')
        self.assertEqual(first_time_scale(['AIQIF-C7.3.F2', 'AIQIF-C7.3.O1']),
                         {'pace': 'Gradual', 'name': 'Long term', 'word': 'long-term', 'length': 'about 18 months'})
        self.assertIsNone(first_time_scale([]))

    def test_a_step_carries_it(self):
        from apps.scoring.capability.presentation import step_view
        step = step_view({'title': 'x', 'requirements': [{'id': 'AIQIF-C7.3.A1', 'done_when': 'A thing is done.'}]})
        self.assertEqual(step['time_scale']['pace'], 'Progressive')
