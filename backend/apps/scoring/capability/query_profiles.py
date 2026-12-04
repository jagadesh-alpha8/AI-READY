"""Versioned retrieval descriptions; never scoring criteria or institutional facts."""
import hashlib
import json
from functools import lru_cache
from pathlib import Path

VERSION = 'evidence-record-profiles-1'


def validate_profiles(pack, rubric):
    expected = {c['id']: c['text'] for i in rubric['indicators'] for c in i['conditions']}
    profiles = pack.get('profiles')
    if pack.get('version') != VERSION or not isinstance(profiles, dict) or set(profiles) != set(expected):
        raise ValueError('Retrieval profiles must cover the current rubric exactly.')
    queries = set()
    from .alternatives import choose
    for cid, assertion in expected.items():
        # A requirement whose sentence changed in a later standard takes the entry for its text (alternatives.py).
        profile = choose(pack, 'profiles', cid, assertion) or profiles[cid]
        if (not isinstance(profile, dict) or profile.get('assertion') != assertion
                or not isinstance(profile.get('query'), str) or not 30 <= len(profile['query']) <= 700
                or profile['query'].strip() != profile['query'] or '\n' in profile['query']):
            raise ValueError('Retrieval profile assertion or query is invalid: ' + cid)
        if profile['query'] in queries:
            raise ValueError('Each retrieval profile needs its own evidence description.')
        queries.add(profile['query'])
    return profiles


@lru_cache(maxsize=1)
def _load():
    from .engine import release
    from .part_judgment import file_hashes
    raw = Path(__file__).with_name('retrieval_profiles_v1.json').read_bytes()
    pack = json.loads(raw)
    profiles = validate_profiles(pack, release())
    return profiles, file_hashes(raw)   # independent of the checkout's line endings (part_judgment.file_hashes)


def profile_metadata():
    return {'query_profiles_version': VERSION, 'query_profiles_hash': _load()[1][0]}


#: The profiles file before the 0.4 alternatives were added (4 Dec 2026): its 0.3 entries are unchanged.
PROFILES_HASHES_BEFORE_0_4 = frozenset({'268385a622adf41ba29447116bcf26fac1ce5fb467b0fc68209e47d4a7b8bde5',
                                        '8e0e0690f5c8cafc17dfa950c91eba6135dcf2d330eb0e7701466311bcb8b607'})


def profiles_hash_matches(recorded):
    """True when a run's recorded query_profiles_hash is this worker's profiles, in either line-ending form, or the
    file as it was before the 0.4 alternatives were added."""
    return recorded in _load()[1][1] or recorded in PROFILES_HASHES_BEFORE_0_4


@lru_cache(maxsize=1)
def _pack():
    return json.loads(Path(__file__).with_name('retrieval_profiles_v1.json').read_bytes())


def evidence_query(condition):
    cid = condition.get('id', '')
    # Synthetic/custom indicators retain the generic assertion path. Canonical IDs
    # must match the versioned profile; no stale or unprofiled requirement is guessed.
    if not cid.startswith('AIQIF-'):
        return ''
    from .alternatives import choose
    profile = choose(_pack(), 'profiles', cid, condition['text'])
    if profile is None or profile['assertion'] != condition['text']:
        raise ValueError('Requirement differs from its retrieval profile: ' + cid)
    return profile['query']
