"""The names and terms a reader sees, in one place (glossary_v1.json).

Pillars (the rubric's nine areas), dimensions (its 36 key indicators, called topics until 30 Nov 2026), rating tiers,
status words and the labels the reports and the website share. The back end reads them here; the front end reads a
copy (frontend-new/src/generated/glossary.json, written by scripts/sync_glossary.py; test_glossary checks the two
match). A rename is one edit to the JSON and one run of the script.

What is not here: the rubric itself and the judges' wording (assessor-facing; changing them changes scores), and
the model writers' prompts (built from this file in a later change).
"""
import json
from functools import lru_cache
from pathlib import Path

FILE = Path(__file__).with_name('glossary_v1.json')


@lru_cache(maxsize=1)
def data():
    return json.loads(FILE.read_text(encoding='utf-8'))


def version():
    return data()['version']


def pillars():
    """{code: name} in rubric order."""
    return {p['code']: p['name'] for p in data()['pillars']}


def pillar_definitions():
    return {p['code']: p['definition'] for p in data()['pillars']}


def pillar_numbers():
    return {p['code']: p['number'] for p in data()['pillars']}


def dimensions():
    """{key indicator code: name}."""
    return {d['code']: d['name'] for d in data()['dimensions']}


def dimension_definitions():
    return {d['code']: d['definition'] for d in data()['dimensions']}


def tiers():
    """[(name, from)] ascending: the default bands (CAPABILITY_PROVISIONAL_TIERS can still override the bands)."""
    return tuple((t['name'], t['from']) for t in data()['tiers'])


def tier_meanings():
    return {t['name']: t['meaning'] for t in data()['tiers']}


def medals():
    """{medal name: {plain, colour, face, mark, stars}}: the level's earlier name (shown in small text), the medal's
    rim colour and lighter face, its mark (a star, or a diamond for Diamond) and its stars (1 to 5). Medal names
    since 15 Dec 2026."""
    return {t['name']: {'plain': t.get('plain', ''), 'colour': t.get('colour', '#6E7882'), 'face': t.get('face', '#CBD2D9'),
                        'mark': t.get('mark', 'star'), 'stars': t.get('stars', 0)} for t in data()['tiers']}


def status(key):
    """A practice's status as a reader sees it: shown, partly, missing, missing_long, not_started."""
    return data()['status'][key]


def label(key, **values):
    """A shared label, with its {placeholders} filled: label('path_to_next', tier='Gold')."""
    text = data()['labels'][key]
    return text.format(**values) if values else text
