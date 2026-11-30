#!/usr/bin/env python3
"""Copy the glossary (backend/apps/scoring/capability/glossary_v1.json) to the front end
(frontend-new/src/generated/glossary.json), so both ends name pillars, dimensions, rating tiers and statuses the same
way. Run it after every change to the glossary; apps/scoring/test_glossary.py fails while the two differ.

    python scripts/sync_glossary.py
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'backend/apps/scoring/capability/glossary_v1.json'
TARGET = ROOT / 'frontend-new/src/generated/glossary.json'

if __name__ == '__main__':
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(SOURCE.read_text(encoding='utf-8'), encoding='utf-8')
    print(f'{SOURCE.relative_to(ROOT)} -> {TARGET.relative_to(ROOT)}')
