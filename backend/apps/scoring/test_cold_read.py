"""The cold read (capability/cold_read.py): what is read, how it is sampled, and how answers are counted."""
from django.test import SimpleTestCase

from .capability import cold_read


class ColdReadTests(SimpleTestCase):
    def setUp(self):
        self.explanations = {
            'executive': {'governing_sentence': 'The College is rated Getting there, at 20 out of 100.',
                          'key_findings': [{'text': 'No one is named as responsible for student data.'}],
                          'priorities': [{'title': 'Written rules for using AI', 'text': 'There is no written guidance.'}]},
            'areas': {'AIQIF-C2': {'headline': 'The College has a plagiarism policy.', 'verdict': '',
                                   'gaps': [{'text': 'The documents do not show who decides on new AI tools.'}],
                                   'strengths': [{'text': 'An established ethics committee.'}]}},
            'requirements': {'AIQIF-C2.1.F1': {'found': 'A policy is on record.', 'text': 'This is partly in place.',
                                               'next_step': 'Extend the policy to AI.'},
                             'AIQIF-C2.1.F2': {'text': 'Plain wording.', 'fallback': True}}}
        self.steps = {'actions': {'AIQIF-C2.1:x': {'action': 'Extend the Plagiarism Policy to AI.',
                                                   'builds_on': 'the Plagiarism Policy'}}}
        self.plan = {'pillars': {'AIQIF-C2': {'aims': {'F': 'a written AI use policy'},
                                              'tasks': [{'action': 'Draft the policy.',
                                                         'steps': [{'step': 'Ask the IQAC.', 'submit': 'the draft'}]}]}}}

    def test_everything_a_reader_meets_and_nothing_on_plain_wording(self):
        items = cold_read.written_text(self.explanations, self.steps, self.plan)
        texts = [i['text'] for i in items]
        self.assertEqual(texts[0], 'The College is rated Getting there, at 20 out of 100.')
        self.assertIn('Written rules for using AI. There is no written guidance.', texts)
        self.assertIn('This builds on the Plagiarism Policy.', texts)
        self.assertIn('By the end: a written AI use policy', texts)
        self.assertIn('Record to keep: the draft', texts)
        self.assertNotIn('Plain wording.', texts)   # a fallback is the code's, not a writer's

    def test_the_sample_is_spread_and_the_same_every_time(self):
        items = [{'where': str(n), 'text': f'Sentence {n}.'} for n in range(100)]
        a, b = cold_read.sample(items, 10), cold_read.sample(items, 10)
        self.assertEqual(a, b)
        self.assertEqual([i['where'] for i in a], [str(n) for n in range(0, 100, 10)])
        self.assertEqual(len(cold_read.sample(items[:5], 10)), 5)

    def test_answers_are_counted_and_terms_tallied(self):
        items = [{'where': 'a', 'text': 'One.'}, {'where': 'b', 'text': 'Two.'}, {'where': 'c', 'text': 'Three.'}]
        seen = {}

        def model(system, content, schema, name):
            seen.update(system=system, name=name)
            return {'sentences': [{'n': 1, 'restated': 'one', 'terms': [], 'reading': 'clear'},
                                  {'n': 2, 'restated': 'two', 'terms': ['Partly evidenced'], 'reading': 'unclear'}]}
        out = cold_read.read(items, model)
        self.assertIn('never seen the framework', seen['system'])
        self.assertEqual(out['counts'], {'clear': 1, 'effort': 0, 'unclear': 1, 'not read': 1, 'sentences': 3,
                                         'with_terms': 1})
        self.assertEqual(out['terms'], {'partly evidenced': 1})
