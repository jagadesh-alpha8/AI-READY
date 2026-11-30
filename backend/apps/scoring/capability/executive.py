"""The executive summary: page 1's argument, written once per run from the nine finished pillar cards.

Audit of 30 Nov 2026 (finding A2): page 1 was assembled by code (three pillar headlines picked by score, a template
sentence about "the basics", the steps of the three weakest pillars), and no part of the product saw all nine pillars
at once, so nothing could say what the results amount to together. Siddharth (30 Nov) also decided that page 1 argues
one thing: what stands between the institution and the next rating tier, as three priorities, and the first step on
each.

One model call, after the pillar cards (explanations.explain). It writes:
- governing_sentence: the verdict in one sentence: the rating tier, the score and the shape of the result;
- key_findings: three findings, each listing the pillars it rests on (a finding may span pillars, where the same gap
  recurs);
- priorities: up to three priorities for reaching the next rating tier, each listing the foundational practices not
  yet evidenced that it is about, and the written step that starts it.

Everything is checked against the input (check): pillars and practices must exist and fit, each finding must name
what its pillars' cards say, each priority what its practices are, numbers only the score, the house style's
vocabulary, and no priority may promise a tier (a step is worth about a point). Asked once more with its problems;
a summary that still fails is left out and page 1 falls back to the code-built lines (a warning, never a block).
"""
import json
import re

from . import glossary
from .house_style import REPORT, prompt as build_prompt, vocabulary_problems

VERSION = 'executive-1'
MAX_GOVERNING_WORDS = 40
MAX_ITEM_WORDS = 30   # page 1 must fit on one page until mock v6 sets the layout
FINDINGS = 3
PRIORITIES = 3
NUMBER = re.compile(r'\d+(?:[.,]\d+)*')
NUMBER_WORDS = ('one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine')

TASK = """Your task: the executive summary on page 1 of the report: the conclusion of the whole assessment.

You receive the overall result (the score out of 100, the rating tier and what it means, and the next rating tier), \
each pillar's finished card (its score and tier, its headline, verdict, strengths and gaps), the foundational \
practices not yet evidenced in each pillar (with how much of the overall score they account for), and the \
recommended next steps already written for this institution.

Write:
- governing_sentence: the verdict, in one sentence of at most 40 words, beginning "The {word}": its rating tier and \
score written as "{score} out of 100", and the shape of the result: where it is strongest and what most holds it \
back. (Sample College: "The College is rated Getting there, at 31 out of 100: its teaching of AI is ahead of the \
governance that should direct it.")
- key_findings: three findings, most important first, each one sentence of at most 30 words, conclusion first. Look \
across the pillars: where the same condition recurs in several pillars (for example an activity in place whose \
responsible office is not documented), say so as one finding, and list every pillar it rests on. Name the pillars \
by name. List the pillars each finding rests on in pillar_codes.
- priorities: what stands between the {word} and the next rating tier: up to three priorities, most important first, \
each one sentence of at most 30 words naming the specific foundational practices not yet evidenced, as their labels \
name them, in the pillars where most of the distance sits. List the practices in condition_ids and their pillars in \
pillar_codes. Choose for each priority the step_id of the written step that starts it (one of its pillars' steps), \
or leave step_id empty when none fits. Never say or imply that the priorities alone reach the next tier, and do not \
name a rating tier in a priority. Leave priorities empty when there is no next tier.

Use no numbers except the score in the governing sentence; you may say how many pillars a finding spans in words."""


def prompt(word='institution', score=0):
    return build_prompt(REPORT, TASK.replace('{word}', word).replace('{score}', str(score)), word)


def schema(pillar_codes, condition_ids, step_ids):
    codes = {'type': 'array', 'items': {'type': 'string', 'enum': list(pillar_codes) or ['-']}}
    return {'type': 'object', 'additionalProperties': False,
            'required': ['governing_sentence', 'key_findings', 'priorities'],
            'properties': {
                'governing_sentence': {'type': 'string'},
                'key_findings': {'type': 'array', 'items': {
                    'type': 'object', 'additionalProperties': False, 'required': ['text', 'pillar_codes'],
                    'properties': {'text': {'type': 'string'}, 'pillar_codes': codes}}},
                'priorities': {'type': 'array', 'items': {
                    'type': 'object', 'additionalProperties': False,
                    'required': ['text', 'pillar_codes', 'condition_ids', 'step_id'],
                    'properties': {'text': {'type': 'string'}, 'pillar_codes': codes,
                                   'condition_ids': {'type': 'array', 'items': {
                                       'type': 'string', 'enum': list(condition_ids) or ['-']}},
                                   'step_id': {'type': 'string', 'enum': [''] + list(step_ids)}}}}}}


