"""The transformation plan: every pillar's open practices as work, on three time scales (2 Dec 2026).

Replaces the six foundation-goal templates (foundation_plan.py) on the college's screens. Siddharth, 2 Dec: no
template text in front of a college (19 and 27 Nov, the 30 Nov writing standard), every pillar, every open practice,
not six goals over 25 practices; the three durations are buttons, each showing the detailed plan for its time scale;
the plan is written once, never again on a later click; no quotations.

What the code decides, never the model
- Which practices: every practice of every pillar not yet evidenced in full in the result (credit below 1).
- The three time scales, by stage ("horizon by stage", Siddharth, 2 Dec): short term (about 6 months), the foundations
  in every pillar; medium term (about 12), also putting them into practice; long term (about 18), also measuring
  results. A time scale's plan is the
  practices of its stages; its phases and month windows are PACES below.
- The projected score and rating tier if a time scale's practices were all shown in full, by the same arithmetic as
  the reports' "basics" figure (presentation.basics_score): a projection, never a promise.
- Each pillar's recommended next step (next_steps.py, the one the reports print) is its first task, word for word,
  when it has been written; the plan never words it a second time.
- The "Done when" line of every practice (its standard sentence, since 3 Dec 2026) and its status (Partly in place,
  Not found).

What the model writes (one request per pillar, at most two more only to fix the first, as the next steps)
- For each stage the pillar has open practices in: one aim, what the institution will have when it is done.
- The tasks: every open practice in exactly one task (one piece of work may complete up to three practices of one
  stage); each task's action, how to do it, what it builds on and who should own it (an office named in the
  college's own passages, else a role marked "suggested").
Then, in a second request per pillar, a suggested implementation for every task (Harsha, 2 Dec: the tasks alone
are too nebulous for a college administrator to know where to start): two to six steps an administrator could follow,
the only how-to the reader sees (a task's "how" is the brief they carry out; the screens show it only where a task has
no steps). A pinned recommended step's own first step is its step 1, word for word as the reports print it, and the
writer continues from it (2 Dec, run 4: the first step and then four steps saying it again). The steps are
how many and how detailed at the model's discretion, inside guardrails the code checks: names, offices and documents
only from the passages, numbers only from the passages, no person, no quotations,
at most STEP_WORDS words a step, and no step repeated across tasks. A task whose steps still fail after the retries
shows none, never generic ones. The screens mark them as a suggestion. Spending, hiring or a purchase is allowed where
a practice genuinely needs it, recommended as a finance office would expect (existing means checked first, the
smallest version, its purpose, a short proposal to the approving body, the decision kept on record) and with no
amount the passages do not give; such a task is marked (SPENDING) so the screens can say it needs approval; where the passages
name no office or service, a generic description stands in (Siddharth, 2 Dec). A step may build on what an earlier task
of the same pillar produces, named by what it is, never by number (tasks are hidden beyond the chosen time scale and
reordered in Goals and tasks).
The passages come from the run's saved record only, as the next steps' (next_steps.packet): never a fresh search.
Every field passes the next steps' checks (next_steps.field_problems: names and numbers only from the passages, the
house style, no person, no internal words), and no quotation marks. A task that still fails after the third attempt
is left out and its practices get a plain task built from the practice's own standard ("Make sure ...") and its
"Complete when" line (fail small, 1 Dec 2026): specific to that practice, never generic advice.
Every field also passes house_style.abstraction_problems: none of the framework's placeholders ("the higher body",
"the relevant authority", "a named function") unless the college's own documents use them (2 Dec, run 4).

Written once per completed result by the 'plan' second-layer job (second_layer_jobs.run_plan), the first time
anyone opens a duration; every duration is a view of that one written plan (view()). Stored beside the run
(CapabilityTransformationPlan), so it cannot change a score.
"""
import json
import logging
import re

from . import glossary

logger = logging.getLogger(__name__)

VERSION = 'transformation-plan-5'   # 5 (4 Dec 2026, walkthrough audit): "Start with" says how much to take on first (Plan-8); an aim covers every task of its phase (Plan-9); real posts as leads, the appointing body for a task that creates an office, no short forms (Plan-10, Q12); steps in the order done, results in a sensible home, spending only where money is involved (Plan-11); one name for each body, records in lower case with no full stop, titles that are instructions (Plan-12). 4 (3 Dec 2026): in place / partly in place / not found, never "evidenced"; aims that complete "By the end:"; each step's "record" (what it leaves on file), stored as before under "submit". 3 (2 Dec 2026): one layer of how-to (the recommended step's first step is step 1), standalone wording, no framework placeholders; Harsha's pathway: check-first tasks, what is still missing, a proposed scope, what each step leaves on record. 2: suggested implementation steps under every task
STAGES = ('F', 'A', 'O')
# The phases as the reader sees them; the model sees the keys of STAGE_KEYS.
PHASE_NAMES = {'F': 'Foundations', 'A': 'Putting them into practice', 'O': 'Measuring results'}
STAGE_KEYS = {'F': 'foundations', 'A': 'practice', 'O': 'results'}
# (name kept from the pace screen and Goals and tasks, label, months, phases as (stage, first month, last month)).
PACES = (
    ('Immediate', 'Short term', 6, (('F', 1, 6),)),
    ('Progressive', 'Medium term', 12, (('F', 1, 4), ('A', 5, 12))),
    ('Gradual', 'Long term', 18, (('F', 1, 4), ('A', 5, 10), ('O', 11, 18))),
)
#: The time scales' names for a reader (Q8, 4 Dec 2026: "short term", "medium term", "long term", each with its
#: length under it, replacing "3–6 / 6–12 / 12–18 months"). The pace keys above stay as they are.
TIME_SCALES = {'Immediate': {'name': 'Short term', 'word': 'short-term', 'length': 'about 6 months'},
               'Progressive': {'name': 'Medium term', 'word': 'medium-term', 'length': 'about 12 months'},
               'Gradual': {'name': 'Long term', 'word': 'long-term', 'length': 'about 18 months'}}


def first_time_scale(practice_ids):
    """The shortest time scale whose plan takes in all of these practices' stages, as {'pace', 'name', 'word',
    'length'}, or None without practices. Plan-6 (walkthrough audit, 4 Dec 2026): a pillar's first step can lie
    beyond the chosen time scale (pillar 7's step on the short term), and the screens and reports say when it comes."""
    stages = {stage_of(c) for c in practice_ids or [] if c}
    if not stages:
        return None
    for name, _, _, phases in PACES:
        if stages <= {s for s, _, _ in phases}:
            return {'pace': name, **TIME_SCALES[name]}
    return None
# What each time scale does, for a reader who has never seen the framework (4 Dec 2026, Siddharth: "the foundations
# in every pillar" read as jargon). Sentences, without the full stop the screen adds.
SCOPE = {'Immediate': 'Set things up in every pillar: written rules, named responsibilities and first versions of the work',
         'Progressive': 'Set things up in every pillar, then put them to regular use',
         'Gradual': 'Set things up in every pillar, put them to regular use, then check the results they bring'}
MAX_PER_TASK = 3          # practices one task may complete
KINDS = ('check_first', 'extend', 'start')
# Request sizes (2 Dec 2026, run 4 on live: one pillar's reply ran past the 16,000-token allowance, which includes the
# model's thinking, and the whole command stopped). A pillar with more practices than this is written phase by phase;
# a truncated reply is split again (a phase in halves). Steps are asked for a few tasks at a time, halved on truncation.
WHOLE_PILLAR = 12
STEPS_PER_REQUEST = 8
# What the judge found for a practice not evidenced, from its record's parts (run 4: 58 of 116 nothing, 39 something
# related, 19 digital or general work): the per-practice signal for checking first (Harsha, 2 Dec).
FOUND_WORDS = {'nothing': 'nothing', 'related': 'something related', 'digital_only': 'digital work, not yet AI'}
FOUND_KEYS = {v: k for k, v in FOUND_WORDS.items()}
CHECK_VERBS = frozenset({'Confirm', 'Check', 'Verify'})
SCOPE_WORDS = 20
SUBMIT_WORDS = 15
#: The status words the plan writer reads (glossary-4, 3 Dec 2026).
PARTLY_WORD, NOT_FOUND_WORD = glossary.status('partly'), glossary.status('missing')
# A proposed scope may size the first version ("two departments"): small numbers only, and only there (Harsha, 2 Dec).
SCOPE_NUMBERS = ('1', '2', '3', '4', '5')
SCOPE_NUMBER_WORDS = 'one two three four five'
ACTION_WORDS = 20
HOW_WORDS = 45
AIM_WORDS = 30
BUILDS_ON_WORDS = 15
TOPIC_CHARS = 5000        # passages per topic of a pillar (starting value)
PILLAR_CHARS = 18000      # passages per pillar together (starting value)
PER_PILLAR = 20           # each pillar's own share, so one pillar's retries never starve another (run 4: 8 and 9)
MAX_CALLS = 9 * PER_PILLAR   # nine pillars: tasks (by phase for big pillars) and steps in batches, retries included
STEP_WORDS = 30
MIN_STEPS, MAX_STEPS = 2, 6
SIMILAR = 0.8             # word overlap at which two tasks' texts count as the same advice (starting value)
QUOTE = re.compile(r'["“”]')
# Words that open a sentence but not an instruction: a step must open with what to do.
NOT_A_VERB = {'the', 'a', 'an', 'this', 'that', 'these', 'those', 'it', 'its', 'our', 'your', 'we', 'they', 'there',
              'each', 'every', 'all', 'once', 'when', 'if', 'after', 'before', 'then', 'next', 'finally', 'first'}
