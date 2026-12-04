"""The plain presentation rules behind the leadership and detailed reports (capability/presentation.py)."""
from django.test import SimpleTestCase

from .capability import presentation as p


class PresentationRuleTests(SimpleTestCase):
    def test_quotes_prefer_full_sentences_about_ai_over_titles_and_table_rows(self):
        sentence = 'The focus areas of the Incubation Centre at VISTAS are Automations, IoT and Artificial Intelligence.'
        self.assertGreater(p.quote_quality(sentence, 1.0), p.quote_quality(sentence, 0.5))
        for bad in ('CURRICULUM & SYLLABUS', 'S. No: 48 | Programme: B.Tech CSE | Appeared: 58 | Passed: 56',
                    '[Table 1 on page 37 -- columns: Number of students]', '24DBBA28: 1. To introduce advanced data analysis tools.',
                    'Short.'):
            self.assertEqual(p.quote_quality(bad, 1.0), 0, bad)
        long = 'Every year the college runs an audit. ' * 10
        self.assertLessEqual(len(p.display_quote(long)), 190)
        self.assertTrue(p.display_quote(long).endswith('.'))

    def test_clean_text_drops_criterion_codes_and_names_a_document_once(self):
        names = ['NAAC SSR Latest Self-Study Report']
        text = ('The NAAC SSR Latest Self-Study Report shows audits, and registers in criteria 1 - 1.4.1 and criteria 6 - h. '
                'The NAAC SSR Latest Self-Study Report also shows surveys.')
        out = p.clean_text(text, names)
        self.assertEqual(out.count('NAAC SSR Latest Self-Study Report'), 1)
        self.assertIn('The same document also shows surveys.', out)
        self.assertNotIn('1.4.1', out)
        self.assertIn('the NAAC criterion files', out)
        self.assertEqual(p.doc_label('NAAC SSR  Latest Self-Study Report.pdf'), 'Self-Study Report')

    def test_one_step_per_area_the_basics_first_weakest_area_first(self):
        def indicator(code, weight):
            return {'code': code, 'pillar': code.split('.')[0], 'name': code, 'weight_units': weight,
                    'conditions': [{'id': f'{code}.{s}', 'text': f'practice {s}'} for s in ('F1', 'F2', 'A1', 'A2', 'O1', 'O2')]}
        result = {'indicators': [indicator(f'AIQIF-C{a}.{i}', 20 if i == 4 else 10) for a in (1, 2, 3, 4) for i in (1, 2, 3, 4)],
                  'documented': {'indicators': [{'code': 'AIQIF-C3.2', 'score': 10.0}]}}
        records = {f'AIQIF-C1.{i}.F{n}': {'credit': 1.0} for i in (1, 2, 3, 4) for n in (1, 2)}   # C1's basics shown
        records['AIQIF-C2.4.F1'] = {'credit': 1.0}                    # C2.4: one basic left, double weight
        records.update({f'AIQIF-C4.{i}.{s}': {'credit': 1.0} for i in (1, 2, 3, 4)
                        for s in ('F1', 'F2', 'A1', 'A2', 'O1', 'O2')})  # C4 complete: no step
        areas = [{'code': f'AIQIF-C{a}', 'score': s, 'room': 0} for a, s in ((1, 40), (2, 3), (3, 20), (4, 100))]
        actions = p.choose_actions(result, records, areas)
        self.assertEqual([a['area_code'] for a in actions], ['AIQIF-C2', 'AIQIF-C3', 'AIQIF-C1'])   # weakest first
        self.assertEqual([a['start_here'] for a in actions], [True, True, True])
        by = {a['area_code']: a for a in actions}
        # C1: every basic is shown, so its step is the next stage.
        self.assertEqual(by['AIQIF-C1']['step'], 'Put in use')
        self.assertTrue(all(c['id'].rsplit('.', 1)[-1].startswith('A') for c in by['AIQIF-C1']['conditions']))
        # C2: the basics first, then the most points: C2.4's one basic at double weight ties the others' two; on a tie
        # rubric order decides.
        self.assertEqual((by['AIQIF-C2']['code'], by['AIQIF-C2']['step']), ('AIQIF-C2.1', 'Set up'))
        # C3: at the same stage, the most points (C3.4 has double weight).
        self.assertEqual(by['AIQIF-C3']['code'], 'AIQIF-C3.4')
        self.assertTrue(all(1 <= len(a['conditions']) <= 2 for a in actions))
        self.assertEqual([a['start_here'] for a in p.choose_actions(result, records, areas, start_here=1)],
                         [True, False, False])
        # A tie on points and stage goes to the key indicator with more already in place.
        result['indicators'] = [i for i in result['indicators'] if i['code'] != 'AIQIF-C3.4']
        self.assertEqual({a['area_code']: a['code'] for a in p.choose_actions(result, records, areas)}['AIQIF-C3'],
                         'AIQIF-C3.2')


