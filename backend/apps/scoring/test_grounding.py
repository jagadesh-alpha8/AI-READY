"""grounding.py (1 Dec 2026): names and strong words against the evidence a sentence rests on."""
from django.test import SimpleTestCase

from .capability.grounding import names_not_in, strong_words


class GroundingTests(SimpleTestCase):
    def test_a_name_must_come_from_the_evidence(self):
        support = 'The IQAC reviews the Perspective Plan each year. Plagiarism is checked with Turnitin.'
        self.assertEqual(names_not_in('The college checks work with DrillBit and Turnitin.', support), ['DrillBit'])
        self.assertEqual(names_not_in('The college reviews its Perspective Plan.', support), [])

    def test_an_abbreviation_and_its_full_name_are_one_name(self):
        # Spelled out by the house style, abbreviated in the documents, and the other way round.
        self.assertEqual(names_not_in('The plan is reviewed by the Internal Quality Assurance Cell (IQAC).',
                                      'Minutes of the IQAC meeting.'), [])
        self.assertEqual(names_not_in('The IQAC meets each term.', 'The Internal Quality Assurance Cell met.'), [])
        self.assertEqual(names_not_in('The Research Advisory Committee (RAC) meets.',
                                      'The Research Advisory Committee (RAC) approved the projects.'), [])
        self.assertEqual(names_not_in('The RAC approved it.', 'The Research Advisory Committee (RAC) approved it.'), [])

    def test_a_sentences_first_word_and_common_words_are_not_names(self):
        self.assertEqual(names_not_in('Records show AI in the syllabus. In March the plan changed.', 'syllabus'), [])

    def test_strong_words_unless_the_evidence_uses_them(self):
        self.assertEqual(strong_words('An established review cycle.', 'a review was held'), ['established'])
        self.assertEqual(strong_words('An established review cycle.', 'the established review cycle'), [])


class SpellOutTests(SimpleTestCase):
    def test_an_abbreviation_is_spelled_out_once_per_piece(self):
        from .capability.grounding import spell_out
        self.assertEqual(spell_out(['The IQAC reviews the plan.', "The IQAC's minutes record it."]),
                         ['The Internal Quality Assurance Cell (IQAC) reviews the plan.', "The IQAC's minutes record it."])
        # Already introduced, or its full name came first: left alone. AI is never spelled out.
        self.assertEqual(spell_out(['The Internal Quality Assurance Cell (IQAC) and AI.', 'The IQAC meets.']),
                         ['The Internal Quality Assurance Cell (IQAC) and AI.', 'The IQAC meets.'])

    def test_unknown_abbreviations_are_counted_not_guessed(self):
        from .capability.grounding import spell_out, unexpanded
        self.assertEqual(spell_out(['The CDC meets.']), ['The CDC meets.'])
        self.assertEqual(unexpanded('The CDC meets.'), ['CDC'])
        self.assertEqual(unexpanded('The Career Development Cell (CDC) meets; the CDC reports.'), [])


class HyphenTests(SimpleTestCase):
    def test_a_hyphenated_name_is_read_by_its_stem_except_ai(self):
        self.assertEqual(names_not_in('The college runs ICT-enabled classrooms.', 'ICT facilities in every room'), [])
        self.assertEqual(names_not_in('The college has an AI-based checker.', 'a plagiarism checker'), ['AI-based'])
        self.assertEqual(names_not_in('The college has an AI-based checker.', 'an AI based checker'), [])


class OwnExpansionTests(SimpleTestCase):
    """The writer may spell out an abbreviation the documents use only in its short form (1 Dec 2026)."""

    SUPPORT = 'The institution has an MoU with NASSCOM for training. CIIC runs events.'

    def test_initials(self):
        from apps.scoring.capability.grounding import initials_match
        self.assertTrue(initials_match('National Association of Software and Service Companies', 'NASSCOM'))
        self.assertTrue(initials_match('Memorandum of Understanding', 'MoU'))
        self.assertTrue(initials_match("Institution's Innovation Council", 'IIC'))
        self.assertFalse(initials_match('Centre for Innovation and Incubation', 'CIIC'))
        self.assertFalse(initials_match('The Board', 'TBX'))

    def test_spelled_out_name_passes_when_short_form_is_in_the_evidence(self):
        text = 'Training runs with the National Association of Software and Service Companies (NASSCOM).'
        self.assertEqual(names_not_in(text, self.SUPPORT), [])

    def test_wrong_initials_still_fail(self):
        text = 'The Centre for Innovation and Incubation (CIIC) runs events.'
        self.assertEqual(names_not_in(text, self.SUPPORT), ['Centre', 'Innovation', 'Incubation'])

    def test_short_form_not_in_the_evidence_still_fails(self):
        text = 'Training with the Software Technology Parks of India (STPI).'
        self.assertIn('STPI', names_not_in(text, self.SUPPORT))
