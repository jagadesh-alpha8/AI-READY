"""The house style every writer follows (capability/house_style.py): prompts built from one preamble and the glossary,
and the vocabulary and style tiers of check."""
from django.test import SimpleTestCase

from .capability import explanations, glossary, house_style


class HouseStyleTests(SimpleTestCase):
    def test_every_prompt_carries_the_preamble_the_framework_and_its_register(self):
        report = house_style.prompt(house_style.REPORT, 'Task: write.', 'university')
        for name in glossary.pillars().values():
            self.assertIn(name, report)
        for tier, _ in glossary.tiers():
            self.assertIn(tier, report)
        self.assertIn('the university', report)
        self.assertIn('Never write "you" or "your"', report)
        self.assertTrue(report.rstrip().endswith('Task: write.'))
        question = house_style.prompt(house_style.QUESTION, 'Task: ask.')
        self.assertIn('the one place "you" and "your" belong', question)
        self.assertIn('Sample College', report)   # invented examples only

    def test_the_explanation_prompts_are_built_from_it(self):
        self.assertIn('Results.', explanations.rows_prompt('college'))
        card = explanations.card_prompt('college')
        self.assertIn('beginning "The college"', card)
        self.assertNotIn('{word}', card)

    def test_vocabulary(self):
        problems = lambda text, **kw: house_style.vocabulary_problems('x', text, **kw)
        self.assertTrue(problems('Your plan names a priority.'))
        self.assertEqual(problems('Please provide your policy.', register=house_style.QUESTION), [])
        self.assertTrue(problems('No owner is named for the data.'))
        self.assertTrue(problems('The institution lacks a policy.'))
        self.assertTrue(problems('The college has no AI policy.'))
        # The institution's own words are its names for its own things.
        self.assertEqual(problems('The Data Owner register is kept.', allowed='the data owner register'), [])
        self.assertEqual(problems('Responsibility for the data is not assigned in the documents reviewed.'), [])

    def test_the_reader_sees_in_place_and_never_a_filing_number(self):
        """3 Dec 2026 (Harsha's notes): "evidenced" is the assessors' word; a section or criterion number is where a
        thing was filed, never its name."""
        problems = lambda text, **kw: house_style.vocabulary_problems('x', text, **kw)
        self.assertTrue(problems('A route for escalating decisions is partly evidenced.'))
        self.assertEqual(problems('The documents do not show who decides on new AI tools.'), [])
        self.assertTrue(problems('This builds on the list of documents uploaded under Criteria 2 (2.4.4).'))
        self.assertTrue(problems('As Metric 3.1.2 shows, the college runs workshops.'))
        # Even when the institution's own document says it: its documents are where the numbers come from.
        self.assertTrue(problems('It builds on 2.4.4.', allowed='uploaded under criteria 2 (2.4.4)'))
        # A date or a version number is not a filing place.
        self.assertEqual(problems('The policy was approved on 02.04.2025.'), [])
        self.assertEqual(problems('The college runs Moodle version 4.1.2.'), [])
        # A question may still say "you".
        self.assertEqual(problems('Please send the policy you approved.', register=house_style.QUESTION), [])

    def test_the_preamble_names_the_first_time_reader_and_the_results(self):
        text = house_style.prompt(house_style.REPORT, 'Your task: x.')
        flat = ' '.join(text.split())
        for phrase in ('None of them has seen the assessment framework', 'officer who will carry out its recommendations',
                       'in place (a document shows all of it)', 'Never write "evidenced"',
                       "never a document's heading as the name of a thing"):
            self.assertIn(phrase, flat)

    def test_style_is_counted_never_rejected(self):
        notes = house_style.style_notes('The college will leverage a robust programme. It will organize the '
                                        'program. ' + 'word ' * 35 + '.')
        self.assertEqual(notes['filler'], 2)
        self.assertEqual(notes['american'], 2)   # organize, program
        self.assertEqual(notes['long_sentences'], 1)
        self.assertEqual(house_style.style_notes('The AI Program runs.', allowed='ai program')['american'], 0)
        self.assertEqual(house_style.add_notes({'filler': 1}, {'filler': 2, 'american': 1}),
                         {'filler': 3, 'american': 1})
