"""The reports' scoring wording (walkthrough audit, 4 Dec 2026; claude/ai-ready-how-the-score-works-4-dec.md): the score
box word for word, each pillar's share of the overall score, "counts half" on the eight half-weight indicators, the one
follow-up sentence, the boundary sentence, and the "provisional" line at Stage 1 only."""
import datetime
import json
import re

from django.template.loader import render_to_string
from django.test import override_settings
from rest_framework.test import APITestCase

from . import test_capability_reports as base
from .capability.presentation import NOTHING_YET, SCORE_BOX, follow_up_effect, near_boundary


def text(html):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html.split('</style>', 1)[-1])).replace('&#x27;', "'").replace('&quot;', '"')


@override_settings(SECURE_SSL_REDIRECT=False, CAPABILITY_RECOMMENDATIONS_ENABLED=True,
                  CAPABILITY_ASSESSMENT_ENABLED=True)
class ReportWordingTests(APITestCase):
    # The report tests' fixture, without inheriting (and so re-running) their tests.
    rows = base.CapabilityReportTests.rows
    response = base.CapabilityReportTests.response
    setUp = base.CapabilityReportTests.setUp
    prepare_run = base.CapabilityReportTests.prepare_run

    def view(self):
        self.prepare_run()
        url = f'/api/v1/sprints/{self.sprint.pk}/capability-runs/{self.run.pk}/report'
        return json.loads(self.client.get(url, {'audience': 'detailed', 'file': 'json'}).content)['presentation']

    def render(self, v):
        ctx = {'v': v, 'exported': datetime.datetime(2026, 12, 4), 'draft': False, 'nothing_yet': NOTHING_YET}
        return {name: text(render_to_string(f'scoring/report_{name}.html', ctx)) for name in ('leadership', 'detailed')}

    def stage1(self, v, score=19.65, held=4.78):
        v.update(score=score, held_points=held, held_whole=5, stage1=True, final=False,
                 follow_up_effect=follow_up_effect(5), follow_up_effect_report=follow_up_effect(5, 'the University'),
                 near_boundary=near_boundary(score, False))
        return v

    def test_score_box_weights_and_half_weight_indicators(self):
        v = self.stage1(self.view())
        self.assertEqual(v['pillar_shares'], [
            {'pillars': '1, 2, 4, 7, 9', 'share': '12.5%', 'each': True}, {'pillars': '8', 'share': '10.9%', 'each': False},
            {'pillars': '3, 6', 'share': '9.4%', 'each': True}, {'pillars': '5', 'share': '7.8%', 'each': False}])
        self.assertEqual(v['half_pairs'], '3.2 and 5.1 (AI learning provided to students); 3.4 and 5.3 (student AI '
                                          'projects); 6.1 and 6.4 (computing for learning); 5.4 and 8.3 (career pathways)')
        for name, page in self.render(v).items():
            for line in SCORE_BOX:
                self.assertIn(line.replace('’', '&#x27;') if False else line, page.replace('&#x27;', '’'), name)
            self.assertIn('1, 2, 4, 7, 9 12.5% each', page)
            self.assertIn('5 7.8%', page)
            self.assertNotIn('share of its requirements in place', page)
            self.assertNotIn('further point', page)
            self.assertNotIn('can add up to', page)
            self.assertNotIn('4.78', page)
            # The site's sentence in the reports' third person (4 Dec 2026): no "you", "your" or "we" anywhere.
            self.assertIn('About 5 points are held at Stage 1 for the University\u2019s follow-up answers to confirm. '
                          'Answers with a document can earn them back, and a document for something the assessment '
                          'did not find can add more. The score goes down only where a document the University sends '
                          'shows less than was credited. "Not yet in place" never lowers it.', page)
            self.assertIsNone(re.search(r'\b(you|your|we|our)\b', page, re.I), (name, re.search(r'.{40}\b(you|your|we|our)\b.{40}', page, re.I)))
            self.assertIn('On the line between Starting out and Getting there. The final result, after the follow-up '
                          'questions, settles it.', page)
            self.assertIn('The rating tiers are provisional', page)
        detailed = self.render(v)['detailed']
        # The eight indicators, twice in the note under Exhibit 1 and once in the box.
        self.assertEqual(detailed.count('counts half'), 8 + 2 + 1)

    def test_final_result_drops_provisional_boundary_and_held_points(self):
        v = self.view()
        v.update(stage1=False, final=True, follow_up_effect=None, follow_up_effect_report=None,
                 near_boundary=near_boundary(19.65, True),
                 score=19.65, held_points=4.78, held_whole=5)
        for name, page in self.render(v).items():
            self.assertNotIn('provisional', page.lower(), name)
            self.assertNotIn('On the line between', page)
            self.assertNotIn('About 5 points', page)
            self.assertIn('Final result, after the follow-up questions.', page)

    def test_boundary_sentence_only_near_a_boundary(self):
        v = self.stage1(self.view(), score=30.0)
        self.assertIsNone(v['near_boundary'])
        for page in self.render(v).values():
            self.assertNotIn('On the line between', page)


    def test_shared_names_sources_and_date(self):
        """One name for each thing on the site and in both reports (Global-4, -5, -10, Leadership-1, -4, -5, Detailed-1, -5)."""
        from .capability.presentation import short_source
        self.assertEqual(short_source('Self-Study Report, p. 141, Self-Study Report, p. 140'),
                         'Self-Study Report, pages 140 and 141')
        self.assertEqual(short_source('Self-Study Report, pp. 135 and 138'), 'Self-Study Report, pages 135 and 138')
        self.assertEqual(short_source('AQAR Annual Quality Assurance Report, p. 4'), 'Annual Quality Assurance Report, page 4')
        v = self.stage1(self.view())
        ctx = {'v': v, 'exported': datetime.datetime(2026, 12, 4), 'draft': False, 'nothing_yet': NOTHING_YET,
               'result_date': datetime.datetime(2026, 11, 27, 12, 11)}
        for name in ('leadership', 'detailed'):
            page = text(render_to_string(f'scoring/report_{name}.html', ctx))
            for gone in ('Stage 2', 'Immediate next step', 'Recommended next step', 'Complete when',
                         'Not found in the documents reviewed', 'December 2026', ' pp. ', 'document review'):
                self.assertNotIn(gone, page, (name, gone))
            self.assertIn('Stage 1 result · 27 Nov 2026', page)
            self.assertIn('Prepared for', page)          # both reports have the cover (Detailed-1)
            self.assertIn('First step', page)
            self.assertIn('Suggested lead', page)
        leadership = text(render_to_string('scoring/report_leadership.html', ctx))
        self.assertIn('The questions ask how far something the documents showed really goes', leadership)
        self.assertIn('Executive summary: the result', leadership)
        self.assertIn('Executive summary: priorities', leadership)

    def test_layout_headings_repeat_and_approach_on_its_own_page(self):
        """Detailed-3: table headings repeat on each page; Leadership-3: the pillars flow, the approach has its own
        page."""
        import pymupdf
        from django.template.loader import render_to_string as page
        from .capability.report_views import html_to_pdf
        v = self.stage1(self.view())
        ctx = {'v': v, 'exported': datetime.datetime(2026, 12, 4), 'draft': False, 'nothing_yet': NOTHING_YET}
        detailed = page('scoring/report_detailed.html', ctx)
        self.assertIn('<thead><tr><th></th><th>Pillar</th><th>First step</th>', detailed)
        self.assertNotIn('<section class="pb">{% for', page('scoring/report_leadership.html', ctx))
        pdf = html_to_pdf(page('scoring/report_leadership.html', ctx))
        if pdf is None:   # no WeasyPrint here
            return
        pages = [p.get_text() for p in pymupdf.open(stream=pdf, filetype='pdf')]
        approach = [t for t in pages if 'APPROACH AND LIMITATIONS' in t]   # the kicker, set in capitals
        self.assertEqual(len(approach), 1)
        self.assertNotIn('FIRST STEP', approach[0])                        # no pillar shares its page