STOP = {'the', 'a', 'an', 'of', 'to', 'and', 'or', 'in', 'on', 'for', 'with', 'by', 'at', 'from', 'that', 'this',
        'it', 'its', 'is', 'are', 'be', 'as', 'into', 'each', 'one', 'who', 'what', 'how', 'which', 'their', 'them'}


def stage_of(condition_id):
    letter = condition_id.rsplit('.', 1)[-1][:1]
    return letter if letter in STAGES else None


def pace(name):
    for row in PACES:
        if row[0] == name:
            return row
    raise ValueError(f'Unknown pace {name!r}.')


# ------------------------------------------------------------------ what the code decides

def _pillar_of(indicator):
    return indicator.get('pillar') or indicator['code'].rsplit('.', 1)[0]


def selection(rubric, records, steps_payload=None, actions=None):
    """[{pillar}] in the pillars' fixed order (1 to 9): each with its topics' open practices by stage and its
    recommended next step. records: {condition id: record}. actions: the chosen next steps (presentation's
    raw_actions); steps_payload: their stored text (next_steps.stored), when written."""
    from .next_steps import credit_of, done_when
    from .presentation import practice_label
    names, numbers, topics = glossary.pillars(), glossary.pillar_numbers(), glossary.dimensions()
    by_pillar = {}
    for indicator in rubric['indicators']:
        code = _pillar_of(indicator)
        pillar = by_pillar.setdefault(code, {'code': code, 'number': numbers.get(code), 'name': names.get(code, code),
                                             'practices': [], 'step': None})
        for condition in indicator['conditions']:
            stage = stage_of(condition['id'])
            credit = credit_of(records.get(condition['id']))
            if stage is None or credit >= 1:
                continue
            label, looked_for = practice_label(condition['id'], condition.get('text', ''))
            pillar['practices'].append({
                'id': condition['id'], 'stage': stage, 'topic': topics.get(indicator['code'], indicator.get('name', '')),
                'topic_code': indicator['code'], 'label': label, 'looked_for': looked_for,
                'done_when': done_when(condition), 'text': condition.get('text', ''),
                'status': 'partly' if credit > 0 else 'not_shown',
                # What the assessment did not find, for a partly evidenced practice (the assessors' language: the
                # writer completes exactly this, never redoes what is evidenced).
                'still_missing': _missing(records.get(condition['id'])) if 0 < credit < 1 else [],
                'found': found_in(records.get(condition['id'])) if credit <= 0 else ''})
    written = (steps_payload or {}).get('actions') or {}
    from .next_steps import action_key
    for action in actions or []:
        pillar = by_pillar.get(action.get('area_code'))
        if pillar is None:
            continue
        text = written.get(action_key(action))
        open_ids = {p['id'] for p in pillar['practices']}
        ids = [c['id'] for c in action['conditions'] if c['id'] in open_ids]
        if ids:
            pillar['step'] = {'practice_ids': ids, 'text': text}
    return sorted(by_pillar.values(), key=lambda p: (p['number'] or 99, p['code']))


def standing(rubric, credits):
    """{pillar code: [dimension]}: where each dimension of the framework stands (Harsha, 2 Dec 2026: "show the path
    from current capability to the target", Foundation → Adoption → Sustained outcomes). The rubric already defines
    each stage: two practices per dimension per stage. The code decides the stage reached, strictly: a stage is reached
    once its practices and every earlier stage's are evidenced in full, so a later practice evidenced over an
    unfinished foundation does not count as a stage reached (it still earns its credit in the score). credits:
    {practice id: credit}."""
    names = glossary.dimensions()
    out = {}
    for indicator in rubric['indicators']:
        by_stage = {s: [] for s in STAGES}
        for condition in indicator['conditions']:
            stage = stage_of(condition['id'])
            if stage:
                by_stage[stage].append(float(credits.get(condition['id']) or 0.0))
        reached, nxt = None, None
        for stage in STAGES:
            if by_stage[stage] and all(c >= 1 for c in by_stage[stage]) and nxt is None:
                reached = stage
            elif nxt is None:
                nxt = stage
        every = [c for s in STAGES for c in by_stage[s]]
        out.setdefault(_pillar_of(indicator), []).append({
            'code': indicator['code'], 'name': names.get(indicator['code'], indicator.get('name', '')),
            'reached': reached, 'reached_name': PHASE_NAMES[reached] if reached else '',
            'next': nxt, 'next_name': PHASE_NAMES[nxt] if nxt else '',
            'stages': {s: ('evidenced' if v and all(c >= 1 for c in v) else 'partly' if any(c > 0 for c in v)
                           else 'not_evidenced') for s, v in by_stage.items()},
            'evidenced': sum(c >= 1 for c in every), 'partly': sum(0 < c < 1 for c in every),
            'not_evidenced': sum(c <= 0 for c in every), 'practices': len(every)})
    return out


def found_in(record):
    """What the judge found for a practice it gave no credit: 'nothing' (every part not found and no quotation),
    'digital_only' (digital or general work, not about AI), or 'related' (something near it, not enough to count;
    also a part shown in full that still earned nothing)."""
    parts = (record or {}).get('parts') or []
    seen = {p.get(k) for p in parts for k in ('credited_as', 'second_credited_as') if p.get(k)} - {'not_found'}
    if not seen and not (record or {}).get('citations'):
        return 'nothing'
    if seen and seen <= {'digital_only'}:
        return 'digital_only'
    return 'related'


def _missing(record):
    from .action_plan import missing_parts
    try:
        return missing_parts({'condition_id': record.get('condition_id'), **record}) if record else []
    except Exception:   # an unreadable record gives no detail, never a failed plan
        logger.warning('transformation_plan.missing_failed', exc_info=True)
        return []


def projection(result, records, stages):
    """(score, tier name) if every practice of `stages` were shown in full and everything else stayed as credited:
    presentation.basics_score's arithmetic, for any set of stages. With every stage it is 100 for any college, so
    the screens say "every practice evidenced" there instead of a number (projection_view)."""
    from .next_steps import credit_of
    from .presentation import level
    total = sum(float(i.get('weight_units') or 0) for i in result['indicators'])
    if not total:
        return 0.0, level(0.0)['name']
    score = 0.0
    for indicator in result['indicators']:
        conditions = indicator['conditions']
        if not conditions:
            continue
        credits = [1.0 if stage_of(c['id']) in stages else credit_of(records.get(c['id'])) for c in conditions]
        score += float(indicator.get('weight_units') or 0) / total * 100 * sum(credits) / len(conditions)
    return score, level(score)['name']


def projection_view(result, records, stages):
    """The projection as the screens show it. every_practice: the time scale takes in every stage, so its projection
    is the whole framework, 100 out of 100 for any college (run 4, 2 Dec 2026: "Leading, about 100 out of 100" read
    as a promise); the screens say so in words and give no number."""
    from .presentation import whole
    score, tier = projection(result, records, set(stages))
    every = set(stages) >= set(STAGES)
    return {'score': None if every else whole(score), 'tier': tier, 'every_practice': every}


# ------------------------------------------------------------------ the writer (one request per pillar)

