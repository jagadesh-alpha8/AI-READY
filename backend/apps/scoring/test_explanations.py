"""Score explanations (capability/explanations.py): the input is the run's own record, every claim is checked against
it, a rejected area is asked again once, and anything still failing gets a plain factual fallback."""
import copy
import json

from django.test import SimpleTestCase

from .capability import explanations
from .capability.engine import release

QUOTE = 'The Governing Council approved the Strategic Plan 2023-28, which sets an AI-enabled campus as a goal.'


def writer(area, *, spoil=None):
    """A stand-in that writes a valid answer for an area input; spoil(entry, requirement) may then break one."""
    requirements, indicators = [], []
    for indicator in area['indicators']:
        indicators.append({'code': indicator['code'], 'found': 'A clear starting point is in place here.',
                           'text': 'Some practices are in place; the rest have recommendations.', 'looked': '',
                           'next_step': 'The recommendations below show what to add.'})
        for requirement in indicator['requirements']:
            credited = requirement['result'] in ('in place', 'partly in place')
            full = requirement['result'] == 'in place'
            entry = {'condition_id': requirement['condition_id'],
                     'found': (f'The {area["institution_word"]} has this on record: '
                               f'"{requirement["quotations"][0]["text"][:40].strip()}".' if credited else ''),
                     'quote_ids': [requirement['quotations'][0]['id']] if credited else [],
                     'text': 'This is in place.' if full else 'This is partly in place.' if credited else
                     'The documents reviewed do not show this.',
                     'looked': '' if full else 'The documents listed for this area were reviewed; none shows it.',
                     'next_step': '' if full else 'Add a record that shows the missing part.'}
            if spoil:
                spoil(entry, requirement)
            requirements.append(entry)
    return {'area': {'found': 'The foundations are in place.', 'text': 'A solid start has been made.', 'looked': '',
                     'next_step': '', **card(area)},
            'indicators': indicators, 'requirements': requirements}


def card(area):
    """A valid area card for an area input: strengths quote their quotation's own words."""
    reqs = [r for i in area['indicators'] for r in i['requirements']]
    credited = [r for r in reqs if r['result'] in ('in place', 'partly in place') and r['quotations']]
    missing = [r for r in reqs if r['result'] != 'in place']
    word = area['institution_word']
    return {'verdict': 'A start has been made in this area. Much of it is not yet in place.',
            'headline': f'The {word} has made a start in this area.',
            'strengths': [{'text': f'It has this on record: "{r["quotations"][0]["text"][:40].strip()}".',
                           'condition_id': r['condition_id'], 'quote_id': r['quotations'][0]['id']}
                          for r in credited[:2]],
            'gaps': [{'text': 'A practice here is not yet in place.', 'condition_ids': [r['condition_id']]}
                     for r in missing[:2]]}


def card_from_input(payload):
    """A valid card for the card writer's input (explanations-0.7: written from the finished findings)."""
    practices = [p for d in payload['dimensions'] for p in d['practices']]
    credited = [p for p in practices if p['result'] in ('in place', 'partly in place') and p['quotations']]
    missing = [p for p in practices if p['result'] != 'in place']
    return {'verdict': 'A start has been made in this area. Much of it is not yet in place.',
            'headline': f"The {payload['institution_word']} has made a start in this area.",
            'strengths': [{'text': f'It has this on record: "{p["quotations"][0]["text"][:40].strip()}".',
                           'condition_id': p['condition_id'], 'quote_id': p['quotations'][0]['id']}
                          for p in credited[:2]],
            'gaps': [{'text': 'A practice here is not yet in place.', 'condition_ids': [p['condition_id']]}
                     for p in missing[:2]]}


def summary_from_input(payload):
    """A valid executive summary for the summary writer's input (explanations-0.8)."""
    word, overall = payload['institution_word'], payload['overall']
    written = [p for p in payload['pillars'] if p['headline']] or payload['pillars'][:1]
    findings = [{'text': f"{p['name']}: a start has been made in this area" + (', with some of it in place.' if n == 0 else
                                                                                  ', and much of it is not yet in place.'),
                 'pillar_codes': [p['code']]} for n, p in enumerate((written * 3)[:3])]
    priorities = []
    for row in payload['foundations_not_in_place'][:3]:
        practice = row['practices'][0]
        step = next((s['step_id'] for s in payload['steps'] if s['pillar'] == row['pillar']), '')
        priorities.append({'title': 'A foundation not yet in place', 'text': f"Put in place: {practice['standard'].rstrip('.')}.",
                           'pillar_codes': [row['pillar']],
                           'condition_ids': [practice['condition_id']], 'step_id': step})
    return {'governing_sentence': f"The {word} is rated {overall['tier']}, at {overall['score']} out of 100: a start "
                                  'has been made, and much is still to do.',
            'key_findings': findings, 'priorities': priorities if overall['next_tier'] else []}


def stand_in(system, content, schema, name):
    """A model for whole runs: findings from writer(), cards from card_from_input(), the summary from
    summary_from_input()."""
    import json as _json
    payload = _json.loads(content)
    if name == 'executive_summary':
        return summary_from_input(payload)
    return card_from_input(payload) if name == 'score_explanations_card' else writer(payload)


def empty_enums(schema):
    """The paths of every empty enum in a schema: the API refuses a request whose schema allows no value."""
    if isinstance(schema, dict):
        own = ['enum'] if schema.get('enum') == [] else []
        return own + [f'{k}.{p}' for k, v in schema.items() for p in empty_enums(v)]
    if isinstance(schema, list):
        return [p for v in schema for p in empty_enums(v)]
    return []


