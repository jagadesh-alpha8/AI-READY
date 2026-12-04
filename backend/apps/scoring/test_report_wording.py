"""The reports' scoring wording (walkthrough audit, 4 Dec 2026; claude/ai-ready-how-the-score-works-4-dec.md): the score
box word for word, each pillar's share of the overall score, "counts half" on the eight half-weight indicators, the one
follow-up sentence, the boundary sentence, and the "provisional" line at Stage 1 only."""
import datetime
import json
import re

from django.template.loader import render_to_string

from . import test_capability_reports as base
from .capability.presentation import NOTHING_YET, SCORE_BOX, follow_up_effect, near_boundary


def text(html):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html.split('</style>', 1)[-1])).replace('&#x27;', "'").replace('&quot;', '"')


class ReportWordingTests(base.CapabilityReportTests):
    def view(self):
        self.prepare_run()
        url = f'/api/v1/sprints/{self.sprint.pk}/capability-runs/{self.run.pk}/report'
        return json.loads(self.client.get(url, {'audience': 'detailed', 'file': 'json'}).content)['presentation']

    def render(self, v):
        ctx = {'v': v, 'exported': datetime.datetime(2026, 12, 4), 'draft': False, 'nothing_yet': NOTHING_YET}
        return {name: text(render_to_string(f'scoring/report_{name}.html', ctx)) for name in ('leadership', 'detailed')}

    def stage1(self, v, score=19.65, held=4.78):
        v.update(score=score, held_points=held, held_whole=5, stage1=True, final=False,
                 follow_up_effect=follow_up_effect(5), near_boundary=near_boundary(score, False))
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
            self.assertIn(follow_up_effect(5), page)
            self.assertIn('On the line between Starting out and Getting there. The final result, after the follow-up '
                          'questions, settles it.', page)
            self.assertIn('The rating tiers are provisional', page)
        detailed = self.render(v)['detailed']
        # The eight indicators, twice in the note under Exhibit 1 and once in the box.
        self.assertEqual(detailed.count('counts half'), 8 + 2 + 1)

    def test_final_result_drops_provisional_boundary_and_held_points(self):
        v = self.view()
        v.update(stage1=False, final=True, follow_up_effect=None, near_boundary=near_boundary(19.65, True),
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