TASK = """Your task: the institution's transformation plan for ONE pillar, built only from the requirements and \
passages you are given.

You receive which result the plan is built from ("result": a Stage 1 result, before the follow-up questions, or the \
final result); the pillar; its requirements not yet fully in place, grouped by phase ("foundations": the basics; \
"practice": putting them to work; "results": measuring what they achieve), each with an id (R1, R2, ...), its label \
and standard (what it asks, in the words the reader sees), when it counts as done, whether it is partly \
in place and, if so, what is "still_missing" (the assessors' working language: never copy it); passages from the institution's own documents; and, \
where one is already written, the recommended next step for this pillar, whose requirements are already covered by it.

Each passage has an id (P1, P2, ...), the document and page it comes from, and a role:
- "credited": the assessment found this passage evidences part of a requirement of this pillar.
- "seen": read for this pillar; it may or may not bear on a requirement.
- "related": from elsewhere in the documents, close to this pillar (a policy, office, system, programme or record). It \
may be something to build on; it is never evidence that a requirement exists.
- "ai_work": AI work the assessment confirmed the institution already does, from any pillar.
"close": true marks a real starting point; a passage with "close": false only shares words with the requirements.

Write:
- aims: for each phase given, one phrase of at most 30 words that the report prints after "By the end:": what the \
institution will have in this pillar once that phase is done, in its own terms, starting with the thing itself ("a \
named office responsible for its digital and AI priority, and a named support contact for each digital service"). \
It covers every task of that phase, the first included, and no other work. Not "The institution will ...", and not \
a list of the requirements.
- tasks: the work. Every requirement id given must appear in exactly one task, and a task covers requirements of one phase \
only. Put requirements in one task only where one piece of work genuinely completes them all (at most three); otherwise \
one task per requirement. For each task:
  - practice_ids: the ids of the requirements it completes.
  - kind: how the work starts.
    Each requirement not found says what the assessment "found" in the documents: "nothing", "something related" \
(not enough to count) or "digital work, not yet AI".
    "check_first": only on a Stage 1 result, and only for requirements where nothing was found. Before the follow-up \
questions, not found in the documents is not the same as not done: the institution may do it without having \
written it down. The action opens with Confirm, Check or Verify and says what record would show it; how says what to \
put in place only if the check finds nothing.
    "extend": the institution has something to build on: a requirement partly in place (the task completes exactly \
what "still_missing" lists, in the institution's terms, and never redoes what is in place), or something related or \
digital work found, which the task takes further.
    "start": nothing found and nothing in the passages is a fair starting point (on a final result, the follow-up \
questions have already asked); the first simple version that would count. builds_on is then empty.
  - scope: how much to take on first, as a proposal for the institution to confirm: a short phrase of at most 20 words \
that the report prints after "Start with", giving a size and the thing ("two departments, one existing course each, \
in the next semester"; "one office: the student information system alone"). Never a list of what the task concerns \
("the strategic plan and its AI priority" is not a size). Small numbers (one to five) are allowed here and only here. \
Empty where the requirement is institution-wide by nature (a policy, a register).
  - action: one sentence of at most 20 words, opening with a verb (Extend, Adopt, Document, Establish, Assign, \
Introduce, Integrate ...), saying what the institution should do in its own terms: its own offices, programmes, \
systems and documents where the passages name them. It is the task's title: an instruction that reads alone, never a \
condition ("If the check finds nothing, …") or "Make sure …". Not a copy of the requirement.
  - how: at most two sentences (45 words together): the approach in brief. The suggested implementation, written \
next, carries it out step by step and is what the reader sees, so this is its brief, not a step.
  - builds_on: a short noun phrase of at most 15 words naming what the task builds on, as the passages name it. Empty \
when no passage is a fair starting point.
  - owner: the office responsible. Use an office, body, committee or role NAMED in one of the passages (kind \
"named_in_documents", with the passage id and the name copied exactly as written). Where no named office fits, a \
generic role of the form "the office responsible for ..." (kind "suggested_role", passage_id empty), or the \
"generic_owner" given; prefer a post every institution has (the Registrar, the Principal, the Dean of Academics, the \
head of IT) over a long invented office. Where the task is to name or create an office or responsibility, the owner is \
the body that appoints it (the Registrar or the Principal, as the passages name them), never the office that does \
not exist yet. A short form is written in full ("the head of department", not "HoD"). Never a person.

Further rules:
- Build on what the institution has wherever a passage marked "close" shows a real starting point; never claim it has \
something no passage shows.
- One name for each thing: name each programme, unit, office and body the same way in every task, as the passages \
name it, with the programme it belongs to; never treat two programmes as one, and never one body under several names \
("the Entrepreneurship Development Cell" throughout, not also "the Incubation Cell"). No brackets inside brackets.
- No quotations: never copy words from the passages inside quotation marks.
- Keep each task in proportion: a first version that would count, never a large new budget, structure or programme.
- No codes or ids (other than in practice_ids), scores, months, dates or internal words (credit, \
rubric, passage, phase) in any text.
- Do not decide whether a requirement is in place; the statuses are given."""


def prompt(word='institution'):
    from .house_style import REPORT, prompt as build
    return build(REPORT, TASK, word)


def schema(practice_ids, passage_ids, phases):
    # Plain strings, checked in code (validate): an enum over the ids would grow the response format with the pillar,
    # and Claude refuses formats whose compiled grammar is too large (26 Nov, the keyed judging format).
    ids = {'type': 'array', 'items': {'type': 'string'}}
    return {'type': 'object', 'additionalProperties': False, 'required': ['aims', 'tasks'], 'properties': {
        'aims': {'type': 'array', 'items': {
            'type': 'object', 'additionalProperties': False, 'required': ['phase', 'text'],
            'properties': {'phase': {'type': 'string', 'enum': list(phases)}, 'text': {'type': 'string'}}}},
        'tasks': {'type': 'array', 'items': {
            'type': 'object', 'additionalProperties': False,
            'required': ['practice_ids', 'kind', 'action', 'how', 'scope', 'builds_on', 'owner'],
            'properties': {
                'practice_ids': ids, 'kind': {'type': 'string', 'enum': list(KINDS)},
                'action': {'type': 'string'}, 'how': {'type': 'string'}, 'scope': {'type': 'string'},
                'builds_on': {'type': 'string'},
                'owner': {'type': 'object', 'additionalProperties': False, 'required': ['name', 'kind', 'passage_id'],
                          'properties': {'name': {'type': 'string'},
                                         'kind': {'type': 'string', 'enum': ['named_in_documents', 'suggested_role']},
                                         'passage_id': {'type': 'string'}}}}}}}}


def pillar_packet(pillar, target, to_write):
    """What the model is given for one pillar: its open practices to word (short ids R1, R2 ...) by phase, the
    recommended next step already written, and passages from the run's saved record (next_steps.packet per topic,
    merged, the credited and closest first, within TOPIC_CHARS a topic and PILLAR_CHARS in all)."""
    from .next_steps import packet
    # Numbered in the order the model reads them: by stage, then the rubric's order.
    ordered = sorted(to_write, key=lambda p: STAGES.index(p['stage']))
    short = {p['id']: f'R{n}' for n, p in enumerate(ordered, 1)}
    passages, seen, used = [], set(), 0
    for topic_code in dict.fromkeys(p['topic_code'] for p in pillar['practices']):
        conditions = [{'id': p['id'], 'text': p['text']} for p in pillar['practices'] if p['topic_code'] == topic_code]
        topic = next(p['topic'] for p in pillar['practices'] if p['topic_code'] == topic_code)
        try:
            given = packet({'code': topic_code, 'area_code': pillar['code'], 'area': pillar['name'], 'title': topic,
                            'step': '', 'conditions': conditions}, target)
        except Exception:   # a topic without a saved packet gives no passages, never a failed plan
            logger.warning('transformation_plan.packet_failed topic=%s', topic_code, exc_info=True)
            continue
        order = sorted(given['passages'], key=lambda p: (p['role'] != 'credited', not p.get('close'),
                                                         p['role'] != 'ai_work'))
        taken = 0
        for p in order:
            key = re.sub(r'\s+', ' ', p['text'].lower())[:200]
            if key in seen or taken + len(p['text']) > TOPIC_CHARS or used + len(p['text']) > PILLAR_CHARS:
                continue
            seen.add(key)
            taken += len(p['text'])
            used += len(p['text'])
            passages.append({'id': f'P{len(passages) + 1}', 'role': p['role'], 'where': p['where'],
                             'close': bool(p.get('close')), 'text': p['text']})
    phases = []
    for stage in STAGES:
        rows = [p for p in to_write if p['stage'] == stage]
        if rows:
            phases.append({'phase': STAGE_KEYS[stage], 'practices': [
                {'id': short[p['id']], 'topic': p['topic'], 'label': p['label'], 'standard': p['looked_for'],
                 'done_when': 'Done when ' + p['done_when'],
                 'status': PARTLY_WORD if p['status'] == 'partly' else NOT_FOUND_WORD,
                 **({'still_missing': p['still_missing']} if p.get('still_missing') else {}),
                 **({'found': FOUND_WORDS[p.get('found') or 'nothing']} if p['status'] != 'partly' else {})}
                for p in rows]})
    step = (pillar.get('step') or {}).get('text')
    from .next_steps import GENERIC_OWNERS
    return {'college': target['college'],
            'generic_owner': GENERIC_OWNERS.get(pillar['code'], 'the office responsible for this area'),
            'result': ('final result' if target.get('final') else
                       'Stage 1 result, before the follow-up questions'),
            'pillar': f"Pillar {pillar['number']}: {pillar['name']}",
            'phases': phases, 'passages': passages,
            'recommended_next_step': ({'action': step.get('action'), 'builds_on': step.get('builds_on')}
                                      if step else None)}, {v: k for k, v in short.items()}


def _clean(value):
    return re.sub(r'\s+', ' ', str(value or '')).strip()