class ReadingFixesTests(SimpleTestCase):
    """26 Nov, from test 13's rendered reports: one rounding for the reports and the screens, and text that reads."""

    def test_scores_round_half_up_like_the_screens(self):
        from .capability.presentation import whole
        self.assertEqual([whole(62.5), whole(12.5), whole(26.14), whole(None)], [63, 13, 26, 0])

    def test_a_document_named_by_its_criterion_code_reads_as_words(self):
        from .capability.presentation import clean_text
        self.assertEqual(clean_text('Document criteria 1 - 1.4.2 notes action-taken reports.', []),
                         'A NAAC criterion file notes action-taken reports.')

    def test_older_fallback_text_is_not_printed_as_a_finding(self):
        from .capability.presentation import _no_prefix, _plain
        self.assertTrue(_plain({'found': 'Your Student Report, page 125 records: "Sl. No.: 5".'}))
        self.assertFalse(_plain({'found': 'The Student Report records placements.'}))
        self.assertEqual(_no_prefix('Next step: show an AI-relevant opportunity is identified.'),
                         'Show an AI-relevant opportunity is identified.')

    def test_a_quotation_too_short_to_read_is_replaced_or_left_out(self):
        from .capability.presentation import _readable_cite
        short = {'quote': 'The firewall is upgraded to', 'source_id': 'p1'}
        longer = {'quote': 'The institution upgraded its firewall after the audit of its network security.', 'source_id': 'p2'}
        self.assertEqual(_readable_cite(short, [short, longer]), longer)
        self.assertEqual(_readable_cite(short, [short]), {'quote': '', 'source_id': 'p1'})

    def test_a_number_and_its_level_never_disagree(self):
        from .capability.presentation import level
        self.assertEqual((level(39.6)['name'], level(39.4)['name']), ('Prepared', 'Getting there'))
        self.assertEqual((level(26.14)['points_to_next'], level(39.4)['points_to_next']), (14, 1))

    def test_a_done_when_line_stands_alone_and_keeps_rubric_order(self):
        from .capability.next_steps import done_when
        from .capability.engine import release
        from .capability.presentation import step_view
        by = {c['id']: c for i in release()['indicators'] for c in i['conditions']}
        # The line itself names its object (done-when-3): printed alone it is the register's line, not another sentence.
        alone = step_view({'generated': True,
                           'requirements': [{'id': 'AIQIF-C1.2.F2', 'done_when': done_when(by['AIQIF-C1.2.F2'])}]})
        # Since 3 Dec 2026 the line is the practice's standard sentence (one wording per practice).
        self.assertEqual(alone['done_when_text'], 'there is a set route for referring digital or AI decisions upwards: '
                                                  'who refers them to whom, and which body decides.')
        step = step_view({'generated': True, 'requirements': [{'id': i, 'done_when': done_when(by[i])}
                                                              for i in ('AIQIF-C4.2.F2', 'AIQIF-C4.2.F1')]})
        self.assertLess(step['done_when_text'].index('aimed at a named academic role'),
                        step['done_when_text'].index('a practice task builds'))
        # A plain step's title is already its standard: the screens get no "Done when" rows to repeat it.
        plain = step_view({'requirements': [{'id': 'AIQIF-C1.2.F2', 'done_when': done_when(by['AIQIF-C1.2.F2'])}]})
        self.assertEqual(plain['done_when'], [])
        self.assertTrue(plain['title'].startswith('Make sure'))


