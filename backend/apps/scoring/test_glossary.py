"""The glossary (capability/glossary_v1.json): one set of reader-facing names for the reports, the screens and the
writers, and its front-end copy kept equal (scripts/sync_glossary.py)."""
import json
import re
from pathlib import Path

from django.test import SimpleTestCase

from .capability import glossary

FRONT_END_COPY = Path(__file__).resolve().parents[3] / 'frontend-new/src/generated/glossary.json'


class GlossaryTests(SimpleTestCase):
    def test_front_end_copy_is_the_same_file(self):
        if not FRONT_END_COPY.exists():   # the back-end container has no front end
            self.skipTest('front end not checked out here')
        self.assertEqual(json.loads(FRONT_END_COPY.read_text(encoding='utf-8')), glossary.data(),
                         'Run python scripts/sync_glossary.py after changing glossary_v1.json.')

    def test_pillars_and_dimensions_cover_the_rubric_in_its_order(self):
        rubric = json.loads((Path(__file__).parent / 'capability/rubric_v0_3.json').read_text(encoding='utf-8'))
        indicators = [i['code'] for i in rubric['indicators']]
        pillars = list(dict.fromkeys(i['pillar'] for i in rubric['indicators']))
        self.assertEqual(list(glossary.pillars()), pillars)
        self.assertEqual(sorted(glossary.dimensions()), sorted(indicators))
        self.assertEqual(set(glossary.dimension_definitions()), set(indicators))
        self.assertEqual(list(glossary.pillar_numbers().values()), list(range(1, len(pillars) + 1)))

    def test_tiers_start_at_zero_and_rise(self):
        froms = [f for _, f in glossary.tiers()]
        self.assertEqual(froms[0], 0)
        self.assertEqual(froms, sorted(froms))
        self.assertEqual(set(glossary.tier_meanings()), {n for n, _ in glossary.tiers()})

    def test_labels_fill_their_placeholders(self):
        for key, text in glossary.data()['labels'].items():
            names = re.findall(r'\{(\w+)\}', text)
            filled = glossary.label(key, **{n: 'X' for n in names})
            self.assertNotIn('{', filled, key)

    def test_the_tables_other_modules_import_are_the_glossary(self):
        from .capability import action_plan, plan_mapping, report_projection
        self.assertEqual(report_projection.PILLARS, glossary.pillars())
        self.assertEqual(report_projection.AREA_TITLES, glossary.dimensions())
        self.assertEqual(dict(plan_mapping.AREAS), glossary.pillars())
        self.assertEqual(tuple(action_plan.DEFAULT_TIERS), glossary.tiers())