def validate(given, back, output):
    """(aims, tasks, problems). aims: {stage: text} that passed; tasks: the tasks that passed, with real practice ids;
    problems: one line each, for the retry and the job's record. A task with any problem is left out; a coverage
    problem (a practice in no task or two) is reported, and the practices it leaves out get fallback tasks."""
    from .next_steps import ACTION_VERBS, PERSON, SUGGESTED_ROLE, _norm, check_context, field_problems
    problems = []
    passages = {p['id']: p for p in given['passages']}
    lines = [r['standard'] + ' ' + r['done_when'] + ' ' + r['label'] + ' ' + r['topic']
             for ph in given['phases'] for r in ph['practices']]
    ctx = check_context(given['college'], [given['pillar']], given['passages'], lines)
    scope_ctx = scope_context(ctx)
    partly = {r['id'] for ph in given['phases'] for r in ph['practices'] if r['status'] == PARTLY_WORD}
    found_of = {r['id']: FOUND_KEYS.get(r.get('found'), 'nothing') for ph in given['phases'] for r in ph['practices']
                if r['status'] != PARTLY_WORD}
    final = given.get('result') == 'final result'
    stage_of_short = {r['id']: next(s for s, k in STAGE_KEYS.items() if k == ph['phase'])
                      for ph in given['phases'] for r in ph['practices']}
    out = output or {}

    def text_problems(where, value, recommending):
        found = field_problems(where, value, ctx, recommending=recommending)
        if QUOTE.search(value):
            found.append(f'{where}: no quotations; say it in your own words.')
        return found

    aims = {}
    wanted = {ph['phase'] for ph in given['phases']}
    for n, aim in enumerate(out.get('aims') or [], 1):
        phase, text = (aim or {}).get('phase'), _clean((aim or {}).get('text'))
        where = f'aim {n}'
        found = []
        if phase not in wanted:
            found.append(f'{where}: phase must be one of {sorted(wanted)}.')
        if not text:
            found.append(f'{where}: empty.')
        elif len(text.split()) > AIM_WORDS:
            found.append(f'{where}: at most {AIM_WORDS} words.')
        found += text_problems(where, text, True)
        if found:
            problems += found
        elif phase not in {STAGE_KEYS[s] for s in aims}:
            aims[next(s for s, k in STAGE_KEYS.items() if k == phase)] = text
    missing_aims = wanted - {STAGE_KEYS[s] for s in aims}
    if missing_aims and not any(p.startswith('aim ') for p in problems):
        problems.append(f'aims: give one for each phase: {sorted(missing_aims)}.')

    tasks, covered = [], {}
    for n, task in enumerate(out.get('tasks') or [], 1):
        task = task or {}
        where = f'task {n}'
        ids = [i for i in task.get('practice_ids') or [] if isinstance(i, str)]
        action, how, builds_on = _clean(task.get('action')), _clean(task.get('how')), _clean(task.get('builds_on'))
        kind, scope = task.get('kind'), _clean(task.get('scope'))
        owner = task.get('owner') or {}
        owner = {'name': _clean(owner.get('name')), 'kind': owner.get('kind'), 'passage_id': _clean(owner.get('passage_id'))}
        found = []
        unknown = [i for i in ids if i not in stage_of_short]
        if not ids:
            found.append(f'{where}: name the requirements it completes in practice_ids.')
        if unknown:
            found.append(f'{where}: practice_ids {unknown} were not given.')
        if len(ids) > MAX_PER_TASK:
            found.append(f'{where}: at most {MAX_PER_TASK} requirements in one task.')
        if len({stage_of_short.get(i) for i in ids if i in stage_of_short}) > 1:
            found.append(f'{where}: a task covers requirements of one phase only.')
        if not action:
            found.append(f'{where}: action is empty.')
        elif len(action.split()) > ACTION_WORDS:
            found.append(f'{where}: action: at most {ACTION_WORDS} words; put the detail in how.')
        elif action.split()[0].strip(',.') not in (ACTION_VERBS | CHECK_VERBS) - {'Name'}:
            found.append(f'{where}: action: open with a verb (Extend, Document, Establish, Integrate, Assign ...).')
        if kind not in KINDS:
            found.append(f'{where}: kind must be one of {list(KINDS)}.')
        elif kind == 'check_first':
            if action and action.split()[0].strip(',.') not in CHECK_VERBS:
                found.append(f'{where}: a check_first action opens with Confirm, Check or Verify.')
            if ids and all(i in partly for i in ids):
                found.append(f'{where}: check_first is for requirements not found; one partly in place is extend.')
            elif any(i in partly or found_of.get(i, 'nothing') != 'nothing' for i in ids):
                found.append(f'{where}: check_first is only for requirements where nothing was found; where something '
                             f'related was found, extend it.')
            if final:
                found.append(f'{where}: this is the final result: the follow-up questions have already checked, so '
                             f'nothing found means start, not check_first.')
        elif kind == 'start' and builds_on:
            found.append(f'{where}: builds_on must be empty for a start.')
        if len(scope.split()) > SCOPE_WORDS:
            found.append(f'{where}: scope: at most {SCOPE_WORDS} words.')
        elif scope:
            found += scope_problems(f'{where} scope', scope, scope_ctx)
        if not how:
            found.append(f'{where}: how is empty.')
        elif len(how.split()) > HOW_WORDS:
            found.append(f'{where}: how: at most {HOW_WORDS} words.')
        if len(builds_on.split()) > BUILDS_ON_WORDS:
            found.append(f'{where}: builds_on: at most {BUILDS_ON_WORDS} words.')
        # Who leads it is repaired, never a reason to send the task back (3 Dec 2026, run 4: the owner line was most
        # of the problems left after the retries, and the retries spent the calls pillars 8 and 9 needed).
        owner = repaired_owner(owner, passages, given.get('generic_owner') or 'the office responsible for this area')
        owner = appointing_owner(owner, action, passages)
        found += text_problems(f'{where} action', action, True)
        found += text_problems(f'{where} how', how, True)
        if builds_on:
            found += text_problems(f'{where} builds_on', builds_on, False)
        for i in ids:
            covered.setdefault(i, []).append(n)
        if found:
            problems += found
            continue
        tasks.append({'stage': stage_of_short[ids[0]], 'practice_ids': [back[i] for i in ids], 'action': action,
                      'how': how, 'builds_on': builds_on, 'kind': kind, 'scope': scope,
                      'owner': {'name': owner['name'], 'suggested': owner['kind'] == 'suggested_role',
                                'source': passages[owner['passage_id']]['where']
                                if owner['kind'] == 'named_in_documents' else None},
                      'written': True})
    # The same advice under two tasks is no advice (Siddharth, 2 Dec): a later task repeating an earlier one's action
    # or how is sent back.
    kept = []
    for task in tasks:
        twin = next((k for k in kept if similar(task['how'], k['how']) or similar(task['action'], k['action'])), None)
        if twin is not None:
            problems.append(f"the task for {task['practice_ids']} repeats the advice of the task for "
                            f"{twin['practice_ids']}; make each task's action and how its own.")
            continue
        kept.append(task)
    tasks = kept
    twice = sorted(i for i, ns in covered.items() if len(ns) > 1)
    if twice:
        problems.append(f'requirements {twice} are in more than one task; each belongs to exactly one.')
        tasks = [t for t in tasks if not any(back_id in {back[i] for i in twice} for back_id in t['practice_ids'])]
    left = sorted(set(stage_of_short) - set(covered))
    if left:
        problems.append(f'requirements {left} are in no task; every requirement given belongs to exactly one.')
    return aims, tasks, problems


ROLE = re.compile(r'^the [a-z][a-z\- ]*? responsible for \S.*$')


#: Posts every institution has, allowed as a suggested lead in place of a long invented office (Plan-10, walkthrough
#: audit of 4 Dec 2026).
COMMON_POSTS = {p.lower(): p for p in ('the Registrar', 'the Principal', 'the Vice-Chancellor', 'the Dean of Academics',
                                       'the head of IT', 'the head of department', 'the head of the institution')}
#: A task whose work is to name or create an office or a responsibility (Q12, 4 Dec 2026).
CREATES_OFFICE = re.compile(r'^(?:Assign|Designate|Appoint|Name|Nominate|Constitute|Set up|Create)\b|'
                            r'\b(?:name|designate|appoint|assign)\w* (?:\w+ ){0,4}(?:office|officer|role|committee|cell|'
                            r'responsib\w+)', re.I)
APPOINTING = ('Registrar', 'Principal', 'Vice-Chancellor', 'Vice Chancellor')


def appointing_owner(owner, action, passages):
    """Q12 (decisions of 4 Dec 2026): where a task is itself to name or create an office, its lead is the body that
    appoints it, never the office that does not exist yet ("The office responsible for data protection …" leading
    "Assign … responsibility for personal and sensitive data"). The Registrar or the Principal as the passages name
    them, else the head of the institution, suggested. Any lead the passages name is kept."""
    if owner.get('kind') != 'suggested_role' or not CREATES_OFFICE.search(action or ''):
        return owner
    for title in APPOINTING:
        for pid, passage in passages.items():
            if re.search(rf'\b{re.escape(title)}\b', passage['text']):
                return {'name': title, 'kind': 'named_in_documents', 'passage_id': pid}
    return {'name': 'the head of the institution', 'kind': 'suggested_role', 'passage_id': ''}


