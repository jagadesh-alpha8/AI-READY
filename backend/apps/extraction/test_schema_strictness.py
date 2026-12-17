"""Every structured-output schema sent to the AI must pass Claude's strict schema checks (17 Dec 2026).

`{'type': ['string', 'null'], 'enum': [..., None]}` was rejected with HTTP 400 ("Enum value ... does not match
declared type"), failing every fact extraction. "One of these, or null" must be written as anyOf.
"""
import importlib

from django.test import SimpleTestCase

MODULES = [
    'apps.extraction.services.conflict_checker',
    'apps.extraction.services.document_analysis',
    'apps.extraction.services.openai_classifier',
    'apps.extraction.services.openai_fact_extractor',
    'apps.extraction.services.vision_fallback',
    'apps.facts.aiqif_tagging',
    'apps.facts.evidence_analysis',
    'apps.scoring.capability.evaluation',
    'apps.scoring.capability.transformation_plan',
]
JSON_TYPES = {'string': str, 'integer': int, 'number': (int, float), 'boolean': bool, 'null': type(None)}


def _problems(node, path):
    if isinstance(node, list):
        for i, item in enumerate(node):
            yield from _problems(item, f'{path}[{i}]')
        return
    if not isinstance(node, dict):
        return
    if 'enum' in node:
        declared = node.get('type')
        if isinstance(declared, list):
            yield f'{path}: enum with a list of types; use anyOf'
        elif declared in JSON_TYPES:
            for value in node['enum']:
                if not isinstance(value, JSON_TYPES[declared]) or (declared != 'boolean' and isinstance(value, bool)):
                    yield f'{path}: enum value {value!r} is not a {declared}'
    for key, value in node.items():
        if key != 'enum':
            yield from _problems(value, f'{path}.{key}')


class StrictSchemaTests(SimpleTestCase):
    def test_enums_match_their_declared_type(self):
        checked = 0
        for module_name in MODULES:
            module = importlib.import_module(module_name)
            for name, value in vars(module).items():
                if name.endswith('_SCHEMA') and isinstance(value, dict):
                    checked += 1
                    with self.subTest(schema=f'{module_name}.{name}'):
                        self.assertEqual(list(_problems(value, name)), [])
        self.assertGreater(checked, 5)

    def test_profile_field_still_allows_null_and_the_five_values(self):
        from apps.extraction.services.openai_fact_extractor import FACT_ITEM_SCHEMA
        options = FACT_ITEM_SCHEMA['properties']['profile_field']['anyOf']
        self.assertIn({'type': 'null'}, options)
        self.assertEqual(sorted(options[0]['enum']),
                         ['approval_body', 'autonomous_status', 'institution_type', 'other', 'programme'])