# ------------------------------------------------------------------ input


def _credit(record):
    from .action_plan import credit_of
    return float(credit_of(record or {}))


def summary_input(target, written):
    """What the summary writer reads, from the run's own record and the text already written for it."""
    from .presentation import level, practice_label, whole
    word = target.get('institution_word') or 'institution'
    score = float(target.get('overall_score') or 0)
    tier = level(score)
    names = glossary.pillars()
    records = {r['condition_id']: r for r in target['records']}
    total = sum(float(i.get('weight_units') or 0) for i in target['rubric']['indicators']) or 1.0
    foundations = {}
    for indicator in target['rubric']['indicators']:
        conditions = indicator['conditions']
        per = float(indicator.get('weight_units') or 0) / total * 100 / max(1, len(conditions))
        for condition in conditions:
            if condition['id'].rsplit('.', 1)[-1][:1] != 'F':
                continue
            short = 1.0 - _credit(records.get(condition['id']))
            if short <= 0:
                continue
            label, standard = practice_label(condition['id'], condition['text'])
            row = foundations.setdefault(indicator['pillar'], {'pillar': indicator['pillar'],
                                                               'pillar_name': names.get(indicator['pillar'], ''),
                                                               'points': 0.0, 'practices': []})
            row['points'] += per * short
            row['practices'].append({'condition_id': condition['id'], 'label': label, 'standard': standard,
                                     'result': 'partly evidenced' if short < 1 else 'not evidenced'})
    for row in foundations.values():
        row['points'] = round(row['points'], 1)
    pillars = []
    for code, name in names.items():
        card = (written.get('areas') or {}).get(code) or {}
        pillar_score = (target.get('area_scores') or {}).get(code, 0.0)
        pillars.append({'code': code, 'name': name, 'score': whole(pillar_score), 'tier': level(pillar_score)['name'],
                        'headline': card.get('headline', ''), 'verdict': card.get('verdict', ''),
                        'strengths': [s['text'] for s in card.get('strengths') or []],
                        'gaps': [{'text': g['text'], 'condition_ids': g.get('condition_ids') or []}
                                 for g in card.get('gaps') or []]})
    steps = []
    for key, step in ((target.get('next_steps') or {}).get('actions') or {}).items():
        if step.get('action'):
            steps.append({'step_id': key, 'pillar': key.split(':', 1)[0].rsplit('.', 1)[0], 'action': step['action']})
    return {'institution_word': word,
            'overall': {'score': whole(score), 'tier': tier['name'],
                        'tier_meaning': glossary.tier_meanings().get(tier['name'], ''),
                        'next_tier': tier.get('next') or None},
            'pillars': pillars,
            'foundations_not_evidenced': sorted(foundations.values(), key=lambda r: -r['points']),
            'steps': steps}


# ------------------------------------------------------------------ checks


def _norm(text):
    return re.sub(r'\s+', ' ', (text or '').replace('’', "'")).strip().lower()


def _words(text):
    return len((text or '').split())


def _grounded(text, source):
    from .explanations import _names_its_quotation
    return _names_its_quotation(text, source)