def repaired_owner(owner, passages, generic):
    """A usable owner: a name copied from its passage (or from any passage that has it), a plain role ("the office
    responsible for the ERP system": capitalised words only where the passages use them), or else the pillar's
    generic role, marked suggested. Never a person."""
    from .next_steps import PERSON, _norm
    name, kind = owner.get('name') or '', owner.get('kind')
    if name and not PERSON.search(name):
        if kind == 'named_in_documents':
            if owner.get('passage_id') in passages and _norm(name) in _norm(passages[owner['passage_id']]['text']):
                return owner
            for pid, passage in passages.items():
                if _norm(name) in _norm(passage['text']):
                    return {**owner, 'passage_id': pid}
        elif kind == 'suggested_role' and name.lower() in COMMON_POSTS:
            return {**owner, 'name': COMMON_POSTS[name.lower()]}
        elif kind == 'suggested_role' and ROLE.match(name):
            own = ' '.join(p['text'] for p in passages.values())
            capitals = [w for w in re.findall(r"\b[A-Z][\w'&\-]*", name) if w not in ('IT', 'AI')]
            if all(re.search(rf'\b{re.escape(w)}\b', own) for w in capitals):
                return owner
    return {'name': generic, 'kind': 'suggested_role', 'passage_id': ''}


def scope_context(ctx):
    """The checks' context for a proposed scope: small numbers allowed (SCOPE_NUMBERS), nothing else loosened."""
    return {**ctx, 'everything': ctx['everything'] + ' ' + SCOPE_NUMBER_WORDS,
            'allowed_numbers': set(ctx['allowed_numbers']) | set(SCOPE_NUMBERS)}


def scope_problems(where, scope, scope_ctx):
    from .next_steps import field_problems
    found = field_problems(where, scope, scope_ctx, recommending=True)
    if QUOTE.search(scope):
        found.append(f'{where}: no quotations; say it in your own words.')
    return found


def _content_words(text):
    return set(re.findall(r'[a-z]+', (text or '').lower())) - STOP


def similar(a, b):
    """True when two texts give the same advice: most of their words shared (SIMILAR). Short texts never count."""
    wa, wb = _content_words(a), _content_words(b)
    if min(len(wa), len(wb)) < 5:
        return False
    return len(wa & wb) / len(wa | wb) >= SIMILAR


STEPS_TASK = """Your task: a suggested implementation for each task of ONE pillar of the institution's transformation \
plan: the steps an administrator could follow to carry the task out, so they know exactly where to start.

You receive the pillar; its tasks, each with an id (T1, T2, ...), what to do ("action"), the approach in brief \
("approach"), what it builds on, who leads it, and the requirements it completes, each with its standard and when it \
counts as done; passages from the institution's own documents (roles as in the plan: credited, seen, related, \
ai_work; "close" marks a real starting point); and, on a later request, the steps already written for other tasks.

The reader sees each task's action, then your steps, and nothing else of how to do it: your steps carry out the \
approach, so never restate the action or the approach as a step of its own.

For each task you are asked for, write the steps, in order. How many (two to six, usually three or four) and how \
detailed is your judgment: as many as a careful administrator would need, no more.
- A task with a "first_step" already has its first step: it is the recommended next step's first step, printed word \
for word in the report. Write only the steps that follow it (one to five), continuing from where it leaves off; never \
repeat or reword it. Give what that first step leaves on file in "first_step_record".
- Each step has two parts. "step": one sentence of at most 30 words, opening with what to do (Ask, Draft, Hold, \
Collect, Agree, Circulate, Record, File, Review, Present, Assign, Pilot ...). "record": what the step leaves on \
file that someone could check later, a short noun phrase of at most 15 words, in lower case unless it begins with a \
name, with no full stop ("the draft escalation route", "the minutes of the meeting that approved it", "the list of \
courses with their leads"). The report prints it as "Record to keep"; nothing is sent anywhere.
- Steps run in the order they are done: a step never uses what a later step produces (send the question before \
filing the replies).
- Put each result where the people it concerns will look for it: a governing body's decision route in its own rules \
or minutes, a teaching change in the course's own documents; never in a system or procedure meant for something \
else (a governing body's route does not belong in the staff appraisal system or the complaints guidance).
- Name each programme, unit and body exactly as the task names it, in every step.
- Concrete: who does it, through which office, committee, meeting, document, system, programme or service, and what \
it produces. Use the names the passages give. Where they name none, describe the kind of thing in plain lower-case \
words ("the office responsible for IT", "a plagiarism-detection service", "the department's staff meeting"), never a \
brand, product or organisation the passages do not name.
- The last step's "record" is the one that shows the requirement done, as its "done when" line describes; the step \
says who keeps it.
- Stay inside the task: nothing its requirements do not ask for.
- In proportion: existing bodies, meetings, documents and systems first.
- Mention spending, budgets, purchases or hiring only where the task cannot be done without them; a list, a form, a \
meeting or a review needs none. Where a requirement genuinely needs spending, hiring, a purchase or outside help (computing, a tool, a trainer), \
recommend it the way a careful finance office would expect, in this order: first check what the institution already \
has that could serve (an existing licence, system, staff member or partnership, or a free or shared option); then \
propose the smallest version that would count (a pilot, one department, a short-term arrangement); say what it is \
for and which requirement it serves; put it as a short proposal to the body that approves such spending (named in the \
passages, else "the body that approves the institution's budget"); and keep the record of the decision. Never an \
amount, salary or supplier the passages do not give, and never spending where existing means would do.
- No numbers of people, days, sessions, amounts or percentages unless a passage gives them. No legal or regulatory \
claims. Never a person.
- The tasks are given in the order they are done. A step may build on what an EARLIER task of this pillar produces, \
naming it by what it is ("the inventory of AI tools", "the approved AI use policy"), never by its id or number, and \
never on a later task.
- Each task's steps are its own: building on an earlier task is welcome, repeating its steps is not, here or in the \
steps already written.
- No quotations from the passages, no codes or ids, and none of these words: requirement, indicator, credit, rubric, \
passage, phase."""


def steps_prompt(word='institution'):
    from .house_style import REPORT, prompt as build
    return build(REPORT, STEPS_TASK, word)


STEPS_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['tasks'], 'properties': {
    'tasks': {'type': 'array', 'items': {
        'type': 'object', 'additionalProperties': False, 'required': ['task_id', 'first_step_record', 'steps'],
        'properties': {'task_id': {'type': 'string'}, 'first_step_record': {'type': 'string'},
                       'steps': {'type': 'array', 'items': {
                           'type': 'object', 'additionalProperties': False, 'required': ['step', 'record'],
                           'properties': {'step': {'type': 'string'}, 'record': {'type': 'string'}}}}}}}}}


def step_text(step):
    """A step's instruction: steps are {'step', 'submit'} (2 Dec 2026, Harsha: each with something to submit);
    plans written before that hold plain strings."""
    return step.get('step') or '' if isinstance(step, dict) else str(step or '')


def steps_given(base, tasks, practices):
    """What the steps request is given: the pillar's passages and its tasks (short ids T1, T2 ...). A pinned
    recommended step brings its first step as "first_step" (fixed: the reports print it), not as its approach."""
    rows = []
    for n, t in enumerate(tasks, 1):
        owner = t.get('owner') or {}
        row = {'id': f'T{n}', 'action': t['action'], 'approach': '' if t.get('recommended') else t.get('how') or '',
               'builds_on': t.get('builds_on') or '',
               'led_by': (owner.get('name') or '') + (' (suggested)' if owner.get('suggested') else ''),
               'practices': [{'standard': practices[c]['looked_for'],
                              'done_when': 'Done when ' + practices[c]['done_when']}
                             for c in t['practice_ids'] if c in practices]}
        if first_step_of(t):
            row['first_step'] = first_step_of(t)
        rows.append(row)
    return {'college': base['college'], 'pillar': base['pillar'], 'passages': base['passages'], 'tasks': rows}


#: Words a "Record to keep" phrase may open with that are not names: written in lower case (Plan-12, walkthrough audit of
#: 4 Dec 2026: "The draft referral section" beside "the draft AI-use section").
RECORD_OPENERS = {'the', 'a', 'an', 'draft', 'minutes', 'list', 'signed', 'approved', 'written', 'updated', 'final',
                  'copy', 'notes', 'record', 'records', 'register', 'letter', 'one', 'each', 'agreed', 'filed',
                  'completed', 'dated', 'revised', 'circulated', 'summary', 'report', 'form', 'forms', 'replies'}


def record_phrase(text):
    """A "Record to keep" phrase in one form: lower case unless it opens with a name, no full stop."""
    text = (text or '').strip().rstrip('.').strip()
    first = text.split(' ', 1)[0] if text else ''
    if first[:1].isupper() and first[1:].islower() and first.lower() in RECORD_OPENERS:
        text = first.lower() + text[len(first):]
    return text