class ExplanationTests(SimpleTestCase):
    def setUp(self):
        rubric = release()
        self.rubric = {**rubric, 'indicators': [i for i in rubric['indicators'] if i['pillar'] == 'AIQIF-C1']}
        conditions = [c for i in self.rubric['indicators'] for c in i['conditions']]
        self.full, self.partial = conditions[0]['id'], conditions[1]['id']
        records = []
        for condition in conditions:
            cid = condition['id']
            if cid == self.full:
                records.append({'condition_id': cid, 'state': 'met', 'credit': 1.0,
                                'parts': [{'id': 'p1', 'credited_as': 'full', 'second_credited_as': 'full'},
                                          {'id': 'p2', 'credited_as': 'full', 'second_credited_as': 'full'}],
                                'citations': [{'source_id': 'page-1', 'quote': QUOTE}]})
            elif cid == self.partial:
                records.append({'condition_id': cid, 'state': 'unknown', 'credit': 0.5,
                                'parts': [{'id': 'p1', 'credited_as': 'full', 'second_credited_as': 'full'},
                                          {'id': 'p2', 'credited_as': 'not_found', 'second_credited_as': 'not_found'}],
                                'citations': [{'source_id': 'page-1', 'quote': QUOTE}]})
            else:
                records.append({'condition_id': cid, 'state': 'unknown', 'credit': 0.0, 'cause': 'assessed',
                                'parts': [], 'citations': []})
        self.target = {'run_id': 'run-1', 'event_id': 7, 'rubric': self.rubric, 'records': records,
                       'traces': [{'indicator': i['code'], 'source_ids': ['page-1', 'page-2']}
                                  for i in self.rubric['indicators']],
                       'sources': {'page-1': {'id': 'page-1', 'document_id': 'd1', 'page_number': 3},
                                   'page-2': {'id': 'page-2', 'document_id': 'd2', 'page_number': 41}},
                       'names': explanations.document_names([{'document_id': 'd1', 'filename': 'Strategic_Plan.pdf'},
                                                             {'document_id': 'd2', 'filename': 'SSR 2024.pdf'}]),
                       'merge': [], 'plan': {'condition_ids': [self.partial]}}
        self.area = explanations.area_input('AIQIF-C1', self.target)

    def model(self, *answers):
        """Answers the findings calls in turn (calls records them); every card call gets a valid card."""
        calls = []

        def call(system, content, schema, name):
            if name in ('score_explanations_card', 'executive_summary'):
                return stand_in(system, content, schema, name)
            calls.append(content)
            answer = answers[min(len(calls), len(answers)) - 1]
            return answer(self.area) if callable(answer) else answer
        call.calls = calls
        return call

    def test_the_input_is_the_record_with_documents_named(self):
        requirement = self.area['indicators'][0]['requirements'][0]
        self.assertEqual(requirement['result'], 'in place')
        self.assertEqual(requirement['quotations'][0], {'id': 'Q1', 'document': 'Strategic Plan, page 3', 'text': QUOTE})
        partial = self.area['indicators'][0]['requirements'][1]
        self.assertEqual(partial['result'], 'partly in place')
        self.assertTrue(partial['still_missing'])
        self.assertTrue(partial['in_priority_plan'])
        self.assertEqual(self.area['indicators'][0]['documents_read'][0]['document'], 'Strategic Plan')
        self.assertEqual(self.area['name'], 'AI Leadership and Investment')

    def test_a_valid_answer_is_kept_whole(self):
        written = explanations.explain(self.target, self.model(writer))
        self.assertEqual((written['calls'], written['fallbacks'], written['errors']), (3, [], {}))   # findings, card, summary
        self.assertTrue(written['executive']['governing_sentence'].startswith('The '))
        self.assertEqual(len(written['requirements']), 24)
        full = next(r for i in self.area['indicators'] for r in i['requirements'] if r['condition_id'] == self.full)
        self.assertEqual(written['requirements'][self.full]['quote_ids'], [full['quotations'][0]['id']])
        self.assertEqual(set(written['indicators']), {i['code'] for i in self.rubric['indicators']})
        self.assertIn('AIQIF-C1', written['areas'])

    def test_the_area_card_is_checked(self):
        good = writer(self.area)
        passed, errors = explanations.validate(self.area, good)
        self.assertEqual(errors, [])
        self.assertTrue(passed['area']['headline'].startswith(f"The {self.area['institution_word']} "))
        self.assertTrue(all(s['source'] for s in passed['area']['strengths']))

        def broken(change):
            answer = writer(self.area)
            change(answer['area'])
            return explanations.validate(self.area, answer)[1]
        first = good['area']['strengths'][0]
        cases = {
            'must begin': lambda a: a.update(headline='A start has been made.'),
            'third person': lambda a: a.update(verdict='You have made a start.'),
            'responsible': lambda a: a.update(verdict='The plan has no named owner.'),
            'at most two sentences': lambda a: a.update(verdict=f"The {self.area['institution_word']} has "
                                                        + 'a long and winding finding ' * 14 + '. And more of it here.'),
            'no numbers': lambda a: a.update(headline='Audited 12 times.'),
            'one short sentence': lambda a: a.update(headline='The ' + 'x' * 200),
            'must cite a quotation given': lambda a: a['strengths'].append(dict(first, quote_id='Q9')),
            'must name what its quotation names': lambda a: a['strengths'].__setitem__(
                0, dict(first, text='It does good work in many ways overall.')),
            'not in place that it is about': lambda a: a.update(gaps=[{'text': 'Something.', 'condition_ids': [self.full]}]),
            'give two or three strengths': lambda a: a.update(strengths=[]),
        }
        for words, change in cases.items():
            with self.subTest(words=words):
                self.assertTrue(any(words in e for e in broken(change)), broken(change))

    def test_a_card_fails_small(self):
        """1 Dec 2026: a third sentence is trimmed, a strength that fails is left out, and a card whose conclusion
        never passes is built from the results instead of generic wording."""
        def run(change):
            def model(system, content, schema_, name):
                answer = stand_in(system, content, schema_, name)
                if name == 'score_explanations_card':
                    change(answer)
                return answer
            return explanations.explain(self.target, model)
        word = self.area['institution_word']
        written = run(lambda c: c.update(verdict=f'The {word} has a plan. It is reviewed. It is funded.'))
        self.assertEqual(written['areas']['AIQIF-C1']['verdict'], f'The {word} has a plan. It is reviewed.')
        self.assertNotIn('AIQIF-C1', written['fallbacks'])

        def one_bad(card):
            card['strengths'].append(dict(card['strengths'][0], text='It does good work in many ways overall.'))
        written = run(one_bad)
        card = written['areas']['AIQIF-C1']
        self.assertNotIn('AIQIF-C1', written['fallbacks'])
        self.assertNotIn('It does good work in many ways overall.', [x['text'] for x in card['strengths']])

        written = run(lambda c: c.update(headline='A start has been made.'))
        card = written['areas']['AIQIF-C1']
        self.assertIn('AIQIF-C1', written['fallbacks'])
        self.assertTrue(card['from_evidence'] and card['headline'].startswith(f'The {word}'))
        self.assertTrue(card['strengths'] and card['gaps'] and card['verdict'])

    def test_the_verifier_reports_then_repairs(self):
        """verify.py (1 Dec 2026): in report mode the labels are stored and nothing changes; in repair mode an
        overstated finding takes its checked correction, an unsupported strength is left out, and a card whose
        conclusion cannot be corrected is built from the results."""
        import json as _json
        from django.test import override_settings
        asked = []

        def verifier(system, content, schema_, name):
            items = _json.loads(content)['items']
            asked.append(name)
            out = []
            for item in items:
                if item['id'].startswith('R|') and item['id'].endswith('|found') and self.full in item['id']:
                    out.append({'id': item['id'], 'label': 'overstated', 'problem': 'more than one record shows',
                                'correction': item['text']})
                elif item['id'] == 'S|0':
                    out.append({'id': 'S|0', 'label': 'unsupported', 'problem': 'not shown', 'correction': ''})
                elif item['id'] == 'C|headline':
                    out.append({'id': 'C|headline', 'label': 'unsupported', 'problem': 'not shown', 'correction': ''})
                else:
                    out.append({'id': item['id'], 'label': 'supported', 'problem': '', 'correction': ''})
            return {'items': out}

        with override_settings(CAPABILITY_TEXT_VERIFY='report'):
            plain = explanations.explain(self.target, stand_in)
            written = explanations.explain(self.target, stand_in, verifier=verifier)
        self.assertEqual(written['areas']['AIQIF-C1']['headline'], plain['areas']['AIQIF-C1']['headline'])
        self.assertEqual(written['verification_counts']['unsupported'], 2)
        self.assertIn('text_verification', asked)
        with override_settings(CAPABILITY_TEXT_VERIFY='repair'):
            written = explanations.explain(self.target, stand_in, verifier=verifier)
        card = written['areas']['AIQIF-C1']
        self.assertTrue(card['from_evidence'])   # the conclusion could not be corrected
        self.assertIn('AIQIF-C1', written['fallbacks'])
        self.assertTrue(any(r.get('applied') for r in written['verification']['AIQIF-C1']))
        self.assertNotIn(self.full, written['fallbacks'])   # its correction passed the checks

    def test_the_retry_asks_only_for_what_is_still_missing(self):
        """Run 4 (1 Dec 2026): asked for every practice again, Haiku left out the same 27 rows twice. The second call
        now carries only the entries not yet accepted, and what the first call got right is kept."""
        def half(area):
            answer = writer(area)
            answer['requirements'] = answer['requirements'][:3]
            return answer
        model = self.model(half, writer)
        out = explanations.explain(self.target, model)
        self.assertEqual(len(model.calls), 2)
        second = json.loads(model.calls[1])
        asked = [r['condition_id'] for i in second['indicators'] for r in i['requirements']]
        everything = [r['condition_id'] for i in self.area['indicators'] for r in i['requirements']]
        self.assertEqual(len(asked), len(everything) - 3)
        self.assertNotIn(everything[0], asked)
        self.assertEqual(out['fallbacks'], [])

    def test_what_the_whole_pillar_left_out_twice_is_asked_for_dimension_by_dimension(self):
        """Run 4 (3 Dec 2026): Pillar 7's answer left out most of its rows on both attempts, and the pillar and its
        card fell back to plain wording. What is still missing is now asked for one dimension at a time."""
        def most_left_out(area):
            answer = writer(area)
            answer['requirements'] = answer['requirements'][:2]
            return answer
        model = self.model(most_left_out, most_left_out, writer)
        out = explanations.explain(self.target, model)
        self.assertEqual(out['fallbacks'], [])
        self.assertFalse(out['areas']['AIQIF-C1'].get('from_evidence'))   # the card was written
        third = json.loads(model.calls[2])
        self.assertEqual(len(third['indicators']), 1)   # one dimension, its missing practices only
        first = self.area['indicators'][0]
        self.assertEqual([r['condition_id'] for r in third['indicators'][0]['requirements']],
                         [r['condition_id'] for r in first['requirements']][2:])

    def test_a_missing_summary_alone_is_asked_for_with_its_practices_and_no_empty_enum(self):
        """Run 4 (3 Dec 2026): every practice of a dimension passed and only its summary was missing; the repair sent
        a schema with an empty list of practice ids, the API rejected it (400 Bad Request) and the job failed. The
        stand-in refuses such a schema as the API does."""
        second = self.area['indicators'][1]['code']

        def no_summary(area):
            answer = writer(area)
            answer['indicators'] = [i for i in answer['indicators'] if i['code'] != second]
            return answer
        sent = []

        def model(system, content, schema, name):
            self.assertFalse(empty_enums(schema), f'{name}: the API refuses an empty enum')
            if name in ('score_explanations_card', 'executive_summary'):
                return stand_in(system, content, schema, name)
            sent.append((json.loads(content), schema))
            return (no_summary if len(sent) <= 2 else writer)(json.loads(content))
        out = explanations.explain(self.target, model)
        self.assertEqual(out['fallbacks'], [])
        repair, repair_schema = sent[2]
        self.assertEqual([i['code'] for i in repair['indicators']], [second])
        shown = repair['indicators'][0]
        self.assertEqual(shown['requirements'], [])
        self.assertEqual([r['condition_id'] for r in shown['accepted_practices']],
                         [r['condition_id'] for r in self.area['indicators'][1]['requirements']])
        self.assertNotIn('requirements', repair_schema['properties'])
        self.assertIn('summary', repair['instruction'])

    def test_the_schema_leaves_out_a_list_with_nothing_to_write(self):
        self.assertEqual(sorted(explanations.schema([], ['X'])['properties']), ['area', 'indicators'])
        self.assertEqual(sorted(explanations.schema([], ['X'])['required']), ['area', 'indicators'])
        self.assertFalse(empty_enums(explanations.schema([], [])))
        self.assertIn('requirements', explanations.schema(['a'], ['X'])['properties'])

    def test_a_truncated_pillar_answer_is_asked_for_dimension_by_dimension(self):
        from apps.extraction.exceptions import AIOutputTruncated
        sizes = []

        def model(system, content, schema, name):
            if name in ('score_explanations_card', 'executive_summary'):
                return stand_in(system, content, schema, name)
            payload = json.loads(content)
            sizes.append(len(payload['indicators']))
            if len(payload['indicators']) > 1:
                raise AIOutputTruncated('truncated')
            return writer(payload)
        out = explanations.explain(self.target, model)
        self.assertEqual(sizes, [4, 1, 1, 1, 1])
        self.assertEqual(out['fallbacks'], [])

    def test_a_recommendation_may_be_wider_than_the_quotations(self):
        """Run 4 (1 Dec 2026): "each faculty member" in a next step, or "fully" in the standard looked for, is not a
        claim about the institution; in what was found it still is."""
        req = next(r for i in self.area['indicators'] for r in i['requirements'] if r['condition_id'] == self.partial)
        scope = explanations._scope([req])
        explanations._with_documents(scope, self.area)
        entry = {'found': '', 'text': 'A start has been made.',
                 'looked': 'A plan that is fully reviewed by each faculty member.',
                 'next_step': 'Record that each faculty member has read the plan.'}
        errors = []
        explanations._check('row', entry, scope, errors)
        self.assertFalse([e for e in errors if 'wider' in e or 'fully' in e], errors)
        errors = []
        explanations._check('row', dict(entry, found='Each faculty member has read the plan.'), scope, errors)
        self.assertTrue(any('wider' in e for e in errors), errors)

    def test_cards_written_without_the_model_go_through_the_same_checks(self):
        """capability_explain --import: hand-written cards on a stored payload, checked against the run."""
        base = explanations.explain(self.target, self.model(writer))
        for key in explanations.AREA_FIELDS:
            base['areas']['AIQIF-C1'].pop(key, None)
        base['version'] = 'explanations-0.3'
        written, problems = explanations.import_cards(self.target, base, {'AIQIF-C1': card(self.area)}, 'test')
        self.assertEqual(problems, {})
        self.assertEqual(written['version'], explanations.VERSION)
        self.assertTrue(written['areas']['AIQIF-C1']['headline'].startswith('The '))
        self.assertEqual(written['requirements'], base['requirements'])   # the rest is the stored text
        bad = card(self.area)
        bad['strengths'][0]['condition_id'] = next(r['condition_id'] for i in self.area['indicators']
                                                   for r in i['requirements'] if r['result'] not in ('in place', 'partly in place'))
        written, problems = explanations.import_cards(self.target, base, {'AIQIF-C1': bad}, 'test')
        self.assertIn('AIQIF-C1', problems)
        self.assertTrue(written['areas']['AIQIF-C1']['fallback'])   # the reports stay a draft for it
        self.assertNotIn('verdict', written['areas']['AIQIF-C1'])
        code = self.area['indicators'][0]['code']
        with_topics = {**card(self.area), 'topics': {code: 'A strategic plan names a digital priority.'}}
        written, problems = explanations.import_cards(self.target, base, {'AIQIF-C1': with_topics}, 'test')
        self.assertEqual(problems, {})
        self.assertEqual(written['indicators'][code]['verdict'], 'A strategic plan names a digital priority.')
        with_topics['topics'][code] = 'Your plan names three priorities.'   # checked like the model's; the card stands
        written, problems = explanations.import_cards(self.target, base, {'AIQIF-C1': with_topics}, 'test')
        self.assertIn('AIQIF-C1 topics', problems)
        self.assertNotIn('verdict', written['indicators'][code])
        self.assertFalse(written['areas']['AIQIF-C1'].get('fallback'))
        written, problems = explanations.import_cards(self.target, base, {}, 'test')
        self.assertEqual(problems, {'AIQIF-C1': ['no card was given']})
        base['areas']['AIQIF-C1']['fallback'] = True
        _, problems = explanations.import_cards(self.target, base, {'AIQIF-C1': card(self.area)}, 'test')
        self.assertIn('plain wording', problems['AIQIF-C1'][0])

    def test_a_weak_area_card_is_written_from_the_starting_points_it_lists(self):
        """explanations-0.5: a weak area's card lists its step's starting points; its writer sees the same list."""
        near = {'text': 'Your Strategic Plan sets an e-governance target, a starting point for AI.', 'sources': ['p. 3']}
        step = {'kind': 'extend', 'have': [], 'related': [near]}
        target = {**self.target, 'area_scores': {'AIQIF-C1': 4.0},
                  'next_steps': {'actions': {'AIQIF-C1.1:AIQIF-C1.1.F2': step}}}
        self.assertEqual(explanations.area_input('AIQIF-C1', target)['closest_things_on_the_card'], [near['text']])
        self.assertTrue(explanations.explain(target, self.model(writer))['areas']['AIQIF-C1']['closest_seen'])
        for other in ({**target, 'area_scores': {'AIQIF-C1': 40.0}},   # not weak: the card lists strengths
                      {**target, 'next_steps': {'actions': {'AIQIF-C1.1:AIQIF-C1.1.F2': {**step, 'kind': 'start'}}}},
                      {**target, 'next_steps': None}):   # steps not written yet
            self.assertNotIn('closest_things_on_the_card', explanations.area_input('AIQIF-C1', other))
        self.assertFalse(explanations.explain({**target, 'next_steps': None},
                                              self.model(writer))['areas']['AIQIF-C1']['closest_seen'])

    def test_the_institution_word(self):
        self.assertEqual(explanations.institution_word({'institution_type': 'deemed university'}), 'university')
        self.assertEqual(explanations.institution_word({'name': 'ABC Arts College'}), 'college')
        self.assertEqual(explanations.institution_word({}), 'institution')

    def test_every_check_catches_its_claim(self):
        def at(cid, change):
            return lambda entry, requirement: change(entry) if entry['condition_id'] == cid else None
        cases = {
            'an invented number': (self.full, lambda e: e.update(found='The Strategic Plan sets an AI-enabled campus across 40 programmes.')),
            'a quotation not in its quotes': (self.full, lambda e: e.update(found='The plan says "AI in every course".')),
            'an unknown quote id': (self.full, lambda e: e.update(quote_ids=['Q9'])),
            'credit without a quotation': (self.full, lambda e: e.update(quote_ids=[])),
            'an overclaim on partial credit': (self.partial, lambda e: e.update(text='This is fully in place.')),
            'machinery': (self.partial, lambda e: e.update(text='AIQIF-C1.1.F2 is partly met.')),
            # Found in the audit (19 Nov): each of these passed the first version of the checks.
            'a small number licensed only by a page number': (
                self.full, lambda e: e.update(found='The Strategic Plan records 3 AI-enabled campus workshops.')),
            'a number in words': (self.full, lambda e: e.update(found='The Strategic Plan covers an AI-enabled campus in forty programmes.')),
            'scope widened beyond the quotation': (
                self.partial, lambda e: e.update(text='This is partly shown, and AI is used in every department.')),
            'single curly quotes': (self.full, lambda e: e.update(found='The plan says \u2018AI in every classroom\u2019.')),
            'a percentage': (self.partial, lambda e: e.update(text='This is about half shown, around 50%.')),
            'credit that names nothing': (self.full, lambda e: e.update(found='Good work here.')),
            # 0.7 (30 Nov): the house style's vocabulary.
            'second person': (self.full, lambda e: e.update(found='Your Strategic Plan sets an AI-enabled campus.')),
            'owner': (self.partial, lambda e: e.update(next_step='Name an owner for the Strategic Plan.')),
            'absence': (self.partial, lambda e: e.update(text='The institution lacks the rest of it.')),
            # Results-3 (4 Dec 2026): being near something is not evidence of it.
            'on the same page': (self.full, lambda e: e.update(found=e['found'] + ' An AI project is listed on the same page.')),
        }
        nothing = next(r['condition_id'] for r in self.area['indicators'][0]['requirements']
                       if r['result'] == 'not found')
        for name, (cid, change) in cases.items():
            with self.subTest(name):
                answer = writer(self.area, spoil=at(cid or nothing, change))
                passed, errors = explanations.validate(self.area, answer)
                self.assertTrue(errors, name)
                self.assertNotIn(cid or nothing, passed['requirements'])

    def test_partly_in_place_text_says_only_what_is_missing(self):
        """Results-2 (walkthrough audit, 4 Dec 2026): the screens and the detailed report print text under "What is
        missing" after found, so text that says found again is sent back; text about what is missing passes."""
        def restating(entry, requirement):
            if entry['condition_id'] == self.partial:
                entry.update(found='The Governing Council approved the Strategic Plan, which sets an AI-enabled campus.',
                             text='The Governing Council approved the Strategic Plan, but the documents do not show '
                                  'who carries it out.')
        passed, errors = explanations.validate(self.area, writer(self.area, spoil=restating))
        self.assertTrue(any('says again what found says' in e for e in errors), errors)
        self.assertNotIn(self.partial, passed['requirements'])

        def missing_only(entry, requirement):
            if entry['condition_id'] == self.partial:
                entry.update(found='The Governing Council approved the Strategic Plan, which sets an AI-enabled campus.',
                             text='The documents do not show who carries the Strategic Plan out.')
        passed, errors = explanations.validate(self.area, writer(self.area, spoil=missing_only))
        self.assertEqual(errors, [])
        self.assertIn(self.partial, passed['requirements'])
        self.assertIn('What is missing', explanations.rows_prompt())
        self.assertEqual(explanations.restates('AI workshops for faculty are on record, covering Python.',
                                               'AI workshops for faculty are on record, but the documents do not '
                                               'show which role each is aimed at.'),
                         'AI workshops for faculty are on record')

    def test_harmless_slips_are_repaired_not_rejected(self):
        """0.9 (run 4 on live, 1 Dec 2026): found on a practice with no credit, and looked or next_step on one shown in
        full, are never printed, so they are cleared instead of sending the whole pillar to the fallback."""
        nothing = next(r['condition_id'] for r in self.area['indicators'][0]['requirements']
                       if r['result'] == 'not found')

        def spoil(entry, requirement):
            if entry['condition_id'] == nothing:
                entry.update(found='The Strategic Plan mentions an AI-enabled campus.', quote_ids=['Q1'])
            if entry['condition_id'] == self.full:
                entry.update(next_step='Do more.', looked='The plan was read.')
        passed, errors = explanations.validate(self.area, writer(self.area, spoil=spoil))
        self.assertEqual(errors, [])
        self.assertEqual((passed['requirements'][nothing]['found'], passed['requirements'][nothing]['quote_ids']),
                         ('', []))
        self.assertEqual((passed['requirements'][self.full]['next_step'], passed['requirements'][self.full]['looked']),
                         ('', ''))

    def test_an_empty_looked_or_next_step_is_filled_from_the_plain_text(self):
        """0.10 (C9.3.F1, run 4): the model's finding stays; the missing fields come from the checked plain text."""
        spoil = lambda e, r: e.update(looked='', next_step='') if e['condition_id'] == self.partial else None
        passed, errors = explanations.validate(self.area, writer(self.area, spoil=spoil))
        self.assertEqual(errors, [])
        entry = passed['requirements'][self.partial]
        self.assertTrue(entry['looked'] and entry['next_step'])
        self.assertIn('has this on record', entry['found'])

    def test_the_card_is_written_when_the_pillar_summary_fails(self):
        """0.10 (C9, run 4): a pillar summary that names a number not in its input no longer costs the card."""
        def model(system, content, schema_, name):
            answer = stand_in(system, content, schema_, name)
            if name == 'score_explanations':
                answer['area']['looked'] = 'Two of 3 documents were reviewed.'
            return answer
        written = explanations.explain(self.target, model)
        self.assertEqual(written['fallbacks'], [])
        self.assertTrue(all(a.get('headline') for a in written['areas'].values()))

    def test_quotation_ids_are_unique_in_a_pillar_and_a_wrong_one_names_the_right_ones(self):
        ids = [q['id'] for i in self.area['indicators'] for r in i['requirements'] for q in r['quotations']]
        self.assertEqual(len(ids), len(set(ids)))
        full = next(r for i in self.area['indicators'] for r in i['requirements'] if r['condition_id'] == self.full)
        other = next(q['id'] for i in self.area['indicators'] for r in i['requirements']
                     if r['condition_id'] != self.full for q in r['quotations'])
        answer = writer(self.area, spoil=lambda e, r: e.update(quote_ids=[other]) if e['condition_id'] == self.full
                        else None)
        _, errors = explanations.validate(self.area, answer)
        own = ', '.join(q['id'] for q in full['quotations'])
        self.assertIn(f"{self.full}: quote_ids ['{other}'] belong to other requirements; its own quotations are {own}.",
                      errors)

    def test_a_long_verdict_is_told_its_length(self):
        long = 'The plan names an AI-enabled campus and a strategy for it, ' * 6
        problems = explanations._verdict_length('area', long.strip())
        self.assertEqual(len(problems), 1)
        self.assertIn('at most two sentences and 320 characters', problems[0])
        self.assertIn(f'{len(long.strip())} characters', problems[0])
        self.assertEqual(explanations._verdict_length('area', 'Short. Fine.'), [])

    def test_summaries_are_checked_too(self):
        code = self.area['indicators'][0]['code']
        for name, change in {'an overclaim': {'text': 'The institution fully meets this.'},
                             'an invented quotation': {'found': 'The plan promises "AI for all students".'},
                             'second person': {'text': 'You have made a start.'},
                             'a number not in its counts': {'text': '3 of these are in place.'},
                             'widened scope': {'text': 'AI runs across the college.'}}.items():
            with self.subTest(name):
                answer = writer(self.area)
                answer['indicators'][0].update(change)
                passed, errors = explanations.validate(self.area, answer)
                self.assertNotIn(code, passed['indicators'])
        answer = writer(self.area)
        answer['indicators'][0]['text'] = '1 of the 6 requirements is shown in full, and 1 is partly shown.'
        passed, errors = explanations.validate(self.area, answer)
        self.assertIn(code, passed['indicators'], errors)   # true counts are allowed
        answer = writer(self.area, spoil=lambda e, r: e.update(found='The Strategic Plan, page 3, sets "an AI-enabled campus".')
                        if e['condition_id'] == self.full else None)
        self.assertIn(self.full, explanations.validate(self.area, answer)[0]['requirements'])   # a real page is fine

    def test_a_topic_verdict_is_checked_and_carried_to_the_report(self):
        code = self.area['indicators'][0]['code']
        answer = writer(self.area)
        answer['indicators'][0]['verdict'] = 'A strategic plan names a digital priority. Its delivery is not yet shown.'
        passed, errors = explanations.validate(self.area, answer)
        self.assertEqual(passed['indicators'][code]['verdict'],
                         'A strategic plan names a digital priority. Its delivery is not yet shown.', errors)
        for name, verdict in {'a number': 'Three plans name a digital priority.',
                              'you': 'Your plan names a digital priority.',
                              'three sentences': 'A plan exists. It names a priority. Delivery is not shown.',
                              'widened scope': 'AI runs across the college.',
                              'a cut-off quotation': 'The plan says "AI is introduced in".'}.items():
            with self.subTest(name):
                answer = writer(self.area)
                answer['indicators'][0]['verdict'] = verdict
                self.assertNotIn(code, explanations.validate(self.area, answer)[0]['indicators'])
        answer = writer(self.area)
        answer['indicators'][0]['verdict'] = ''   # left out: the report prints the plain line
        passed, _ = explanations.validate(self.area, answer)
        self.assertNotIn('verdict', passed['indicators'][code])
        attached = explanations.attach({'records': [], 'result': {'indicators': [{'code': code}],
                                                                  'documented': {'indicators': [{'code': code}]}}},
                                       {'requirements': {}, 'areas': {}, 'version': explanations.VERSION,
                                        'indicators': {code: {'text': 't', 'verdict': 'A plan exists.'}}})
        self.assertEqual(attached['result']['documented']['indicators'][0]['explanation']['verdict'], 'A plan exists.')

    def test_the_result_follows_the_credit_whatever_else_happened(self):
        target = copy.deepcopy(self.target)
        record = next(r for r in target['records'] if r['condition_id'] == self.partial)
        record['state'] = 'conflicting'   # sources disagree, but part of it is credited
        target['merge'] = [{'condition_id': self.partial, 'decision': 'lowered'}]
        requirement = explanations.area_input('AIQIF-C1', target)['indicators'][0]['requirements'][1]
        self.assertEqual(requirement['result'], 'partly in place')
        self.assertIn('disagree', requirement['note'])
        self.assertIn('contradicts', requirement['changed_after_follow_up'])
        fallback = explanations.fallback_requirement(requirement, explanations.area_input('AIQIF-C1', target)['indicators'][0])
        self.assertIn('shows otherwise', fallback['text'])
        self.assertTrue(fallback['found'])   # what is still credited is still said

    def test_wording_found_in_test_13_is_sent_back(self):
        # Test 13 (20 Nov): eight documents in "where we looked". The voice is third person since 0.7 (30 Nov).
        cases = {
            'second person': (self.partial, {'text': 'You have partly shown this.'}),
            'credit that names nothing': (self.full, {'found': 'The Strategic Plan shows this.'}),
        }
        self.area['documents_searched']['names'] += ['the Criteria 3 files', 'the AICTE files']
        for name, (cid, change) in cases.items():
            with self.subTest(name):
                answer = writer(self.area, spoil=lambda e, r: e.update(change) if e['condition_id'] == cid else None)
                passed, errors = explanations.validate(self.area, answer)
                self.assertNotIn(cid, passed['requirements'], name)
        answer = writer(self.area)
        for entry in answer['indicators']:
            entry.update(found='A clear start is in place.', text='Some practices are in place.', next_step='See below.')
        passed, errors = explanations.validate(self.area, answer)
        self.assertEqual(len(passed['indicators']), 4, errors)   # third-person summaries pass since 0.7
        answer = writer(self.area, spoil=lambda e, r: e.update(looked='Every document submitted was reviewed; the '
                                                                     'closest passages were in Strategic Plan and Self-Study Report 2024.')
                        if e['condition_id'] == self.partial else None)
        self.assertIn(self.partial, explanations.validate(self.area, answer)[0]['requirements'])   # three or fewer is fine
        # More than three: "where we looked" is not printed in the v6 reports, so it is cleared, not sent back (fail
        # small, 1 Dec 2026).
        answer = writer(self.area, spoil=lambda e, r: e.update(looked='We read Strategic Plan, Self-Study Report 2024, '
                                                                     'the Criteria 3 files and the AICTE files.')
                        if e['condition_id'] == self.partial else None)
        kept = explanations.validate(self.area, answer)[0]['requirements'][self.partial]
        self.assertEqual(kept['looked'], '')

    def test_document_names_and_groups(self):
        self.assertEqual(explanations._readable('criteria 3 - 3.2.1 (1).pdf'), ('Criteria 3 (3.2.1)', 'Criteria 3'))
        # The naming rule (1 Dec 2026): the standard accreditation documents by their proper names.
        self.assertEqual(explanations._readable('NAAC SSR  Latest Self-Study Report.pdf'), ('Self-Study Report', None))
        self.assertEqual(explanations._readable('AQAR 2022-23.pdf'), ('Annual Quality Assurance Report 2022-23', None))
        self.assertEqual(explanations._readable('Syllabi & BOS Curriculum Minutes.pdf'),
                         ('Syllabi and Board of Studies Curriculum Minutes', None))
        self.assertEqual(explanations._readable('AICTE Approval - AICTE-Engineering-Approvals-Upto-2026.pdf'),
                         ('AICTE Approval', 'AICTE Approval'))   # a raw file name inside a group is left out
        self.assertEqual(explanations._readable('Copy of Strategic Plan.pdf'), ('Strategic Plan', None))
        clash = explanations.document_names([{'document_id': 'a', 'filename': 'NAAC SSR Latest Self-Study Report.pdf'},
                                             {'document_id': 'b', 'filename': 'SSR criterion 3 data.pdf'}])
        self.assertEqual(clash, {'a': 'NAAC Self-Study Report', 'b': 'SSR criterion 3 data'})   # never one name twice
        self.assertEqual(explanations._readable(''), ('an uploaded document', None))
        # Global-10 (4 Dec 2026): files the rule still names alike are cited by their exact file names.
        copies = explanations.document_names([{'document_id': 'd0', 'filename': 'criteria 6 - d.pdf'},
                                              {'document_id': 'd1', 'filename': 'criteria 6 - d (1).pdf'},
                                              {'document_id': 'x', 'filename': 'criteria 6 - e.pdf'}])
        self.assertEqual(copies, {'d0': 'Criteria 6 - d.pdf', 'd1': 'Criteria 6 - d (1).pdf', 'x': 'Criteria 6 (e)'})
        manifest = [{'document_id': f'c{n}', 'filename': f'criteria 3 - 3.{n}.pdf'} for n in range(5)]
        manifest += [{'document_id': 'ssr', 'filename': 'SSR.pdf'}, {'document_id': 'aq', 'filename': 'AQAR.pdf'},
                     {'document_id': 'bp', 'filename': 'Best Practice.pdf'}]
        names, groups = explanations.document_names(manifest), explanations.document_groups(manifest)
        sources = {f's{n}': {'document_id': f'c{n}', 'page_number': 1} for n in range(5)}
        sources.update({'t1': {'document_id': 'ssr'}, 't2': {'document_id': 'aq'}, 't3': {'document_id': 'bp'},
                        't4': {'document_id': 'ssr'}})
        trace = {'source_ids': [f's{n}' for n in range(5)] + ['t1', 't4', 't2', 't3']}
        looked = [d['document'] for d in explanations._looked(trace, sources, names, groups)]
        self.assertEqual(looked[:2], ['the Criteria 3 files', 'Self-Study Report'])   # five files read as one source, most first
        self.assertEqual(len(looked), explanations.MAX_LOOKED)

    def test_quoting_exact_words_from_a_quotation_passes(self):
        answer = writer(self.area, spoil=lambda e, r: e.update(found='The plan sets "an AI-enabled campus" as a goal.')
                        if e['condition_id'] == self.full else None)
        passed, errors = explanations.validate(self.area, answer)
        self.assertEqual(errors, [])
        self.assertIn(self.full, passed['requirements'])

    def test_a_rejected_area_is_asked_again_with_its_problems(self):
        bad = writer(self.area, spoil=lambda e, r: e.update(found='Across 40 programmes.')
                     if e['condition_id'] == self.full else None)
        model = self.model(bad, writer)
        written = explanations.explain(self.target, model)
        self.assertEqual((written['calls'], written['fallbacks']), (4, []))   # findings twice, the card, the summary
        self.assertIn('your_previous_answer_had_these_problems', model.calls[1])
        self.assertIn('the number 40', model.calls[1])

    def test_what_still_fails_gets_a_plain_fallback_and_never_an_unchecked_claim(self):
        bad = writer(self.area, spoil=lambda e, r: e.update(found='Across 40 programmes.')
                     if e['condition_id'] == self.full else None)
        written = explanations.explain(self.target, self.model(bad, bad))
        self.assertEqual(written['fallbacks'], [self.full])
        fallback = written['requirements'][self.full]
        self.assertTrue(fallback['fallback'])
        self.assertTrue(fallback['found'])   # built from the result (1 Dec 2026), not a raw quotation
        self.assertNotIn('40 programmes', str(written))
        self.assertTrue(written['errors']['AIQIF-C1'])
        # A model that returns nothing usable: every entry falls back, still complete.
        written = explanations.explain(self.target, self.model({}, {}))
        self.assertEqual(len(written['requirements']), 24)
        self.assertEqual(len(written['fallbacks']), 24 + 4 + 1)
        partial = written['requirements'][self.partial]
        self.assertTrue(partial['next_step'].startswith('Show '))
        self.assertIn('Strategic Plan', partial['looked'])

    def test_a_failed_request_leaves_its_area_on_the_fallback_when_told_to(self):
        """One timeout used to fail the whole explanation job with nothing stored (audit B4)."""
        from apps.extraction.exceptions import RecoverableExtractionError
        target = {**self.target, 'rubric': release()}   # all nine areas

        def model(system, content, schema, name):
            import json as _json
            payload = _json.loads(content)
            if payload.get('area') == 'AIQIF-C2':
                raise RecoverableExtractionError('timed out')
            return stand_in(system, content, schema, name)
        with self.assertRaises(RecoverableExtractionError):
            explanations.explain(target, model)
        written = explanations.explain(target, model, concurrency=4,
                                       skip_error=lambda exc: isinstance(exc, RecoverableExtractionError))
        self.assertEqual(len(written['requirements']), 216)
        self.assertIn('AIQIF-C2', written['errors'])
        self.assertIn('AIQIF-C2', written['fallbacks'])
        c1 = [r['condition_id'] for r in target['records'] if r['condition_id'].startswith('AIQIF-C1.')]
        self.assertFalse(set(c1) & set(written['fallbacks']))

    def test_areas_written_side_by_side_give_the_same_result_and_respect_the_call_cap(self):
        target = {**self.target, 'rubric': release()}   # all nine areas
        model = stand_in
        one = explanations.explain(target, model)
        four = explanations.explain(target, model, concurrency=4)
        self.assertEqual((one['calls'], four['calls']), (19, 19))   # findings and card for each pillar, one summary
        self.assertEqual(one['requirements'], four['requirements'])
        self.assertEqual(list(one['areas']), list(four['areas']))   # assembled in area order
        capped = explanations.explain(target, model, concurrency=4, max_calls=5)
        self.assertEqual(capped['calls'], 5)
        self.assertEqual(len(capped['requirements']), 216)   # the rest fall back, still complete

    def test_attach_puts_explanations_where_the_front_end_reads_them(self):
        written = explanations.explain(self.target, self.model(writer))
        assessment = {'records': copy.deepcopy(self.target['records']),
                      'result': {'indicators': [{'code': i['code']} for i in self.rubric['indicators']],
                                 'documented': {'indicators': [{'code': i['code'], 'score': 10}
                                                               for i in self.rubric['indicators']],
                                                'pillars': [{'code': 'AIQIF-C1', 'score': 10}]}}}
        out = explanations.attach(assessment, written)
        self.assertEqual(out['records'][0]['explanation']['found'], written['requirements'][self.full]['found'])
        self.assertIsNone(out['records'][0]['explanation']['next_step'])   # empty fields read as absent
        self.assertIn('text', out['result']['indicators'][0]['explanation'])
        self.assertEqual(out['result']['documented']['pillars'][0]['explanation']['text'], 'A solid start has been made.')
        self.assertNotIn('explanation', assessment['records'][0])   # the stored payload is never changed
        self.assertIs(explanations.attach(assessment, None), assessment)