class StepFieldTests(SimpleTestCase):
    """A step's parts as the screens (labelled rows) and the reports (whole sentences) take them (3 Dec 2026)."""

    def test_what_a_step_builds_on_reads_mid_sentence(self):
        self.assertEqual(p.follows("The IQAC's online faculty appraisal system"), "the IQAC's online faculty appraisal system")
        self.assertEqual(p.follows('An ERP complaints route.'), 'an ERP complaints route')
        self.assertEqual(p.follows('Learning Management System (LMS) and Moodle'), 'Learning Management System (LMS) and Moodle')
        self.assertEqual(p.follows('Theory of Change workshops'), 'Theory of Change workshops')
        self.assertEqual(p.follows(''), '')

    def test_a_lead_takes_the_as_a_sentence_subject(self):
        self.assertEqual(p.with_the('IT Manager'), 'the IT Manager')
        self.assertEqual(p.with_the('Internal Quality Assurance Cell (IQAC)'), 'the Internal Quality Assurance Cell (IQAC)')
        self.assertEqual(p.with_the('the office responsible for academic policy'), 'the office responsible for academic policy')
        self.assertEqual(p.with_the('The Board of Management'), 'the Board of Management')
        self.assertEqual(p.with_the(''), '')

    def test_a_suggested_lead_is_a_flag_never_a_bracket_on_the_name(self):
        step = p.step_view({'generated': True, 'action': 'Extend the policy.', 'builds_on': 'The Plagiarism Policy',
                            'owner': {'name': 'the office responsible for academic policy', 'suggested': True},
                            'requirements': [{'id': 'AIQIF-C2.1.F2', 'done_when': 'b holds.'},
                                             {'id': 'AIQIF-C2.1.F1', 'done_when': 'a holds.'}]})
        self.assertEqual(step['lead'], 'the office responsible for academic policy')
        self.assertTrue(step['lead_suggested'])
        self.assertEqual(step['builds_on'], 'the Plagiarism Policy')
        self.assertEqual(step['done_when'], ['a holds.', 'b holds.'])   # one line per practice, rubric order
        named = p.step_view({'generated': True, 'action': 'x', 'owner': {'name': 'IT Manager', 'suggested': False},
                             'requirements': []})
        self.assertFalse(named['lead_suggested'])
        self.assertEqual(named['lead_the'], 'the IT Manager')


class UnreadableQuotationTests(SimpleTestCase):
    """The kinds of shard extraction leaves in a record's quotations (test 13, 26 Nov), and rows that read fine."""

    def test_shards_are_caught_and_real_rows_and_sentences_kept(self):
        from .capability.presentation import unreadable
        shards = {
            'The firewall is upgraded to': 'too short',
            'LIST OF DOCUMENTS UPLOADED': 'too short',
            '[Table 1 on page 37 -- columns: Number of students | Number of Computers available to students]': 'extraction note',
            'Cycle Info: B | Accreditation: 2.58 | | Grade: | CGPA: | | Upload Peer Team Report:': 'table row with empty or shifted cells',
            '2021-22: 2021-22 | Dr.P.Brindha Devi: Dr.P.Prabakaran | One Day Workshop on Machine Learning | -: - | 3500: 5000':
                'table row with empty or shifted cells',
            '24DBBA28 | | ADVANCED DATA ANALYSIS TOOLS | L T P O C 4 0 0 2 4 |': 'mostly codes and numbers',
            'VISTAS ERP portal accessed through the cloud server enables staff and students to access their': 'cut off mid-sentence',
            'Calculation of OBE, FPI, and CAS: Shifted from manual to automated in ERP, improving': 'cut off mid-sentence',
            'A comprehensive Academic Audit questionnaire containing 52 indicators (covering various areas': 'cut off mid-sentence',
            'which is employed to track staff attendance and student mentor-mentee system periodically.': 'starts mid-sentence',
            'Institution for teaching and non-teaching staff year-wise during the last five years': 'heading',
            'Percentage of Programmes where syllabus revision was carried out during the last five years': 'heading',
        }
        for text, reason in shards.items():
            self.assertEqual(unreadable(text), reason, text)
        for text in (
                'S.No: 5. | Name of the Collaborative Skill Partners: ImaginXP, Maharastra | Courses Offered: 1. BBA Fintech',
                'Cycle: Cycle 1 | Grade: A | CGPA: 3.01 | Year of Accreditation: 2019 | Validity from: 29/03/2019',
                'Dr.M.Ramprabha: | Two Days Workshop on Artificial Intelligence and Image Processing using MATLAB organized '
                'by the Internal Quality Assurance Cell on 3rd and 4th October 2019.',
                'An AI-Powered Auto-Grading System to minimize Teacher workload and enhance Acade - Dr. Banushri.A',
                'During the last two years, more than 500 computers have been added to the stock.',
                'Currently, VISTAS Incubation Cell has incubated 18 companies and created 40 jobs.'):
            self.assertEqual(unreadable(text), '', text)

    def test_a_shard_gives_way_to_a_readable_quotation_or_the_source_alone(self):
        from .capability.presentation import _readable_cite
        shard = {'source_id': 'a', 'quote': 'The firewall is upgraded to'}
        good = {'source_id': 'b', 'quote': 'The firewall was upgraded to a SonicWall NSA 4700 in 2023 for the campus.'}
        self.assertEqual(_readable_cite(shard, [shard, good]), good)
        self.assertEqual(_readable_cite(shard, [shard]), {**shard, 'quote': ''})   # the page reference stays