def first_step_of(task):
    """The fixed first implementation step: a pinned recommended step's own first step, as the reports print it."""
    return (task.get('how') or '').strip() if task.get('recommended') else ''


def validate_steps(given, output, asked, accepted=None):
    """({task id: {'steps': [{'step', 'submit'}], 'first_submit'}} that passed, problems). asked: the task ids asked
    for; accepted: {task id: [step texts]} already written, which a new step must not repeat."""
    from .next_steps import check_context, field_problems
    accepted = {k: [step_text(s) for s in v] for k, v in (accepted or {}).items()}
    for t in given['tasks']:   # another task's fixed first step is a step it already has
        if t.get('first_step'):
            accepted[t['id']] = [t['first_step']] + list(accepted.get(t['id']) or [])

    def submit_problems(where, submit):
        if not submit:
            return [f'{where}: give what it leaves on file in record.']
        found = []
        if len(submit.split()) > SUBMIT_WORDS:
            found.append(f'{where}: record: at most {SUBMIT_WORDS} words.')
        if QUOTE.search(submit):
            found.append(f'{where}: record: no quotations.')
        return found + field_problems(f'{where} record', submit, ctx, recommending=True)
    lines = [' '.join([t['action'], t['approach'], t.get('first_step') or '', t['builds_on'], t['led_by']]
                      + [p['standard'] + ' ' + p['done_when'] for p in t['practices']]) for t in given['tasks']]
    ctx = check_context(given['college'], [given['pillar']], given['passages'], lines)
    by_id = {t['id']: t for t in given['tasks']}
    problems, passed, seen = [], {}, set()
    for item in (output or {}).get('tasks') or []:
        item = item or {}
        tid = item.get('task_id')
        # The model's "record" is stored as "submit", as plans written before 3 Dec 2026 hold it.
        rows = [{'step': _clean((x or {}).get('step')),
                 'submit': record_phrase(_clean((x or {}).get('record') or (x or {}).get('submit')))}
                for x in item.get('steps') or [] if isinstance(x, dict) and _clean((x or {}).get('step'))]
        steps = [r['step'] for r in rows]
        found = []
        if tid not in asked:
            problems.append(f'task_id {tid!r} was not asked for.')
            continue
        if tid in seen:
            problems.append(f'{tid}: give its steps once.')
            continue
        seen.add(tid)
        task = by_id.get(tid) or {}
        fixed = task.get('first_step') or ''
        # A fixed first step counts towards the steps the reader sees (two to six in all).
        least, most = (MIN_STEPS - 1, MAX_STEPS - 1) if fixed else (MIN_STEPS, MAX_STEPS)
        if not least <= len(steps) <= most:
            found.append(f'{tid}: give {least} to {most} steps' + (' after its first_step.' if fixed else '.'))
        first_submit = record_phrase(_clean(item.get('first_step_record') or item.get('first_step_submit'))) if fixed else ''
        if fixed:
            found += submit_problems(f'{tid} first_step', first_submit)
        for n, (step, row) in enumerate(zip(steps, rows), 2 if fixed else 1):
            where = f'{tid} step {n}'
            found += submit_problems(where, row['submit'])
            # One layer of how-to: a step that says again what the task, its approach or its first step say.
            if any(similar(step, said) for said in (task.get('action'), task.get('approach'), fixed) if said):
                found.append(f'{where} says again what the task already says; write the next thing to do.')
            if len(step.split()) > STEP_WORDS:
                found.append(f'{where}: at most {STEP_WORDS} words.')
            if step.split()[0].lower().strip(',.') in NOT_A_VERB:
                found.append(f'{where}: open with what to do (Ask, Draft, Hold, Record ...).')
            if QUOTE.search(step):
                found.append(f'{where}: no quotations; say it in your own words.')
            found += field_problems(where, step, ctx, recommending=True)
            for other, others in accepted.items():
                if other == tid:
                    continue
                if any(similar(step, o) for o in others):
                    found.append(f"{where} repeats a step of {other}; make each task's steps its own.")
                    break
        if found:
            problems += found
            continue
        passed[tid] = {'steps': rows, 'first_submit': first_submit}
        accepted[tid] = ([fixed] if fixed else []) + steps
    missing = [t for t in asked if t not in seen]
    if missing:
        problems.append(f'tasks {missing} have no steps; give steps for every task asked for.')
    return passed, problems


# Words that mark a step as spending money or taking on people: the task is marked "needs spending approval".
#: Words that mean the step spends money. "Fund" and "cost" alone are not among them (Plan-11, walkthrough audit of 4
#: Dec 2026: a task to record decisions about funding AI projects, whose steps were a list, a form, a meeting and
#: reviews, was marked "May need spending approval").
SPENDING = re.compile(r'\b(purchas\w*|procur\w*|buy\w*|hir(e|es|ed|ing)\b|recruit\w*|subscri\w*|'
                      r'licen[cs](e|es|ing)\b|consultan\w*|vendor\w*|supplier\w*|spend\w*|'
                      r'budget (?:approval|request|proposal|line|head)\w*|approves? (?:the )?(?:\w+\'s )?budget)',
                      re.IGNORECASE)


def needs_spending(steps):
    return any(SPENDING.search(step_text(s) + ' ' + (s.get('submit') or '' if isinstance(s, dict) else ''))
               for s in steps or [])


def write_steps(base, tasks, practices, model, take_call, skip_error=None, word='institution'):
    """Attach 'steps' to every task (an empty list where none passed). Asked a few tasks at a time
    (STEPS_PER_REQUEST), each batch up to three requests: the second and third ask again only for the tasks still
    without steps, showing the steps already written so none is repeated. A truncated reply halves the batch.
    Returns (calls, problems)."""
    given = steps_given(base, tasks, practices)
    ids = [t['id'] for t in given['tasks']]
    fixed = {t['id']: t['first_step'] for t in given['tasks'] if t.get('first_step')}
    accepted, problems, state = {}, [], {'calls': 0}   # accepted: {task id: {'steps', 'first_submit'}}
    batches = [ids[i:i + STEPS_PER_REQUEST] for i in range(0, len(ids), STEPS_PER_REQUEST)]
    while batches:
        batch = batches.pop(0)
        outcome = _ask_steps(given, batch, fixed, accepted, model, take_call, skip_error, word, state)
        if outcome == 'truncated' and len(batch) > 1:
            half = (len(batch) + 1) // 2
            batches[:0] = [batch[:half], batch[half:]]
        elif outcome == 'truncated':
            problems.append(f'{batch[0]}: steps request failed: truncated')
        else:
            problems += outcome
            if outcome and outcome[0] == 'no call left':
                break
    for t, row in zip(tasks, given['tasks']):
        got = accepted.get(row['id']) or {'steps': [], 'first_submit': ''}
        # A pinned step keeps its first step even when the rest failed: it is the reports' own, already checked.
        first = [{'step': row['first_step'], 'submit': got['first_submit']}] if row.get('first_step') else []
        t['steps'] = first + got['steps']
        t['spending'] = needs_spending(t['steps'])
    return state['calls'], problems


def _ask_steps(given, batch, fixed, accepted, model, take_call, skip_error, word, state):
    """Steps for one batch of tasks, up to three requests; fills `accepted`. Returns the problems left, or
    'truncated' when the first reply ran past the allowance."""
    problems = []
    for attempt in range(3):
        asked = [i for i in batch if i not in accepted]
        if not asked:
            break
        if not take_call():
            return ['no call left']
        request = {**given, 'tasks': [t for t in given['tasks'] if t['id'] in asked],
                   'steps_already_written': [{'task': next(t['action'] for t in given['tasks'] if t['id'] == i),
                                              'steps': ([fixed[i]] if i in fixed else [])
                                              + [s['step'] for s in a['steps']]}
                                             for i, a in accepted.items()]}
        if attempt and problems:
            request['your_previous_answer_had_these_problems'] = problems[:30]
            request['instruction'] = 'Write the steps again for the tasks listed, fixing every problem.'
        state['calls'] += 1
        try:
            response = model(steps_prompt(word), json.dumps(request, ensure_ascii=False), STEPS_SCHEMA,
                             'transformation_steps')
        except Exception as exc:
            if _truncated(exc):
                return 'truncated' if attempt == 0 else problems
            if skip_error is None or not skip_error(exc):
                raise
            return [f'steps request failed: {type(exc).__name__}']
        passed, problems = validate_steps(given, response, asked,
                                          {i: [s['step'] for s in a['steps']] for i, a in accepted.items()})
        accepted.update(passed)
        if not problems:
            break
    return problems


def fallback_task(practice, generic_owner):
    """A practice's plain task when no written one passed, specific to the practice, never generic advice: an
    instruction made from its standard ("Make sure a committee or body has authority over digital or AI decisions."),
    its "Complete when" line beside it, owned by the pillar's generic role, marked suggested. Not its short label,
    which is a table heading ("Who the resources serve") and can read as a fragment on its own (2 Dec 2026)."""
    from .presentation import instruction
    return {'stage': practice['stage'], 'practice_ids': [practice['id']],
            'action': instruction([practice.get('looked_for') or practice['label']]),
            'how': '', 'builds_on': '', 'kind': '', 'scope': '',
            'owner': {'name': generic_owner, 'suggested': True, 'source': None}, 'written': False}