def check(given, output):
    """(summary, problems): the summary as the report uses it when every check passes, else None."""
    out = output or {}
    problems = []
    word = given['institution_word']
    overall = given['overall']
    pillars = {p['code']: p for p in given['pillars']}
    tiers = [t for t, _ in glossary.tiers()]
    clean = lambda v: re.sub(r'\s+', ' ', str(v or '')).strip()

    governing = clean(out.get('governing_sentence'))
    if not _norm(governing).startswith(f'the {word}'):
        problems.append(f'governing_sentence must begin "The {word}".')
    if overall['tier'].lower() not in _norm(governing):
        problems.append(f'governing_sentence must name the rating tier, {overall["tier"]}.')
    if f"{overall['score']} out of 100" not in governing:
        problems.append(f'governing_sentence must give the score as "{overall["score"]} out of 100".')
    if _words(governing) > MAX_GOVERNING_WORDS:
        problems.append(f'governing_sentence: at most {MAX_GOVERNING_WORDS} words.')
    if [n for n in NUMBER.findall(governing) if n not in (str(overall['score']), '100')]:
        problems.append('governing_sentence: no numbers except the score.')
    problems += vocabulary_problems('governing_sentence', governing)

    findings = []
    raw = [f for f in out.get('key_findings') or [] if isinstance(f, dict)]
    if not 2 <= len(raw) <= FINDINGS:
        problems.append(f'key_findings: give {FINDINGS}.')
    for n, item in enumerate(raw[:FINDINGS], 1):
        text, codes = clean(item.get('text')), [c for c in item.get('pillar_codes') or [] if c in pillars]
        where = f'key finding {n}'
        if not codes:
            problems.append(f'{where}: list the pillars it rests on in pillar_codes.')
            continue
        if not any(pillars[c]['name'].lower() in _norm(text) for c in codes) and not re.search(
                rf'\b(?:{"|".join(NUMBER_WORDS)}|several|all nine|every) pillars\b', _norm(text)):
            problems.append(f'{where}: name the pillars it is about.')
        source = ' '.join(' '.join([pillars[c]['headline'], pillars[c]['verdict'], *pillars[c]['strengths'],
                                    *[g['text'] for g in pillars[c]['gaps']]]) for c in codes)
        if not _grounded(text, source):
            problems.append(f'{where}: must say what its pillars\' cards say, in their words.')
        if _words(text) > MAX_ITEM_WORDS:
            problems.append(f'{where}: at most {MAX_ITEM_WORDS} words.')
        if NUMBER.search(text):
            problems.append(f'{where}: no numbers.')
        for spelled in re.findall(rf'\b({"|".join(NUMBER_WORDS)})\b', _norm(text)):
            if NUMBER_WORDS.index(spelled) + 1 != len(codes):
                problems.append(f'{where}: says "{spelled}", but lists {len(codes)} pillars.')
        problems += vocabulary_problems(where, text)
        findings.append({'text': text, 'pillar_codes': codes})

    priorities = []
    foundations = {p['condition_id']: (row['pillar'], p) for row in given['foundations_not_evidenced']
                   for p in row['practices']}
    steps = {s['step_id']: s for s in given['steps']}
    raw = [p for p in out.get('priorities') or [] if isinstance(p, dict)]
    if overall['next_tier'] and not raw and foundations:
        problems.append('priorities: give up to three; there is a next tier.')
    if not overall['next_tier'] and raw:
        problems.append('priorities: leave them empty; there is no next tier.')
    for n, item in enumerate(raw[:PRIORITIES], 1):
        where = f'priority {n}'
        text = clean(item.get('text'))
        codes = [c for c in item.get('pillar_codes') or [] if c in pillars]
        ids = [c for c in item.get('condition_ids') or [] if c in foundations]
        if not codes or not ids:
            problems.append(f'{where}: list its pillars and the foundational practices it is about.')
            continue
        if any(foundations[c][0] not in codes for c in ids):
            problems.append(f'{where}: a practice it lists is not in one of its pillars.')
        source = ' '.join(f"{foundations[c][1]['label']} {foundations[c][1]['standard']}" for c in ids)
        if not _grounded(text, source):
            problems.append(f'{where}: name the practices it is about, as their labels name them.')
        if any(t.lower() in _norm(text) for t in tiers):
            problems.append(f'{where}: do not name a rating tier; the priorities alone do not reach one.')
        if _words(text) > MAX_ITEM_WORDS:
            problems.append(f'{where}: at most {MAX_ITEM_WORDS} words.')
        if NUMBER.search(text):
            problems.append(f'{where}: no numbers.')
        step_id = item.get('step_id') or ''
        if step_id and (step_id not in steps or steps[step_id]['pillar'] not in codes):
            problems.append(f'{where}: step_id must be a written step in one of its pillars, or empty.')
            step_id = ''
        problems += vocabulary_problems(where, text)
        priorities.append({'text': text, 'pillar_codes': codes, 'condition_ids': ids, 'step_id': step_id})
    if problems:
        return None, sorted(set(problems), key=problems.index)
    return {'version': VERSION, 'governing_sentence': governing, 'key_findings': findings,
            'priorities': priorities}, []


# ------------------------------------------------------------------ writing


def write(target, written, model, take_call, skip_error=None):
    """(summary or None, problems, calls): one call, asked once more with its problems listed."""
    given = summary_input(target, written)
    content = json.dumps(given, ensure_ascii=False)
    system = prompt(given['institution_word'], given['overall']['score'])
    shape = schema([p['code'] for p in given['pillars']],
                   [p['condition_id'] for row in given['foundations_not_evidenced'] for p in row['practices']],
                   [s['step_id'] for s in given['steps']])
    problems, calls = [], 0
    for attempt in range(2):
        if not take_call():
            break
        message = content if not (attempt and problems) else json.dumps(
            {**given, 'your_previous_answer_had_these_problems': problems[:30],
             'instruction': 'Write the whole answer again, fixing every problem.'}, ensure_ascii=False)
        calls += 1
        try:
            response = model(system, message, shape, 'executive_summary')
        except Exception as exc:
            if skip_error is None or not skip_error(exc):
                raise
            problems = [f'request failed: {type(exc).__name__}']
            break
        summary, problems = check(given, response)
        if summary is not None:
            return summary, [], calls
    return None, problems, calls