class DetailedReportTextTests(SimpleTestCase):
    """The detailed report cites documents instead of quoting them, says why a practice is partly in place, names the
    records that would show a practice not found, and has a line under each topic (Harsha, 26 Nov)."""

    def test_evidence_is_cited_by_document_and_page(self):
        from .capability.presentation import evidence_in
        pages = {'1': 'Self-Study Report, page 114', '2': 'Self-Study Report, page 113', '3': 'AQAR, page 36',
                 '4': 'Minutes, page 2', '5': 'Syllabi, page 9'}
        cites = [{'source_id': x} for x in ('1', '3', '2', '1', '9', '4', '5')]
        self.assertEqual(evidence_in(cites, pages),
                         ['Self-Study Report, pages 113 and 114', 'AQAR, page 36', 'Minutes, page 2'])

    def test_why_drops_the_result_words(self):
        from .capability.presentation import _why
        self.assertEqual(_why('Partly shown, as annual assessments exist, but a logged failure is not yet shown.'),
                         'Annual assessments exist, but a logged failure is not yet shown.')
        self.assertEqual(_why('This requirement is partly shown because the plan names no owner.'),
                         'The plan names no owner.')
        self.assertEqual(_why('Partly shown.'), '')

    def test_records_that_would_show_a_practice(self):
        from .capability.presentation import _records_that_show
        self.assertEqual(_records_that_show('AIQIF-C6.1.O2'), 'Continuity or recovery exercise record')
        self.assertEqual(_records_that_show('AIQIF-C6.1.A2'),
                         'Support ticket and resolution or upgrade after a reported shortfall')

    def test_a_topic_without_its_verdict_gets_a_plain_line(self):
        from .capability.presentation import topic_line
        rows = [{'label_short': 'Computing access', 'status': 'shown'},
                {'label_short': 'Usage records', 'status': 'partly'},
                {'label_short': 'Fixing access problems', 'status': 'partly'},
                {'label_short': 'Recovery test', 'status': 'missing'}]
        self.assertEqual(topic_line(rows), 'Computing access is in place; usage records and fixing access problems '
                                           'are partly in place; recovery test is not found.')
        self.assertEqual(topic_line([{'label_short': 'A', 'status': 'missing'}]),
                         'None of these requirements is found in the documents reviewed.')


class TopicDefinitionTests(SimpleTestCase):
    def test_records_are_spelled_out_and_never_say_owner(self):
        """Run 4 (1 Dec 2026) printed "AQAR" in a records cell: every record phrase reads in full."""
        import re
        from .capability.depth import spec
        from .capability.presentation import _records_that_show
        ids = [cid for i in spec()['indicators'].values() for cid in i['conditions']]
        for cid in ids:
            text = _records_that_show(cid)
            self.assertNotRegex(text, r'\bowners?\b', cid)
            for short in re.findall(r'\b[A-Z]{2,}s?\b', text):
                self.assertTrue(short in ('AI', 'IT') or f'({short})' in text or short in ('NPTEL', 'ATAL'),
                                (cid, short, text))

    def test_every_topic_has_a_one_line_definition(self):
        from .capability.engine import release
        from .capability.report_projection import TOPIC_DEFINITIONS
        codes = {i['code'] for i in release()['indicators']}
        self.assertEqual(set(TOPIC_DEFINITIONS), codes)
        for code, text in TOPIC_DEFINITIONS.items():
            self.assertLessEqual(len(text.split()), 11, code)
