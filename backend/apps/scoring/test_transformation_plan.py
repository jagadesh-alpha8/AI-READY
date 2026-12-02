"""The transformation plan's code side and checks (capability/transformation_plan.py), without the product flow."""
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
        self.assertEqual(result['tasks'][0], task)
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
                     {'id': 'R1', 'topic': 'Policy', 'practice': 'AI use policy', 'what_it_asks': 'A policy covers AI use.',
                      'done_when': 'Done when an approved policy covers AI use.', 'status': 'Not evidenced'},
                     {'id': 'R2', 'topic': 'Policy', 'practice': 'Policy owner', 'what_it_asks': 'The policy has an owner.',
                      'done_when': 'Done when the policy names who is responsible.', 'status': 'Not evidenced'}]},
                     {'phase': 'practice', 'practices': [
                         {'id': 'R3', 'topic': 'Policy', 'practice': 'Policy applied', 'what_it_asks': 'The policy is applied.',
                          'done_when': 'Done when records show the policy applied.', 'status': 'Partly evidenced'}]}],
                 'passages': [{'id': 'P1', 'role': 'related', 'where': 'Self-Study Report, page 141', 'close': True,
                               'text': 'The Plagiarism Policy is administered by the Internal Quality Assurance Cell.'}]}
        back = {'R1': 'AIQIF-C2.1.F1', 'R2': 'AIQIF-C2.1.F2', 'R3': 'AIQIF-C2.1.A1'}
        return given, back

    def answer(self, **change):
        out = {'aims': [{'phase': 'foundations', 'text': 'The responsible use of AI is governed by an approved policy.'},
                        {'phase': 'practice', 'text': 'The policy is applied and its use is recorded.'}],
               'tasks': [{'practice_ids': ['R1', 'R2'], 'action': 'Extend the Plagiarism Policy to cover the use of AI.',
                          'how': 'Add a section on AI use and name who keeps it up to date.',
                          'builds_on': 'the Plagiarism Policy',
                          'owner': {'name': 'Internal Quality Assurance Cell', 'kind': 'named_in_documents',
                                    'passage_id': 'P1'}},
                         {'practice_ids': ['R3'], 'action': 'Record each review under the extended policy.',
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
                {'phase': 'foundations', 'practices': [{'id': 'R1', 'topic': 'Policy', 'practice': 'AI use policy',
                                                        'what_it_asks': 'x', 'done_when': 'Done when x',
                                                        'status': 'Not evidenced'}]}]}, {'R1': 'AIQIF-C2.1.F1'})):
            result = tp.write_pillar(pillar, target, model, lambda: True)
        self.assertEqual(calls, ['transformation_plan'] * 3)
        self.assertEqual(result['fallbacks'], ['AIQIF-C2.1.F1'])
        self.assertEqual(result['tasks'][0]['action'], 'AI use policy')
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
