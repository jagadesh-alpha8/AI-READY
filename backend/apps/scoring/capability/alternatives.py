"""Entries for a requirement whose sentence changed in a later assessment standard (0.4, 4 Dec 2026: pillar 9 and
indicator 8.1's foundations ask for AI, walkthrough decision Q2).

The parts (rubric_parts_v1.json), retrieval profiles (retrieval_profiles_v1.json) and reader labels
(practice_labels_v1.json) are keyed by requirement ID, and the IDs did not change. Each file keeps its 0.3 entries as
they were and adds, under "alternatives" -> standard version -> ID, the entries for the new sentence. A requirement
takes the entry whose "assertion" is its own text, so a run frozen on 0.3 reads exactly what it read before and a run
on 0.4 reads the new entries. Going back to 0.3 is engine.DEFAULT_METHODOLOGY alone.
"""


def alternatives(pack, cid):
    """Every alternative entry for this requirement, across standard versions (keys starting "_" are notes)."""
    out = []
    for version, entries in (pack.get('alternatives') or {}).items():
        if not version.startswith('_') and isinstance(entries, dict):
            out.extend(entries.get(cid) or [])
    return out


def choose(pack, section, cid, text):
    """The entry of pack[section][cid] or of its alternatives whose assertion is `text`, or None."""
    main = (pack.get(section) or {}).get(cid)
    if main is not None and main.get('assertion') == text:
        return main
    return next((e for e in alternatives(pack, cid) if e.get('assertion') == text), None)


def choose_label(pack, cid, text):
    """A reader label: the alternative whose assertion is `text`, else the main row (labels carry no assertion)."""
    if text:
        found = next((e for e in alternatives(pack, cid) if e.get('assertion') == text), None)
        if found is not None:
            return found
    return (pack.get('conditions') or {}).get(cid)