def step_task(pillar):
    """The pillar's recommended next step as its first task, word for word, when it has been written."""
    step = pillar.get('step') or {}
    text = step.get('text')
    if not text:
        return None
    stages = [p['stage'] for p in pillar['practices'] if p['id'] in step['practice_ids']]
    owner = text.get('owner') or {}
    return {'stage': min(stages, key=STAGES.index), 'practice_ids': list(step['practice_ids']),
            'action': text.get('action') or '', 'how': text.get('first_step') or '',
            'builds_on': text.get('builds_on') or '',
            # The next step's own kind: "name" (it exists; confirm and document it) is the plan's check_first.
            'kind': {'name': 'check_first', 'extend': 'extend', 'start': 'start'}.get(text.get('kind') or '', ''),
            'scope': '',
            'owner': {'name': owner.get('name') or '', 'suggested': bool(owner.get('suggested')),
                      'source': owner.get('source')},
            'written': True, 'recommended': True}


def write_pillar(pillar, target, model, take_call, skip_error=None):
    """{'aims', 'tasks', 'fallbacks', 'problems', 'calls'} for one pillar. model: None writes no text (every task on
    its fallback), as when writing is switched off."""
    from .next_steps import GENERIC_OWNERS
    generic = GENERIC_OWNERS.get(pillar['code'], 'the office responsible for this area')
    pinned = step_task(pillar)
    pinned_ids = set(pinned['practice_ids']) if pinned else set()
    to_write = [p for p in pillar['practices'] if p['id'] not in pinned_ids]
    result = {'aims': {}, 'tasks': [pinned] if pinned else [], 'fallbacks': [], 'problems': [], 'calls': 0}
    if not pillar['practices']:
        return result
    written, problems, given, word = [], [], None, 'institution'
    if model is not None:
        from .explanations import institution_word
        given, back = pillar_packet(pillar, target, to_write)
        college = given.get('college') or {}
        word = institution_word({'institution_type': college.get('type') or '', 'name': college.get('name') or ''})
    if to_write and model is not None:
        state = {'calls': 0}
        aims, written, problems = _write_tasks(given, back, model, take_call, skip_error, word, state,
                                               whole=len(to_write) <= WHOLE_PILLAR)
        result['calls'] += state['calls']
        result['aims'] = aims
    result['problems'] = problems if model is not None else []
    done = {cid for t in written for cid in t['practice_ids']}
    result['tasks'] += written
    for practice in to_write:
        if practice['id'] not in done:
            result['tasks'].append(fallback_task(practice, generic))
            result['fallbacks'].append(practice['id'])
    # Within each stage: the recommended step first, then written tasks in the order the model gave, then plain ones.
    result['tasks'].sort(key=lambda t: (STAGES.index(t['stage']), not t.get('recommended'), not t['written']))
    # The suggested implementation of every task, plain ones included: a second request (and up to two more).
    if model is not None and result['tasks']:
        calls, step_problems = write_steps(given, result['tasks'], {p['id']: p for p in pillar['practices']}, model,
                                           take_call, skip_error, word)
        result['calls'] += calls
        result['problems'] += [f'steps: {p}' for p in step_problems]
    else:
        for task in result['tasks']:
            task.setdefault('steps', [])
            task.setdefault('spending', False)
    return result


def _truncated(exc):
    from apps.extraction.exceptions import AIOutputTruncated
    return isinstance(exc, AIOutputTruncated)


def _part(given, phases):
    """The packet for some of a pillar's practices: [(phase name, [practice rows])]."""
    return {**given, 'phases': [{**ph, 'practices': rows} for ph, rows in phases]}


def _write_tasks(given, back, model, take_call, skip_error, word, state, whole=True):
    """(aims, tasks, problems) for a pillar packet. whole: one request for the packet; otherwise, or when a reply is
    truncated, one per phase, and a phase that still truncates in halves (its aim from the first half that writes
    one). Every passing task and aim is kept (fail small)."""
    if whole:
        outcome = _ask_tasks(given, back, model, take_call, skip_error, word, state)
        if outcome != 'truncated':
            return outcome
    phases = [ph for ph in given['phases'] if ph['practices']]
    if len(phases) > 1:
        pieces = [_part(given, [(ph, ph['practices'])]) for ph in phases]
    elif phases and len(phases[0]['practices']) > 1:
        rows = phases[0]['practices']
        half = (len(rows) + 1) // 2
        pieces = [_part(given, [(phases[0], rows[:half])]), _part(given, [(phases[0], rows[half:])])]
    else:   # one practice that still does not fit: its plain task
        return {}, [], ['request failed: truncated']
    aims, tasks, problems = {}, [], []
    for piece in pieces:
        a, t, p = _write_tasks(piece, back, model, take_call, skip_error, word, state)
        for stage, text in a.items():
            aims.setdefault(stage, text)
        tasks += t
        problems += p
    return aims, tasks, problems


def _ask_tasks(given, back, model, take_call, skip_error, word, state):
    """(aims, tasks, problems) from up to three requests for one packet, or 'truncated' when a reply ran past the
    allowance (repeating an identical request is no repair: the caller splits it)."""
    content, response, best, problems = json.dumps(given, ensure_ascii=False), None, None, []
    phases = [ph['phase'] for ph in given['phases']]
    practice_ids = [r['id'] for ph in given['phases'] for r in ph['practices']]
    for attempt in range(3):
        if not take_call():
            problems = problems or ['no call left']
            break
        if attempt and problems:
            content = json.dumps({**given, 'your_previous_answer': response if attempt == 2 else None,
                                  'your_previous_answer_had_these_problems': problems[:30],
                                  'instruction': 'Write the whole answer again, fixing every problem.'
                                  if attempt == 1 else
                                  'Change only what these problems name; keep everything else as it was.'},
                                 ensure_ascii=False)
        state['calls'] += 1
        try:
            response = model(prompt(word), content, schema(practice_ids, [p['id'] for p in given['passages']],
                                                           phases), 'transformation_plan')
        except Exception as exc:
            if _truncated(exc) and best is None:
                return 'truncated'
            if _truncated(exc):   # a retry ran long: keep what passed before
                break
            if skip_error is None or not skip_error(exc):
                raise
            problems = [f'request failed: {type(exc).__name__}']
            break
        aims, tasks, problems = validate(given, back, response)
        # Keep the attempt that passed the most (fail small): its passing tasks and aims stay.
        if best is None or len(tasks) + len(aims) >= len(best[1]) + len(best[0]):
            best = (aims, tasks)
        if not problems:
            break
    aims, tasks = best if best is not None else ({}, [])
    return aims, tasks, problems


