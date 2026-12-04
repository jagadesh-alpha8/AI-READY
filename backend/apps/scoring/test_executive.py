"""The executive summary (capability/executive.py): written once per run over the nine finished pillar cards, every
claim tied back to the cards, the foundational practices and the written steps."""
import copy

from django.test import SimpleTestCase

from .capability import executive, explanations, presentation
from .test_explanations import ExplanationTests, summary_from_input, stand_in


class ExecutiveSummaryTests(SimpleTestCase):
    def setUp(self):
        base = ExplanationTests('test_the_institution_word')
        base.setUp()
        self.target = {**base.target, 'overall_score': 26.2, 'area_scores': {'AIQIF-C1': 34.0},
                       'institution_word': 'university',
                       'next_steps': {'actions': {'AIQIF-C1.2:AIQIF-C1.2.F1': {'action': 'Confirm and document the '
                                                                               'decision route for AI.'}}}}
        self.written = explanations.explain(self.target, stand_in)
        self.given = executive.summary_input(self.target, self.written)

    def test_the_input_is_the_run_and_its_written_cards(self):
        self.assertEqual(self.given['overall'], {'score': 26, 'tier': 'Getting there', 'next_tier': 'Prepared',
                                                 'tier_meaning': self.given['overall']['tier_meaning']})
        self.assertEqual(len(self.given['pillars']), 9)
        c1 = next(p for p in self.given['pillars'] if p['code'] == 'AIQIF-C1')
        self.assertTrue(c1['headline'].startswith('The university'))
        rows = self.given['foundations_not_in_place']
        self.assertTrue(rows and all(p['condition_id'].rsplit('.', 1)[-1].startswith('F') for r in rows
                                     for p in r['practices']))
        self.assertEqual(self.given['steps'][0]['pillar'], 'AIQIF-C1')

    def test_a_valid_summary_reaches_page_one(self):
        summary = self.written['executive']
        self.assertIsNotNone(summary, self.written['errors'])
        self.assertIn('26 out of 100', summary['governing_sentence'])
        self.assertEqual(summary['priorities'][0]['step_id'], 'AIQIF-C1.2:AIQIF-C1.2.F1')
        action = {'key': 'AIQIF-C1.2:AIQIF-C1.2.F1', 'area': 'Leadership and investment', 'view': {'title': 'T'}}
        view = presentation.executive_view(summary, [action], presentation.level(26.2), 41.7)
        self.assertEqual(view['steps'][0]['step'], {'title': 'T'})
        self.assertEqual((view['next_tier'], view['next_from'], view['basics_whole']), ('Prepared', 40, 42))

    def test_every_check_catches_its_claim(self):
        good = summary_from_input(self.given)
        self.assertEqual(executive.check(self.given, good)[1], [])
        first = good['key_findings'][0]
        prio = good['priorities'][0]
        other = next(p['condition_id'] for r in self.given['foundations_not_in_place'] for p in r['practices']
                     if p['condition_id'] != prio['condition_ids'][0])
        labels = [p['label'] for r in self.given['foundations_not_in_place'] for p in r['practices']
                  if len(p['label'].split()) >= 2][:2]
        names = [p['name'] for p in self.given['pillars']][:2]
        cases = {
            'must begin': {'governing_sentence': 'Rated Getting there, at 26 out of 100.'},
            'name the rating tier': {'governing_sentence': 'The university scores 26 out of 100 overall.'},
            'as "26 out of 100"': {'governing_sentence': 'The university is rated Getting there overall.'},
            'third person': {'governing_sentence': 'The university is rated Getting there, at 26 out of 100, and '
                                                   'your work shows.'},
            'list the pillars': {'key_findings': [dict(first, pillar_codes=[])] * 3},
            "pillars' cards say": {'key_findings': [dict(first, text='Leadership and investment is excellent '
                                                                     'overall throughout.')] * 3},
            'lists 1 pillars': {'key_findings': [dict(first, text=first['text'] + ' Across three pillars.')] * 3},
            'no numbers': {'key_findings': [dict(first, text=first['text'] + ' 12 times.')] * 3},
            'do not name a rating tier': {'priorities': [dict(prio, text=prio['text'] + ' That reaches Prepared.')]},
            'not in one of its pillars': {'priorities': [dict(prio, condition_ids=[other],
                                                              pillar_codes=['AIQIF-C2'])]},
            'step_id must be': {'priorities': [dict(prio, step_id='AIQIF-C9.1:AIQIF-C9.1.F1')]},
            'give 3': {'key_findings': [first]},
            # 3 Dec 2026: a priority is a plain title and a sentence, never pasted labels; findings list pillars apart.
            'title: a plain noun phrase': {'priorities': [dict(prio, title='')]},
            'pastes requirement labels': {'priorities': [dict(prio, text=f"Address {labels[0]} and {labels[1]}.")]},
            'lists pillars by name': {'key_findings': [dict(first, text=first['text'] + f' {names[0]} and {names[1]}.')] * 3},
            'evidenced': {'priorities': [dict(prio, text=prio['text'] + ' It is not evidenced.')]},
            # Overview-3 (4 Dec 2026): the first finding is the main strength, never a gap.
            'the first finding is the main strength': {'key_findings': [
                dict(first, text='No review of AI results is on record in this pillar.')] + good['key_findings'][1:]},
        }
        for words, change in cases.items():
            with self.subTest(words):
                summary, problems = executive.check(self.given, {**copy.deepcopy(good), **change})
                self.assertIsNone(summary)
                self.assertTrue(any(words in p for p in problems), problems)

    def test_no_next_tier_means_no_priorities(self):
        given = copy.deepcopy(self.given)
        given['overall'].update(tier='Leading', next_tier=None, score=85)
        good = summary_from_input(given)
        good['governing_sentence'] = 'The university is rated Leading, at 85 out of 100: AI is embedded throughout.'
        self.assertEqual(executive.check(given, good)[1], [])
        bad = dict(good, priorities=summary_from_input(self.given)['priorities'])
        self.assertTrue(any('leave them empty' in p for p in executive.check(given, bad)[1]))

    def test_a_summary_that_still_fails_is_left_out_and_the_cards_stand(self):
        def model(system, content, schema, name):
            if name == 'executive_summary':
                return {'governing_sentence': 'Good work.', 'key_findings': [], 'priorities': []}
            return stand_in(system, content, schema, name)
        written = explanations.explain(self.target, model)
        self.assertIsNone(written['executive'])
        self.assertTrue(written['errors']['executive'])
        self.assertNotIn('AIQIF-C1', written['fallbacks'])
        self.assertEqual(written['calls'], 4)   # findings, card, summary twice