def write(target, model, *, max_calls=MAX_CALLS, skip_error=None, concurrency=1):
    """{'version', 'run_id', 'event_id', 'pillars': {code: {...}}, 'fallbacks': [ids], 'errors': {code: [...]},
    'calls': n}. One request per pillar with open practices, up to two more only to fix the first."""
    import threading
    out = {'version': VERSION, 'run_id': target['run_id'], 'event_id': target['event_id'], 'pillars': {},
           'fallbacks': [], 'errors': {}, 'calls': 0}
    lock, taken = threading.Lock(), [0]

    def take_call():
        with lock:
            if max_calls is not None and taken[0] >= max_calls:
                return False
            taken[0] += 1
            return True

    pillars = target['selection']
    share = max(1, (max_calls or MAX_CALLS) // max(1, len([p for p in pillars if p['practices']])))

    def pillar_calls():
        """A pillar's own allowance within the overall cap (3 Dec 2026, run 4: pillars 1 to 7 used the 90 calls and
        pillars 8 and 9 got almost no steps)."""
        mine = [0]

        def take():
            if mine[0] >= share or not take_call():
                return False
            mine[0] += 1
            return True
        return take

    if concurrency <= 1 or model is None:
        results = [write_pillar(p, target, model, pillar_calls(), skip_error) for p in pillars]
    else:
        import contextvars
        from concurrent.futures import ThreadPoolExecutor
        from django.db import connections

        def run_in_thread(p):
            try:
                return write_pillar(p, target, model, pillar_calls(), skip_error)
            finally:
                connections.close_all()
        executor = ThreadPoolExecutor(max_workers=concurrency, thread_name_prefix='capability-plan')
        try:
            futures = [executor.submit(contextvars.copy_context().run, run_in_thread, p) for p in pillars]
            results = [f.result() for f in futures]
        except BaseException:
            executor.shutdown(wait=False, cancel_futures=True)
            raise
        executor.shutdown(wait=True)
    for pillar, result in zip(pillars, results):
        out['pillars'][pillar['code']] = {k: result[k] for k in ('aims', 'tasks', 'fallbacks')}
        out['fallbacks'] += result['fallbacks']
        out['calls'] += result['calls']
        if result['problems']:
            out['errors'][pillar['code']] = result['problems']
    return out


# ------------------------------------------------------------------ targets and storage

def _completed_event(run):
    return run.events.filter(state='completed', payload__result__isnull=False).last()


def build_target(run):
    """What the writer reads for a completed run, from its stored record only: the next steps' target (passages,
    college, records) plus the selection."""
    from .next_steps import build_target as steps_target, stored as stored_steps
    target = steps_target(run)
    rubric = (run.inputs or {}).get('rubric')
    if not rubric:
        raise ValueError(f'Run {run.pk} has no frozen rubric.')
    _, steps = stored_steps(run.pk, target['event_id'])
    target['selection'] = selection(rubric, target['records'], steps, target['actions'])
    target['final'] = bool((run.inputs or {}).get('second_layer'))   # a final result (after the follow-ups)
    return target


def target_from_export(export):
    """The writer's target from a report's JSON export (`file=json`, staff only): to try the plan's wording on a real
    run away from its database (management command capability_transformation_plan --export)."""
    from .next_steps import target_from_export as steps_target
    target = steps_target(export)
    rubric = export.get('rubric')
    if not rubric:
        from .engine import release
        rubric = release()
    target['selection'] = selection(rubric, target['records'], export.get('next_steps'), target['actions'])
    target['final'] = (export.get('assessment_stage') or {}).get('stage') == 'final'
    return target


def stored(run_id, event_id=None):
    """(row, payload) of the newest plan of this version written for the run's completed event, or (None, None)."""
    from apps.scoring.models import CapabilityRun, CapabilityTransformationPlan
    if event_id is None:
        run = CapabilityRun.objects.filter(pk=run_id).first()
        event = _completed_event(run) if run else None
        if event is None:
            return None, None
        event_id = event.pk
    row = (CapabilityTransformationPlan.objects.filter(run_id=run_id, event_id=event_id, version=VERSION)
           .order_by('-created_at').first())
    return (row, row.payload) if row else (None, None)


def _skeleton_inputs(run_id):
    """(rubric, records, result, actions, steps payload, event id) of a completed run, from its display copy."""
    from .next_steps import stored as stored_steps
    from .run_view import ensure, inputs_part
    view = ensure(run_id)
    if not view.assessment:
        return None
    rubric = (inputs_part(run_id, 'rubric') or {}).get('rubric')
    if not rubric:
        return None
    records = {r['condition_id']: r for r in view.assessment['records']}
    _, steps = stored_steps(run_id, view.event_id)
    # Only a written step is pinned as a pillar's first task, so the written steps' own keys say which practices.
    return rubric, records, view.assessment['result'], _chosen_actions(steps), steps, view.event_id


def _chosen_actions(steps):
    """The chosen steps' practices from the stored next steps' keys ("code:id+id"), when the steps were written."""
    out = []
    for key in (steps or {}).get('chosen') or []:
        code, _, ids = key.partition(':')
        out.append({'code': code, 'area_code': code.rsplit('.', 1)[0],
                    'conditions': [{'id': i} for i in ids.split('+') if i]})
    return out


def view(run_id, pace_name, payload=None):
    """One duration's plan as the screens show it: phases with months, the projection, and each pillar (1 to 9) with
    its aims and tasks for the duration's stages, each task with the practices it completes. payload: the written plan
    (stored()), or None for the outline the code alone can give (practices as plain tasks, no aims)."""
    found = _skeleton_inputs(str(run_id))
    if found is None:
        return None
    rubric, records, result, actions, steps, _ = found
    from .next_steps import credit_of
    stands = standing(rubric, {cid: credit_of(r) for cid, r in records.items()})
    name, label, months, phases = pace(pace_name)
    stages = [s for s, _, _ in phases]
    from .next_steps import GENERIC_OWNERS
    pillars = []
    for pillar in selection(rubric, records, steps, actions):
        written = ((payload or {}).get('pillars') or {}).get(pillar['code'])
        if written is None:
            generic = GENERIC_OWNERS.get(pillar['code'], 'the office responsible for this area')
            pinned = step_task(pillar)
            pinned_ids = set(pinned['practice_ids']) if pinned else set()
            tasks = ([pinned] if pinned else []) + [fallback_task(p, generic) for p in pillar['practices']
                                                     if p['id'] not in pinned_ids]
            tasks.sort(key=lambda t: (STAGES.index(t['stage']), not t.get('recommended')))
            aims = {}
        else:
            tasks, aims = written['tasks'], written.get('aims') or {}
        practices = {p['id']: p for p in pillar['practices']}
        window = {s: (a, b) for s, a, b in phases}
        rows = []
        for task in tasks:
            if task['stage'] not in window:
                continue
            first, last = window[task['stage']]
            rows.append({**task, 'months': [first, last], 'phase': PHASE_NAMES[task['stage']],
                         'practices': [{k: practices[c][k] for k in ('id', 'label', 'looked_for', 'done_when', 'status',
                                                                      'topic')}
                                       for c in task['practice_ids'] if c in practices]})
        aim_rows = [{'stage': s, 'phase': PHASE_NAMES[s], 'text': aims[s]} for s in stages if aims.get(s)]
        spell_out_pillar(aim_rows, rows)
        add_order(rows)
        pillars.append({'code': pillar['code'], 'number': pillar['number'], 'name': pillar['name'],
                        'dimensions': stands.get(pillar['code'], []),
                        'aims': aim_rows, 'tasks': rows, 'open': len(pillar['practices']),
                        'beyond': sum(1 for p in pillar['practices'] if p['stage'] not in window)})
    return {'pace': name, 'label': label, **{k: v for k, v in TIME_SCALES[name].items() if k != 'name'}, 'months': months, 'scope': SCOPE[name],
            'phases': [{'stage': s, 'name': PHASE_NAMES[s], 'from': a, 'to': b} for s, a, b in phases],
            'projection': projection_view(result, records, stages),
            'written': payload is not None, 'pillars': pillars,
            'counts': {'tasks': sum(len(p['tasks']) for p in pillars),
                       'practices': sum(len(t['practices']) for p in pillars for t in p['tasks'])}}


def add_order(tasks):
    """Each task's 'after': the earlier-stage tasks of the same dimensions, by title (Harsha, 2 Dec: what each goal
    depends on). Decided by the rubric's stage order, never the model: putting a practice into use comes after its
    foundations, measuring results after both."""
    for task in tasks:
        mine = {cid.rsplit('.', 1)[0] for cid in task.get('practice_ids') or []}
        rank = STAGES.index(task['stage']) if task.get('stage') in STAGES else 0
        task['after'] = [t['action'] for t in tasks if t is not task and t.get('stage') in STAGES
                         and STAGES.index(t['stage']) < rank
                         and mine & {cid.rsplit('.', 1)[0] for cid in t.get('practice_ids') or []}]
    return tasks


def spell_out_pillar(aims, tasks):
    """Abbreviations spelled out where first used in a pillar's plan, read in order (the house style; grounding.
    spell_out, as the reports do for each pillar's block). A repair in code, never a reason to reject text."""
    from .grounding import spell_out
    slots = [(a, 'text') for a in aims]
    for t in tasks:
        t['owner'] = dict(t.get('owner') or {})
        # Copies, so the stored plan is never changed; a step is {'step', 'submit'} (older plans: a string).
        t['steps'] = [dict(s) if isinstance(s, dict) else s for s in t.get('steps') or []]
        slots += [(t, 'action'), (t, 'how'), (t, 'scope'), (t, 'builds_on'), (t['owner'], 'name')]
        for i, s in enumerate(t['steps']):
            slots += [(s, 'step'), (s, 'submit')] if isinstance(s, dict) else [(t['steps'], i)]
    slots = [(h, k) for h, k in slots if isinstance(h[k] if isinstance(h, list) else h.get(k), str) and h[k]]
    for (holder, key), text in zip(slots, spell_out([h[k] for h, k in slots])):
        holder[key] = text
    from .presentation import follows
    for t in tasks:
        t['builds_on'] = follows(t.get('builds_on'))   # "Builds on the IQAC's ...", never "Builds on The ..."


def durations(run_id):
    """The three buttons: label, what each covers and its projection, from the code alone (no written plan needed)."""
    found = _skeleton_inputs(str(run_id))
    if found is None:
        return []
    rubric, records, result, *_ = found
    out = []
    for name, label, months, phases in PACES:
        stages = {s for s, _, _ in phases}
        out.append({'pace': name, 'label': label, **{k: v for k, v in TIME_SCALES[name].items() if k != 'name'}, 'months': months, 'scope': SCOPE[name],
                    'practices': sum(1 for i in rubric['indicators'] for c in i['conditions']
                                     if stage_of(c['id']) in stages
                                     and _credit(records.get(c['id'])) < 1),
                    'projection': projection_view(result, records, stages)})
    return out


def _credit(record):
    from .next_steps import credit_of
    return credit_of(record)
