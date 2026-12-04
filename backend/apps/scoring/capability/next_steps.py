"""Next steps written for the college (issue 61): less generic than the rubric's own sentences.

What the code decides, never the model:
- which actions, their order and their points (presentation.choose_actions: one in every area, the basics first,
  weakest area first; the first three are "Where to start");
- each requirement's label: at Stage 1 "Partly in place" (some credit) or "Not found in your documents"; in the final
  result also "Not started" where the college answered "Not yet in place" (a supported answer has already moved the
  credit, so it shows as partly in place or done);
- the "done when" line (done_when_v2.json: one rewrite per requirement in the reports' register, checked against it);
- the points at stake.

What the model writes, for actions already chosen (one call per action, through the scoring-model switch):
the action in the college's own terms; what they already have, citing the passages; related things they have, cited
as related and never as evidence of the practice; what we did not find; a first step; and the office or body that
should own it, named in the college's own passages, or a generic role marked "suggested".

Passages come only from the run's saved record: the credited citations and the packets in its traces (what the judge
saw), for every key indicator, ranked by closeness to the gap in the records' own words (builds_on_v1.json), so a step
can build on something the college has that earned no credit anywhere. Never a fresh search. The model also says how
the step starts: extend something the college has, name an owner or record for it, or start it. Every claim is checked against those passages; anything that fails twice falls back to the
plain checklist (fallback()), which is also what every run without written steps shows.
"""
import hashlib
import json
import logging
import re
from functools import lru_cache
from pathlib import Path

from . import glossary
from .house_style import abstraction_problems, vocabulary_problems
from .explanations import MACHINERY, NUMBER, NUMBER_WORDS, PERCENT, WIDENING, _norm, _spans

logger = logging.getLogger(__name__)
VERSION = 'next-steps-0.9'   # 0.9 (4 Dec 2026, walkthrough audit): an action that reads alone, names the thing in full and matches its done-when line (Overview-7); the verb that fits and a lead other than the IQAC by default, the appointing body for a step that creates an office (Overview-8, Q12); no caution on each starting point (Results-5). 0.8 (3 Dec 2026): in place / partly in place / not found, never "evidenced"; builds_on names the thing itself (no section numbers, no document headings) and follows "This builds on". 0.7 (2 Dec 2026): written from each practice's label and standard (the house style's reader-facing wording), the rubric's sentence and parts marked as the assessors' language; the assessors' abstractions ("the higher body") rejected in what the step recommends. 0.6 (1 Dec 2026): the writer may spell out an abbreviation the documents leave short (initials must match). 0.5 (1 Dec 2026): fail small (three attempts, failed parts left out), abbreviations paired in the names check, house style on hedging
DONE_WHEN_FILE = Path(__file__).with_name('done_when_v2.json')   # 1 Dec 2026: the management register; not shown since 3 Dec
BUILDS_ON_FILE = Path(__file__).with_name('builds_on_v1.json')
KINDS = ('extend', 'name', 'start')

PARTLY, NOT_FOUND, NOT_STARTED = (glossary.status('partly'), glossary.status('missing_long'),   # glossary_v1.json
                                   glossary.status('not_started'))

# The owner when no office named in the college's own passages fits: a generic role, always marked "suggested".
# Generic on purpose: no accreditation body's name (Siddharth, 24 Nov).
GENERIC_OWNERS = {
    'AIQIF-C1': 'the leadership team responsible for institutional planning',
    'AIQIF-C2': 'the office responsible for data protection and responsible use of technology',
    'AIQIF-C3': 'the body responsible for approving curricula',
    'AIQIF-C4': 'the office responsible for faculty development',
    'AIQIF-C5': 'the office responsible for student learning and careers',
    'AIQIF-C6': 'the office responsible for IT and data',
    'AIQIF-C7': 'the office responsible for research and innovation',
    'AIQIF-C8': 'the people responsible for the services and partnerships concerned',
    'AIQIF-C9': 'the office responsible for quality assurance',
}
# Lower-case words only (no names), apart from "IT" and "AI": the product's own generic role for technology and data
# is "the office responsible for IT and data", which a model copying it must be able to use.
SUGGESTED_ROLE = re.compile(r'^the (?:office|body|team|committee|department|leadership team|people|person|unit) '
                            r'responsible for (?:[a-z ,\-]|\bIT\b|\bAI\b)+$')
# An initial and a name ("K. Rao"), never a degree ("B.Tech", "M.Sc", "Ph.D"): colleges name their programmes so.
DEGREES = r'(?:Tech|Sc|Com|Ed|Pharm|Phil|Arch|Des|Voc|Lib|Lit|Litt|Plan|Optom|Physio|Mus|Ba|Ca|Ba|El|Ec|Des|Hm|Ft|Ag|Fsc|Vsc)'
PERSON = re.compile(r'\b(?:Dr|Prof|Mr|Mrs|Ms|Miss|Shri|Smt|Sri|Thiru|Tmt|Selvi)\b\.?\s*[A-Z]|'
                    r'\b[A-Z]\.\s?(?!' + DEGREES + r'\b)[A-Z][a-z]')
ABSENCE = re.compile(r"\bthere (?:is|are) no\b|\bdoes not exist\b|\bno evidence of\b|\b(?:lacks?|lacking|absent|absence)\b",
                     re.I)
#: An action opens with a verb (house style). "name" steps open with "Confirm and document" or "Document": Vijay found
#: "Name" confusing (30 Nov 2026).
ACTION_VERBS = frozenset('''Add Adopt Agree Align Apply Appoint Approve Assess Assign Brief Build Collect Compile Conduct Confirm Create Define
Designate Develop Document Embed Establish Extend Formalise Hold Include Integrate Introduce Issue Keep Link List Map
Measure Name Pilot Prepare Publish Record Review Run Schedule Set Share Start Track Train Update Use Write'''.split())
CONFIRM = re.compile(r'^(?:Confirm and document|Document)\b')
#: A caution on each item a weak pillar's card lists (Results-5, walkthrough audit of 4 Dec 2026: "a starting point for
#: AI guidance, not guidance on AI itself" four times on pillar 2). The card's verdict says it once.
CAUTION = re.compile(r'\bstarting[- ]points?\b|\bnot (?:yet )?(?:an? )?(?:AI|guidance on AI)\b|\bnot guidance\b', re.I)
#: Since 4 Dec 2026 "indicator" and "requirement" are the reader's words again (pillars, indicators, requirements), so
#: they are no longer refused.
INTERNAL = re.compile(r'\b(?:credit(?:ed)?|rubric|passage|P\d+)\b', re.I)
#: Internal words a college's own documents also use ("credit course", "Choice Based Credit System", "programme
#: requirements"): allowed when the passages themselves use the word, refused otherwise.
COLLEGE_WORDS = {'credit', 'credits'}
NOT_FOUND_WORDS = re.compile(r'\b(?:not evidenced|did not find|not found|not yet in place|have not yet|not started|'
                             r'do(?:es)? not (?:yet )?show|not (?:yet )?(?:on record|written down))\b', re.I)
COMMON_CAPITALS = {'AI', 'I', 'We', 'You', 'Your', 'Our', 'This', 'That', 'These', 'Those', 'The', 'A', 'An', 'It',
                   'Set', 'Start', 'Ask', 'Use', 'Make', 'Add', 'Keep', 'Record', 'Write', 'Name', 'Agree', 'Review',
                   'Not', 'Confirm', 'Document', 'Establish', 'Extend', 'Integrate', 'Formalise', 'Designate', 'Define',
                   'Introduce', 'Adopt', 'Assign', 'Appoint'} | ACTION_VERBS
#: Words a college capitalises for its own bodies ("the Department", "the Committee"); they name no particular one, so
#: they need not appear in the passages (run 4's "Department", 1 Dec 2026).
GENERIC_CAPITALS = {'Department', 'Departments', 'Committee', 'Committees', 'Board', 'Office', 'Cell', 'Centre', 'Center',
                    'Unit', 'School', 'Faculty', 'Principal', 'Registrar', 'Dean', 'Head', 'Heads', 'Library', 'Council'}
#: The step's fields that recommend; the others state what the documents show.
RECOMMENDING = ('action', 'first_step')
MAX_FIELD_CHARS = 420
ACTION_WORDS = 20        # the step's title: the v5 reports print it on page 1 and in the work list
MAX_ITEMS = 3
PASSAGE_CHARS = 1500      # one passage as the model sees it (starting value)
PACKET_PASSAGES = 6       # from the indicator's own packet, beyond the cited ones, closest first (starting value)
PACKET_CHARS = 14000      # all passages of one action together (starting value)
RELATED = 6               # from everything else the assessment read, closest to the gap first (starting value)
MIN_CLOSENESS = 0.35      # a passage below this share of the closest passage's closeness is left out (starting value)


# ------------------------------------------------------------------ the checklist (no model)

@lru_cache(maxsize=1)
def _done_when_file():
    return json.loads(DONE_WHEN_FILE.read_text())['conditions']


@lru_cache(maxsize=1)
def _builds_on_file():
    return json.loads(BUILDS_ON_FILE.read_text())['indicators']


def builds_on(code):
    """What a college may already have that a step in this key indicator can build on, in its records' words."""
    return _builds_on_file().get(code, [])


def sentence_hash(text):
    return hashlib.sha256((text or '').encode()).hexdigest()[:16]


def done_when(condition):
    """When a practice ({'id', 'text'}) counts as done: its one standard sentence (practice_labels_v1.json
    "looked_for", 3 Dec 2026), the same sentence the screens and reports print as "Standard", so a reader meets one
    wording for each practice. First letter in lower case, to follow "Done when" or "The step is complete when";
    an acronym keeps its capitals. The rubric's own sentence where a practice has no standard yet. (done_when_v2.json,
    the management-register lines, is no longer shown: kept for reference.)"""
    from .presentation import practice_label
    text = re.sub(r'\s+', ' ', practice_label(condition['id'], str(condition.get('text') or ''))[1]).strip()
    # "A person ..." -> "a person ...", but "AI ..." and other acronyms keep their capitals.
    return text[0].lower() + text[1:] if text and not re.match(r'[A-Z]{2}', text) else text


def credit_of(record):
    if record is None:
        return 0.0
    if record.get('credit') is not None:
        return float(record['credit'])
    return 1.0 if record.get('state') == 'met' else 0.0


def label(condition_id, credit, not_started=frozenset()):
    """The label shown beside a requirement not yet done, from the code: never the model's guess."""
    if credit >= 1:
        return None
    if credit > 0:
        return PARTLY
    return NOT_STARTED if condition_id in not_started else NOT_FOUND


def not_started(run):
    """For a final result: the requirements the college answered "Not yet in place" for (the newest answer to each
    question). Empty at Stage 1, where no answer is used. The follow-up stage is closed once a final result exists,
    so these answers no longer change."""
    second = (run.inputs or {}).get('second_layer')
    return not_started_for((second or {}).get('provisional_run_id'))


def not_started_for(provisional):
    """not_started() from the provisional run's id (the final run's display copy holds it)."""
    from apps.scoring.models import DepthResponse
    if not provisional:
        return frozenset()
    newest = {}   # question id -> (choice, condition ids) of its newest answer with a choice
    for qid, choice, ids in (DepthResponse.objects.filter(question__run_ref=str(provisional), parent__isnull=True)
                             .exclude(choice='').order_by('created_at', 'pk')
                             .values_list('question_id', 'choice', 'question__condition_ids')):
        newest[qid] = (choice, ids or [])
    out = set()
    for choice, ids in newest.values():
        if choice == DepthResponse.Choice.NOT_YET:
            out.update(ids)
    return frozenset(out)


def action_key(action):
    return f"{action['code']}:{'+'.join(c['id'] for c in action['conditions'])}"


def checklist(result, records, not_started_ids=frozenset()):
    """{area code: [{'id', 'stage', 'label', 'done_when'}]}: every requirement not yet done, foundations first, then
    partly in place before not found. The detailed report's full checklist, and the rest of the Actions page."""
    from .presentation import STAGE_ORDER, STAGE_WORDS
    out = {}
    for indicator in result['indicators']:
        area = indicator.get('pillar') or indicator['code'].rsplit('.', 1)[0]
        for condition in indicator['conditions']:
            credit = credit_of(records.get(condition['id']))
            tag = label(condition['id'], credit, not_started_ids)
            if tag is None:
                continue
            stage_letter = condition['id'].rsplit('.', 1)[-1][:1]
            out.setdefault(area, []).append({'id': condition['id'], 'indicator': indicator['code'],
                                             'stage': STAGE_WORDS.get(stage_letter, ''),
                                             'order': STAGE_ORDER.get(stage_letter, 3), 'partly': credit > 0,
                                             'label': tag, 'done_when': done_when(condition)})
    for items in out.values():
        items.sort(key=lambda x: (x['order'], not x['partly']))
        for item in items:
            del item['order'], item['partly']
    return out


def _page_label(pages, source_id):
    return pages.get(str(source_id), '')


def fallback(action, records, pages, not_started_ids=frozenset()):
    """An action as the plain checklist shows it: no model text. What we found is the best credited quotation, if any."""
    from .presentation import _best_cite, _quote
    requirements, found = [], []
    for c in action['conditions']:
        record = records.get(c['id'])
        credit = credit_of(record)
        requirements.append({'id': c['id'], 'label': label(c['id'], credit, not_started_ids),
                             'done_when': done_when(c)})
        if credit > 0:
            cites = (record or {}).get('citations') or [x for p in (record or {}).get('parts') or []
                                                        for x in p.get('citations') or []]
            cite = _best_cite(cites, credit)
            if cite:
                found.append({'text': f'“{_quote(cite["quote"], 220)}”',
                              'sources': [_page_label(pages, cite.get('source_id'))]})
    # Built from the results (1 Dec 2026): a step that could not be written still says what it builds on, by the
    # document that evidences part of it, rather than nothing.
    documents = []
    for item in found:
        for source in item['sources']:
            name = re.sub(r',? (?:page|p\.) ?\d+.*$', '', source or '').strip()
            if name and name not in documents:
                documents.append(name)
    builds_on = f"what the {' and the '.join(documents[:2])} already record{'s' if len(documents[:2]) == 1 else ''}" \
        if documents else ''
    return {'key': action_key(action), 'generated': False, 'kind': None, 'builds_on': builds_on, 'action': None,
            'have': found[:MAX_ITEMS],
            'related': [],
            'not_found': _fallback_not_found(requirements), 'first_step': None,
            'owner': {'name': GENERIC_OWNERS.get(action['area_code'], 'the office responsible for this area'),
                      'suggested': True, 'source': None},
            'requirements': requirements}


def _fallback_not_found(requirements):
    labels = {r['label'] for r in requirements}
    if PARTLY in labels:
        return 'Part of this is in place; the documents reviewed do not show the rest.'
    if NOT_FOUND in labels:
        return 'The documents reviewed do not show this.'
    return 'The institution reported that this is not yet in place.'


def finish(actions, records, pages, stored=None, not_started_ids=frozenset()):
    """The actions the screens and reports show: the code's choice, each with its written text where the stored next
    steps have it for exactly this action, else the plain fallback. Labels, done-when lines and points are always
    the code's."""
    written = (stored or {}).get('actions') or {}
    out = []
    for action in actions:
        base = fallback(action, records, pages, not_started_ids)
        text = written.get(base['key'])
        if text:
            base.update({'generated': True, 'kind': text.get('kind'), 'builds_on': text.get('builds_on') or '',
                         'action': text['action'], 'have': text['have'],
                         'related': text['related'], 'not_found': text['not_found'] or None,
                         'first_step': text['first_step'], 'owner': text['owner']})
        out.append({**{k: action[k] for k in ('code', 'title', 'area', 'area_code', 'points', 'step')},
                    'start_here': bool(action.get('start_here')), **base})
    return out


def for_screens(run_id, event_id, assessment, manifest, profile, plan, final, provisional_run_id=None):
    """The next steps the run detail sends to the screens: the same actions and checklist the reports print
    (presentation.build), so the front end shows them instead of working them out itself."""
    from .presentation import build as present
    from .quote_context import for_run as sentences_for
    steps_id, steps = stored(run_id, event_id)
    not_started_ids = not_started_for(provisional_run_id) if final else frozenset()
    view = present({'assessment': assessment, 'source_manifest': manifest, 'profile': profile or {},
                    'deterministic_plan': plan, 'assessment_stage': {'stage': 'final' if final else 'provisional'},
                    'next_steps': steps, 'not_started': sorted(not_started_ids)},
                   sentences_for(run_id, None, event_id))
    from .presentation import for_screens as screens
    return {'version': (steps or {}).get('version'), 'written': view['next_steps_written'], 'actions': view['actions'],
            'checklist': {a['code']: a['missing'] for a in view['areas']}, 'presentation': screens(view)}


def stored(run_id, event_id):
    """(row id, payload) of the newest next steps written for this completed event, or (None, None)."""
    from apps.scoring.models import CapabilityNextSteps
    if event_id is None:
        return None, None
    row = (CapabilityNextSteps.objects.filter(run_id=run_id, event_id=event_id).order_by('-created_at')
           .values('pk', 'payload').first())
    return (row['pk'], row['payload']) if row else (None, None)


# ------------------------------------------------------------------ writing (one model call per action)

TASK = """Your task: one recommended next step for the institution, built only from the passages you are given.

You are given ONE action that has already been chosen, the requirement(s) it is about, and passages from the \
institution's own documents. Each requirement has its "label" and "standard" (what it asks, in the words the reader \
sees), when it counts as done, and its status; and, in the assessors' working language, its "requirement" field and \
"parts". Write from the label, the standard and the done-when line; the "requirement" field and the parts say exactly \
what was assessed and are never copied. Each passage has an id (P1, P2, ...), the document \
and page it comes from, and a role:
- "credited": the assessment found this passage evidences part of this requirement.
- "seen": read for this indicator; it may or may not bear on the requirement.
- "related": from elsewhere in the documents, close to what this step is about (a policy, office, system, programme \
or record nearby). Some were credited for another requirement ("credited_elsewhere": true), some not at all. It may be \
something to build on; it is never evidence that this requirement exists.
- "ai_work": AI work the assessment confirmed the institution already does (a programme, workshop, project, \
partnership), from any pillar. A step about "an AI initiative" or "an AI activity" can attach to one of these.
Each passage has "close": true when it is a real starting point (credited here, AI work the institution does, or \
something of the same kind as this requirement). A passage with "close": false only shares words with the requirement: \
never build a step on it alone.

"starting_points" says what there is: credited (part of this requirement is in place), like_this (something of the same \
kind exists), ai_work (AI work it could apply to). A good step usually joins two: apply something the institution \
already does (like_this) to AI work it already runs (ai_work). When all three are false, the step is a "start".

Write these fields:
- kind: how the step starts.
  "extend": something the institution already has (a "credited", "seen" or "related" passage) can be extended or \
adapted to this requirement. Prefer this whenever a passage names a real starting point, for example extending a \
plagiarism policy to cover AI use. A starting point does the same job for another subject (a policy that can be \
widened to AI, a committee that can take AI decisions); something that only shares a word with the requirement is not \
one (a staff complaints route is no base for the governing body's decisions on AI). The action opens with the verb that \
fits the work: Extend only when the existing thing itself is widened; otherwise Add, Apply, Integrate, Adopt, Record, \
Review, Write.
  "name": the thing exists, but who is responsible for it, or a record of it, is not documented. The action opens \
with "Confirm and document" or "Document", and says what the document must contain, including the officer in charge \
(Sample College: "Confirm and document the data protection protocol for the student information system, including \
the officer in charge.").
  "start": nothing in the passages is a fair starting point: the step establishes the first simple version that \
would count, not a programme, and says so plainly. The action opens with a verb such as Establish, Introduce or \
Define. have and related are then empty.
- action: one sentence of at most 20 words, opening with a verb, saying what the institution should do in its own \
terms (its own offices, programmes, systems and documents where the passages name them). It is the step's title in \
the report, and many readers see only it: it must make sense alone, as a complete sentence whose every clause has its \
subject ("…, with the method set out before the initiative is measured", not "…, set out before it is measured"). Name \
the thing it changes in full, with the programme, department or office it belongs to, as the passages name it ("the \
machine learning unit in the business analytics syllabus", never "the machine learning unit" alone); and name the \
institution's own records as what they are ("the list of documents the institution compiled for its self-study", \
never "the list of uploaded documents", which a reader takes for a list on a website). The report prints the \
requirement's done-when line under the action: the action must be about the same thing as that line, so the reader \
sees one piece of work. Not a copy of the requirement.
- builds_on: a short noun phrase of at most 15 words naming what the step builds on, which the report prints after \
"This builds on" ("the Plagiarism Policy and the Turnitin and DrillBit checks"). Name the thing itself, as the \
passages name it; never a section, criterion or metric number, and never a document's heading or table title as if \
it were the thing ("the list of documents the institution uploaded for its self-study", not "the list of documents \
uploaded under Criteria 2 (2.4.4)"). Lower case unless it begins with a name. Empty for a "start".
- have: at most three things the institution already has towards THIS requirement, each one sentence citing the \
"credited" passages it rests on in passage_ids. Empty when no passage is "credited".
- related: at most three things the institution has that the step can build on, each citing "seen" or "related" \
passages: one sentence naming the thing as the passages name it and what it covers. The report lists them under "What \
can be built on", and its card says once that they do not yet meet the requirement, so never add that caution to an \
item ("a starting point", "not AI guidance").
- not_found: one sentence on what the documents do not show, beginning "The documents do not show" (or, where \
the institution reported that it is not yet in place, saying so).
- first_step: one concrete first step of at most 35 words, opening with a verb.
- owner: the office responsible for the step. Use an office, body, committee or role that is NAMED in one of the \
passages (kind "named_in_documents", with the passage id and the name copied exactly as written): preferably the one \
that runs the thing the step builds on or changes. Suggest the Internal Quality Assurance Cell only where the passages \
give it this kind of work, not as a default. Where the step is to name or create an office or responsibility, the \
owner is the body that appoints it (the Registrar or the Principal, as the passages name them), never the office that \
does not exist yet. Where no named office fits, use a generic role of the form "the office responsible for ..." (kind \
"suggested_role", passage_id empty). Never name a person.

Further rules:
- No codes, ids, scores or internal words (credit, rubric, passage) in any text.
- Do not decide whether the requirement is in place; the labels and points are given and are not yours to change."""


def prompt(word='institution'):
    from .house_style import REPORT, prompt as build
    return build(REPORT, TASK, word)


SYSTEM_PROMPT = prompt()


def schema(passage_ids):
    ids = {'type': 'array', 'items': {'type': 'string', 'enum': list(passage_ids)}} if passage_ids else \
        {'type': 'array', 'items': {'type': 'string'}}
    item = {'type': 'object', 'additionalProperties': False, 'required': ['text', 'passage_ids'],
            'properties': {'text': {'type': 'string'}, 'passage_ids': ids}}
    return {'type': 'object', 'additionalProperties': False,
            'required': ['kind', 'builds_on', 'action', 'have', 'related', 'not_found', 'first_step', 'owner'],
            'properties': {
                'kind': {'type': 'string', 'enum': list(KINDS)}, 'builds_on': {'type': 'string'},
                'action': {'type': 'string'}, 'have': {'type': 'array', 'items': item},
                'related': {'type': 'array', 'items': item}, 'not_found': {'type': 'string'},
                'first_step': {'type': 'string'},
                'owner': {'type': 'object', 'additionalProperties': False, 'required': ['name', 'kind', 'passage_id'],
                          'properties': {'name': {'type': 'string'},
                                         'kind': {'type': 'string', 'enum': ['named_in_documents', 'suggested_role']},
                                         'passage_id': {'type': 'string'}}}}}


STOP = frozenset(['about', 'across', 'after', 'also', 'among', 'and', 'any', 'been', 'before', 'being', 'between', 'college', 'could', 'each', 'every', 'for', 'from', 'had', 'has', 'have', 'include', 'includes', 'including', 'institution', 'institutional', 'into', 'more', 'most', 'only', 'other', 'ours', 'over', 'shall', 'should', 'some', 'such', 'than', 'that', 'the', 'their', 'them', 'then', 'there', 'these', 'they', 'this', 'those', 'under', 'university', 'upon', 'used', 'using', 'were', 'what', 'when', 'where', 'which', 'while', 'whom', 'whose', 'will', 'with', 'within', 'without', 'would', 'your', 'yours'])


@lru_cache(maxsize=None)
def phrase_rx(phrase):
    """A records' word or phrase as a whole word ("AI" never matches "maintained", "MIS" never "mission")."""
    return re.compile(r'(?<![a-z0-9])' + re.escape(phrase.lower()) + r'(?![a-z0-9])', re.I)


#: A records' word found in more than this share of a college's passages says nothing about closeness for that
#: college ("outcome", "data", "students" in a Self-Study Report): it still ranks, but never makes a passage "close".
COMMON_SHARE = 0.08
AI_WORK = 4               # the college's AI work, as the judge confirmed it, closest first (starting value)


def common_phrases(everything):
    """The records' words too common in this college's own passages to signal closeness."""
    texts = [p['text'] for p in everything]
    n = len(texts)
    if not n:
        return frozenset()
    share = COMMON_SHARE if n >= 100 else 0.25   # a small corpus: only the plainly ubiquitous
    phrases = {ph for words in _builds_on_file().values() for ph in words}
    return frozenset(ph for ph in phrases if sum(1 for t in texts if phrase_rx(ph).search(t)) / n > share)


def ai_work(records, parts):
    """The college's AI activity as the judge confirmed it: quotations behind an artificial-intelligence part that
    was credited in full, on a practice credited at half or more. What an AI step can attach to (a B.Tech in AI, the
    IQAC's AI workshops), whatever area it was found in."""
    out, seen = [], set()
    for cid, record in sorted(records.items()):
        if credit_of(record) < 0.5:
            continue
        spec = {x.get('id'): x for x in (parts.get(cid) or {}).get('parts') or []}
        for part in record.get('parts') or []:
            if not spec.get(part.get('id'), {}).get('ai_gate') or part.get('credited_as') != 'full':
                continue
            for cite in part.get('citations') or []:
                quote = cite.get('quote') or ''
                key = _norm(quote)[:80]
                if len(quote) >= 20 and key not in seen:
                    seen.add(key)
                    out.append({'condition_id': cid, 'source_id': str(cite.get('source_id')), 'quote': quote})
    return out


def _words(text):
    return set(re.findall(r'[a-z]{4,}', (text or '').lower()))


def _terms(text):
    return [w for w in re.findall(r'[a-z0-9]+', (text or '').lower()) if len(w) >= 3 and w not in STOP]


class Closeness:
    """How close a passage is to a gap: BM25 over every passage the assessment read, with the gap described in the
    rubric's words (what is asked, what counts) and, weighted double, in its records' words (builds_on_v1.json). A
    phrase of several words counts only where it appears whole. Search only; never a score."""
    K1, B = 1.2, 0.75

    def __init__(self, texts):
        import math
        self.docs = [_terms(t) for t in texts]
        self.lower = [re.sub(r'\s+', ' ', (t or '').lower()) for t in texts]
        self.length = sum(len(d) for d in self.docs) / max(1, len(self.docs))
        df = {}
        for d in self.docs:
            for w in set(d):
                df[w] = df.get(w, 0) + 1
        n = len(self.docs)
        self.idf = {w: math.log(1 + (n - k + 0.5) / (k + 0.5)) for w, k in df.items()}
        self.tf = [{} for _ in self.docs]
        for d, tf in zip(self.docs, self.tf):
            for w in d:
                tf[w] = tf.get(w, 0) + 1

    def _term(self, i, w):
        f = self.tf[i].get(w, 0)
        if not f:
            return 0.0
        norm = f * (self.K1 + 1) / (f + self.K1 * (1 - self.B + self.B * len(self.docs[i]) / max(1, self.length)))
        return self.idf.get(w, 0.0) * norm

    def score(self, i, asked, phrases):
        """asked: the rubric's words (weight 1). phrases: the records' words (weight 2; several words only whole)."""
        total = sum(self._term(i, w) for w in set(asked))
        for phrase in phrases:
            words = _terms(phrase)
            if not words:
                continue
            if len(words) > 1 and not phrase_rx(phrase).search(self.lower[i]):
                continue
            total += 2 * max(self._term(i, w) for w in words)
        return total


def _excerpt(text, quote=None, limit=PASSAGE_CHARS, near=()):
    text = re.sub(r'\s+', ' ', str(text or '')).strip()
    if len(text) <= limit:
        return text
    start = 0
    at = _norm(text).find(_norm(quote)[:80]) if quote else -1
    if at < 0 and near:
        # The window holding the most of the records' words (Turnitin and DrillBit, not the page's first "policy").
        lowered = text.lower()
        hits = sorted((m.start(), n) for n in near for m in re.finditer(re.escape(n.lower()), lowered))
        best = None
        for pos, _ in hits:
            lo = max(0, pos - limit // 3)
            inside = {n for p2, n in hits if lo <= p2 < lo + limit}
            if best is None or len(inside) > best[0]:
                best = (len(inside), pos)
        at = best[1] if best else -1
    if at >= 0:
        start = max(0, at - limit // 3)
    cut = text[start:start + limit]
    return ('…' if start else '') + cut + '…'


def pool(traces):
    """Every passage the assessment read, once (a page window read for several key indicators is one passage), with
    the key indicators whose packets held it."""
    seen, out = {}, []
    for trace in traces or []:
        for excerpt in trace.get('source_excerpts') or []:
            key = (str(excerpt.get('id')), _norm(excerpt.get('text'))[:300])
            if key in seen:
                out[seen[key]]['indicators'].add(trace.get('indicator'))
                continue
            seen[key] = len(out)
            out.append({'id': str(excerpt.get('id')), 'text': excerpt.get('text') or '',
                        'indicators': {trace.get('indicator')}})
    return out


def packet(action, target):
    """What the model is given for one action: the requirement(s), and passages from the run's saved record only:
    the credited quotations; the closest passages of this key indicator's own packet ("seen"); and the closest
    passages from everything else the assessment read, credited or not ("related"), so a step can build on what the
    college has wherever it was found (a plagiarism policy for responsible-use guidance)."""
    records, pages = target['records'], target['pages']
    code = action['code']
    trace = target['packets'].get(code) or []
    phrases = builds_on(code)
    passages, seen_text = [], set()

    def add(role, source_id, text, quote=None, **extra):
        body = _excerpt(text, quote, near=phrases)
        # The same text filed under several documents (one criterion's attachment uploaded more than once) is one
        # passage.
        key = _norm(body)[:200]
        if not body or key in seen_text or sum(len(p['text']) for p in passages) + len(body) > PACKET_CHARS:
            return False
        seen_text.add(key)
        passages.append({'id': f'P{len(passages) + 1}', 'role': role, 'where': _page_label(pages, source_id),
                         'source_id': str(source_id), 'text': body, **extra})
        return True

    def around(source_id, quote):
        """The excerpt of the judge's packet that holds a quotation, else the quotation itself."""
        for excerpt in trace:
            if str(excerpt.get('id')) == str(source_id) and _norm(quote)[:60] in _norm(excerpt.get('text')):
                return excerpt.get('text')
        return quote

    from .presentation import practice_label
    asks = []
    requirements = []
    for c in action['conditions']:
        record = records.get(c['id']) or {}
        credit = credit_of(record)
        parts = (target['parts'].get(c['id']) or {}).get('parts') or []
        asks += [c['text'], done_when(c)] + [p.get('full') or '' for p in parts]
        # The house style's contract (house_style.PREAMBLE): "label" and "standard" are the reader-facing wording
        # the step is written from; "requirement" and "parts" are the assessors' working language, given so the
        # writer knows exactly what was assessed, never to be copied ("the higher body", "those decisions": run 4,
        # 2 Dec 2026, when the rubric's sentence was given as "what it asks").
        practice, standard = practice_label(c['id'], c.get('text', ''))
        requirements.append({'label': practice, 'standard': standard, 'done_when': 'Done when: ' + done_when(c),
                             'status': label(c['id'], credit, target['not_started']),
                             'requirement': c['text'],
                             'parts': [p.get('full') for p in parts if p.get('full')],
                             'counts_only_as_related': [p.get('related') for p in parts if p.get('related')]})
        cites = record.get('citations') or [x for p in record.get('parts') or [] for x in p.get('citations') or []]
        if credit > 0:
            for cite in cites:
                if cite.get('quote'):
                    add('credited', cite.get('source_id'), around(cite.get('source_id'), cite['quote']), cite['quote'])

    everything = target.get('pool') or pool([{'indicator': code, 'source_excerpts': trace}])
    closeness = target.get('closeness') or Closeness([p['text'] for p in everything])
    asked = _terms(' '.join(asks))
    ranked = sorted(range(len(everything)), key=lambda i: (-closeness.score(i, asked, phrases), i))
    # Credited elsewhere: the requirements credited at half or more, by their source pages.
    credited_pages = {str(x.get('source_id')) for cid, r in records.items() if credit_of(r) >= 0.5
                      for x in (r.get('citations') or [y for p in r.get('parts') or [] for y in p.get('citations') or []])}
    common = target.get('common') or frozenset()

    def close(text):
        """Names something like this practice: a records' word of this key indicator, not one common everywhere."""
        return any(phrase_rx(ph).search(text or '') for ph in phrases if ph not in common)
    for passage in passages:   # the credited ones so far
        passage['close'] = True
    # Short quotations, so they go in before the longer passages fill the packet.
    # The college's AI work this step could apply to: same area first, then the closest to the step.
    work = [w for w in target.get('ai_work') or [] if not w['condition_id'].startswith(code + '.')]
    if work:
        scorer = Closeness([w['quote'] for w in work])
        work = [w for _, w in sorted(enumerate(work), key=lambda x: (
            not x[1]['condition_id'].startswith(action['area_code'] + '.'), -scorer.score(x[0], asked, phrases), x[0]))]
    taken = 0
    for w in work:
        if taken >= AI_WORK:
            break
        taken += add('ai_work', w['source_id'], w['quote'], close=True)
    own = [i for i in ranked if code in everything[i]['indicators']]
    other = [i for i in ranked if code not in everything[i]['indicators']]
    # Passages far weaker than the closest one are noise, not something to build on.
    floor = MIN_CLOSENESS * (closeness.score(ranked[0], asked, phrases) if ranked else 0)
    taken = 0
    for i in own:
        if taken >= PACKET_PASSAGES or closeness.score(i, asked, phrases) <= max(0.0, floor):
            break
        taken += add('seen', everything[i]['id'], everything[i]['text'], close=close(everything[i]['text']))
    taken = 0
    for i in other:
        if taken >= RELATED or closeness.score(i, asked, phrases) <= max(0.0, floor):
            break
        taken += add('related', everything[i]['id'], everything[i]['text'],
                     credited_elsewhere=everything[i]['id'] in credited_pages, close=close(everything[i]['text']))
    basis = {'credited': any(p['role'] == 'credited' for p in passages),
             'like_this': any(p['close'] for p in passages if p['role'] in ('seen', 'related')),
             'ai_work': any(p['role'] == 'ai_work' for p in passages)}
    return {'college': target['college'], 'area': action['area'], 'topic': action['title'], 'stage': action['step'],
            'requirements': requirements, 'passages': passages, 'starting_points': basis}


def _clean(value):
    return re.sub(r'\s+', ' ', str(value or '')).strip()


def check_context(college, headings, passages, given_lines):
    """What every written field is checked against (field_problems): the college's name, the headings it writes
    under, the passages it was given (with where each comes from) and the lines it was given (what is asked, when it
    is done). Shared by the next steps and the transformation plan (transformation_plan.py)."""
    from .grounding import extended
    joined = ' '.join([college.get('name') or ''] + list(headings)
                      + [p['text'] + ' ' + p['where'] for p in passages] + list(given_lines))
    return {'everything': _norm(joined),
            'passage_words': set(re.findall(r'[a-z]+', _norm(' '.join(p['text'] for p in passages)))),
            # The institution's own words only (not the lines it was given): a framework placeholder ("the higher
            # body") passes only where the college's documents use it.
            'passage_text': _norm(' '.join(p['text'] for p in passages)),
            # For the names check: the same text with abbreviations and their full names paired (grounding.py,
            # 1 Dec 2026), so "Internal Quality Assurance Cell" passes where the passages say "IQAC".
            'names_base': extended(joined),
            'allowed_numbers': set(NUMBER.findall(' '.join([p['text'] + ' ' + p['where'] for p in passages]
                                                           + [json.dumps(college)])))}


def field_problems(where, value, ctx, recommending=False):
    """The checks every written field passes: length, plain words, no percentages or unshown absence, the house
    style, no person, numbers and names only from what was given. recommending: a field that says what to do (a
    generic body or "AI-based" may be named there), not what exists."""
    from .grounding import own_expansions
    everything, passage_words = ctx['everything'], ctx['passage_words']
    names_base, allowed_numbers = ctx['names_base'], ctx['allowed_numbers']
    problems = []
    if len(value) > MAX_FIELD_CHARS:
        problems.append(f'{where}: too long.')
    internal = [m.group(0).lower() for m in INTERNAL.finditer(value)]
    if MACHINERY.search(value) or any(w not in COLLEGE_WORDS or w not in passage_words for w in internal):
        problems.append(f'{where}: uses codes or internal words; write plain English.')
    if PERCENT.search(value):
        problems.append(f'{where}: gives a percentage.')
    if ABSENCE.search(value) and not ABSENCE.search(everything):
        problems.append(f'{where}: claims something is absent; say what the documents reviewed do not show.')
    problems += vocabulary_problems(where, value, allowed=everything)
    problems += abstraction_problems(where, value, allowed=ctx.get('passage_text', ''))
    if PERSON.search(value):
        problems.append(f'{where}: names a person; name an office or role.')
    for number in NUMBER.findall(value):
        if number not in allowed_numbers:
            problems.append(f'{where}: has the number {number}, which is not in the passages.')
    for word in NUMBER_WORDS.findall(value):
        if not re.search(rf'\b{word}s?\b', everything):
            problems.append(f'{where}: writes the number "{word}", which is not in the passages.')
    for phrase in WIDENING.findall(value):
        if _norm(phrase) not in everything:
            problems.append(f'{where}: says "{phrase}", wider than the passages show.')
    for span in _spans(value):
        if _norm(span) not in everything:
            problems.append(f'{where}: quotes words that are not in the passages.')
    # Names (capitalised words inside a sentence) must come from the passages: no invented systems or partners.
    own = own_expansions(value, names_base)   # "National Association of … (NASSCOM)" (grounding.py)
    for sentence in re.split(r'(?<=[.!?:;])\s+', value):
        words = re.findall(r'\b[A-Z][A-Za-z&\-]+', sentence)
        if words and sentence.lstrip('\u201c"(').startswith(words[0]):
            words = words[1:]   # the sentence's own first word
        for word in words:
            # "AI-based", "the Department": a description or a generic body, not a name, in what the step
            # recommends (action, first_step). In what it says exists (builds_on, not_found, have, related) the
            # word must still come from the passages: "builds on the AI-based checker" or "the Department's
            # register" there would claim something the documents do not show (audit, 1 Dec 2026).
            if recommending and (re.match(r'AI-[a-z]', word) or word in GENERIC_CAPITALS):
                continue
            if '-' in word and word.rsplit('-', 1)[1].islower() and not word.startswith('AI-'):
                word = word.rsplit('-', 1)[0]   # "ICT-enabled": the name is "ICT" (grounding.py)
            if word not in COMMON_CAPITALS and word.lower() not in names_base and word.lower() not in own:
                problems.append(f'{where}: names "{word}", which is not in the passages.')
    return problems


def validate(given, output, lenient=False):
    """(text, problems). text: the cleaned step when it passed every check, else None. problems: one line each, for
    the retry and the job's record."""
    problems = []
    passages = {p['id']: p for p in given['passages']}
    credited = {p['id'] for p in given['passages'] if p['role'] == 'credited'}
    ctx = check_context(given['college'], [given['area'], given['topic']], given['passages'],
                        [' '.join([r.get('label') or '', r.get('standard') or '', r.get('requirement') or '',
                                   r['done_when']]) for r in given['requirements']])
    everything = ctx['everything']
    out = output or {}
    text = {'action': _clean(out.get('action')), 'builds_on': _clean(out.get('builds_on')),
            'not_found': _clean(out.get('not_found')),
            'first_step': _clean(out.get('first_step'))}
    lists = {}
    for field in ('have', 'related'):
        items = []
        for item in (out.get(field) or [])[:MAX_ITEMS + 1]:
            items.append({'text': _clean((item or {}).get('text')),
                          'passage_ids': [i for i in (item or {}).get('passage_ids') or [] if isinstance(i, str)]})
        if len(items) > MAX_ITEMS:
            problems.append(f'{field}: at most {MAX_ITEMS} items.')
        lists[field] = items[:MAX_ITEMS]
    owner = out.get('owner') or {}
    owner = {'name': _clean(owner.get('name')), 'kind': owner.get('kind'), 'passage_id': _clean(owner.get('passage_id'))}

    kind = out.get('kind')
    if kind == 'start' and text['builds_on']:
        problems.append('builds_on must be empty for a "start".')
    elif kind in ('extend', 'name') and not text['builds_on']:
        problems.append('builds_on: name what the step builds on, in a short phrase.')
    if len(text['builds_on'].split()) > 15:
        problems.append('builds_on: at most 15 words.')
    if kind not in KINDS:
        problems.append('kind must be extend, name or start.')
    elif kind == 'start' and (lists['have'] or lists['related']):
        problems.append('kind "start" means nothing is a fair starting point: have and related must then be empty '
                        '(or choose "extend").')
    elif kind in ('extend', 'name') and not (lists['have'] or lists['related']):
        problems.append(f'kind "{kind}" builds on something the college has: cite it under have or related '
                        '(or choose "start").')
    elif kind in ('extend', 'name') and not any(passages.get(i, {}).get('close') for f in ('have', 'related')
                                                for item in lists[f] for i in item['passage_ids']):
        problems.append(f'kind "{kind}" must build on a real starting point: cite at least one passage marked '
                        '"close" (or choose "start").')
    elif kind == 'extend' and not any(given.get('starting_points', {}).values()) and given.get('starting_points'):
        problems.append('nothing here is a starting point: the step is a "start".')
    if not text['action']:
        problems.append('action is empty.')
    elif len(text['action'].split()) > ACTION_WORDS:
        problems.append(f'action: at most {ACTION_WORDS} words; put the detail in first_step.')
    elif text['action'].split()[0].strip(',.') not in ACTION_VERBS - {'Name'}:
        problems.append('action: open with a verb (Extend, Confirm and document, Establish, Integrate, Assign ...).')
    elif kind == 'name' and not CONFIRM.match(text['action']):
        problems.append('action: a step where responsibility or a record is not documented opens with "Confirm and '
                        'document" or "Document".')
    if not text['first_step']:
        problems.append('first_step is empty.')
    # Every chosen action has something not yet shown, so not_found always says what that is.
    if not NOT_FOUND_WORDS.search(text['not_found']):
        problems.append('not_found must say what the documents do not show ("The documents do not show ...").')
    if not credited and lists['have']:
        problems.append('have must be empty: nothing was credited for this requirement; put what they can build on '
                        'under related.')
    for field, items in lists.items():
        for n, item in enumerate(items, 1):
            if not item['text']:
                problems.append(f'{field} {n}: empty text.')
            if not item['passage_ids']:
                problems.append(f'{field} {n}: cite the passages it rests on.')
            unknown = set(item['passage_ids']) - set(passages)
            if unknown:
                problems.append(f'{field} {n}: cites {sorted(unknown)}, which were not given.')
            if field == 'have' and set(item['passage_ids']) - credited:
                problems.append(f'{field} {n}: may cite only "credited" passages; others belong under related.')
            if field == 'related' and set(item['passage_ids']) & credited and not set(item['passage_ids']) - credited:
                problems.append(f'{field} {n}: cites only credited passages; that belongs under have.')
            if field == 'related' and CAUTION.search(item['text']):
                problems.append(f'{field} {n}: says it is only a starting point; the card says that once. Say what the '
                                'thing is and what it covers.')
            cited_text = _norm(' '.join(passages[i]['text'] for i in item['passage_ids'] if i in passages))
            for span in _spans(item['text']):
                if _norm(span) not in cited_text:
                    problems.append(f'{field} {n}: quotes words that are not in the passages it cites.')
    if owner['kind'] == 'named_in_documents':
        passage = passages.get(owner['passage_id'])
        if passage is None:
            problems.append('owner: give the id of the passage that names the office.')
        elif not owner['name'] or _norm(owner['name']) not in _norm(passage['text']):
            problems.append('owner: the name must be copied exactly from the passage that names it.')
    elif owner['kind'] == 'suggested_role':
        if not SUGGESTED_ROLE.match(owner['name']):
            problems.append('owner: a suggested role must read "the office responsible for ..." in plain lower-case '
                            'words, with no names.')
    else:
        problems.append('owner: kind must be named_in_documents or suggested_role.')
    if PERSON.search(owner['name']):
        problems.append('owner: never name a person.')

    fields = dict(text, **{f'{f} {n}': i['text'] for f, items in lists.items() for n, i in enumerate(items, 1)})
    for where, value in fields.items():
        problems += field_problems(where, value, ctx, recommending=where in RECOMMENDING)
    if lenient:
        problems = [p for p in problems if not any(words in p for words in LENIENT)]
    if problems:
        return None, sorted(set(problems), key=problems.index)
    where = {p['id']: p['where'] for p in given['passages']}
    return {'kind': kind, 'builds_on': text['builds_on'], 'action': text['action'], 'not_found': text['not_found'],
            'first_step': text['first_step'],
            'have': [{'text': i['text'], 'sources': [where[x] for x in i['passage_ids']]} for i in lists['have']],
            'related': [{'text': i['text'], 'sources': [where[x] for x in i['passage_ids']]} for i in lists['related']],
            'owner': {'name': owner['name'], 'suggested': owner['kind'] == 'suggested_role',
                      'source': where.get(owner['passage_id']) if owner['kind'] == 'named_in_documents' else None}}, []


#: Problems a step can be kept without (fail small, 1 Dec 2026): about parts the reports never print (first_step,
#: not_found) or can print without (builds_on, a have or related item), once salvage() has removed those parts.
LENIENT = ('first_step is empty', 'builds_on: name what the step builds on', 'cite it under have or related',
           'must build on a real starting point', 'nothing here is a starting point',
           'not_found must say what the documents do not show')


def salvage(given, output, problems, generic_owner):
    """(text, removed) for a step whose action passed but some other part did not, after every attempt: the failing
    parts are removed (never rewritten), and the step is kept. (None, []) when the action itself failed. Run 4 lost
    whole steps to a "builds on" line one word too long and to one unsupported word in a "related" item."""
    if not isinstance(output, dict) or any(p.split(':')[0].split(' ')[0] == 'action' for p in problems):
        return None, []
    out, removed = json.loads(json.dumps(output)), []
    heads = [p.split(':')[0] for p in problems]
    for field in ('have', 'related'):
        drop = {int(h.split()[1]) for h in heads if h.startswith(field + ' ') and h.split()[1].isdigit()}
        if any(h.startswith(f'{field} must be empty') or h == field for h in heads):
            drop = set(range(1, len(out.get(field) or []) + 1))
        if drop:
            out[field] = [item for n, item in enumerate(out.get(field) or [], 1) if n not in drop]
            removed.append(f'{field} {sorted(drop)}')
    if any(h.startswith('builds_on') for h in heads):
        out['builds_on'] = ''
        removed.append('builds_on')
    for field in ('first_step', 'not_found'):
        if any(h.startswith(field) for h in heads):
            out[field] = ''
            removed.append(field)
    if any(h.startswith('owner') for h in heads):
        out['owner'] = {'name': generic_owner, 'kind': 'suggested_role', 'passage_id': ''}
        removed.append('owner')
    if out.get('kind') not in KINDS or (out.get('kind') == 'start' and (out.get('have') or out.get('related'))):
        out['kind'] = 'extend' if out.get('have') or out.get('related') else 'start'
    if out.get('kind') == 'start':
        out['builds_on'] = ''
    text, _ = validate(given, out, lenient=True)
    if text is None:
        return None, []
    text['salvaged'] = removed
    return text, removed


def _write_one(action, target, model, take_call, skip_error=None):
    given = packet(action, target)
    ids = [p['id'] for p in given['passages']]
    content = json.dumps(given, ensure_ascii=False)
    problems, calls, response = [], 0, None
    generic = GENERIC_OWNERS.get(action.get('area_code'), 'the office responsible for this area')
    for attempt in range(3):
        if not take_call():
            break
        if attempt and problems:
            # The third attempt (fail small, 1 Dec 2026) shows the model its own answer and asks it to change only
            # what the problems name, keeping the rest.
            content = json.dumps({**given, 'your_previous_answer': response if attempt == 2 else None,
                                  'your_previous_answer_had_these_problems': problems[:30],
                                  'instruction': 'Write the whole answer again, fixing every problem.' if attempt == 1
                                  else 'Change only what these problems name; keep everything else as it was.'},
                                 ensure_ascii=False)
        calls += 1
        try:
            from .explanations import institution_word
            college = given.get('college') or {}
            word = institution_word({'institution_type': college.get('type') or '', 'name': college.get('name') or ''})
            response = model(prompt(word), content, schema(ids), 'next_step')
        except Exception as exc:
            if skip_error is None or not skip_error(exc):
                raise
            problems = [f'request failed: {type(exc).__name__}']
            break
        text, problems = validate(given, response)
        if text is not None:
            return text, [], calls
    text, removed = salvage(given, response, problems, generic)
    if text is not None:
        return text, [], calls
    return None, problems, calls


def write(target, model, *, max_calls=None, skip_error=None):
    """{'version', 'run_id', 'event_id', 'actions': {key: text}, 'fallbacks': [keys], 'errors': {key: [..]},
    'calls': n}. One call per chosen action, a second only to fix the first's problems."""
    out = {'version': VERSION, 'run_id': target['run_id'], 'event_id': target['event_id'], 'actions': {},
           'fallbacks': [], 'errors': {}, 'calls': 0, 'chosen': [action_key(a) for a in target['actions']]}
    taken = [0]

    def take_call():
        if max_calls is not None and taken[0] >= max_calls:
            return False
        taken[0] += 1
        return True

    for action in target['actions']:
        key = action_key(action)
        text, problems, calls = _write_one(action, target, model, take_call, skip_error)
        out['calls'] += calls
        if text is None:
            out['fallbacks'].append(key)
            out['errors'][key] = problems or ['no call left']
        else:
            out['actions'][key] = text
            if text.get('salvaged'):   # kept without the parts that failed (fail small): recorded for the audit
                out.setdefault('salvaged', {})[key] = text['salvaged']
    return out


def build_target(run):
    """What the writer reads for a completed run (provisional or final), from its stored record only."""
    event = run.events.filter(state='completed', payload__result__isnull=False).last()
    if event is None:
        raise ValueError(f'Run {run.pk} has no completed assessment.')
    return _target(str(run.pk), event.pk, run.inputs or {}, event.payload, not_started(run))


def target_from_export(export):
    """The same, from a report's JSON export (`file=json`, staff only): to check the wording on a real run away from
    its database. The export carries the frozen inputs the writer reads and the assessment with its traces."""
    inputs = {'manifest': export.get('source_manifest') or [], 'profile': export.get('profile') or {},
              'scope': export.get('scope'), 'population': export.get('population'),
              'second_layer': (export.get('assessment_stage') or {}).get('stage') == 'final' or None}
    return _target(export['run_id'], export['assessment_event_id'], inputs, export['assessment'],
                   frozenset(export.get('not_started') or ()))


def _target(run_id, event_id, inputs, payload, not_started_ids):
    from .presentation import build as present, doc_label
    from .part_judgment import _load as load_parts
    manifest = inputs.get('manifest') or []
    from .explanations import document_names
    named = document_names(manifest)   # the naming rule, with clashes resolved per run (as presentation.build)
    pages = {str(p['page_id']): f"{named.get(str(d.get('document_id')), doc_label(d['filename']))}, page {p.get('number', '?')}"
             for d in manifest for p in d.get('pages', [])}
    view = present({'assessment': {k: v for k, v in payload.items() if k != 'traces'}, 'source_manifest': manifest,
                    'profile': inputs.get('profile') or {}, 'scope': inputs.get('scope'),
                    'assessment_stage': {'stage': 'final' if inputs.get('second_layer') else 'provisional'},
                    'not_started': sorted(not_started_ids)})
    profile = inputs.get('profile') or {}
    population = inputs.get('population') or {}
    college = {'name': (inputs.get('scope') or {}).get('institution', {}).get('assessed_name') or profile.get('name'),
               'type': profile.get('institution_type') or profile.get('type'),
               'size': {k: v for k, v in population.items() if isinstance(v, (int, float, str)) and k != 'label'}
               if isinstance(population, dict) else {}}
    everything = pool(payload.get('traces'))
    records = {r['condition_id']: r for r in payload['records']}
    parts = load_parts()[0]['conditions']
    return {'run_id': run_id, 'event_id': event_id, 'records': records,
            'common': common_phrases(everything), 'ai_work': ai_work(records, parts),
            'packets': {t['indicator']: t.get('source_excerpts') or [] for t in payload.get('traces') or []},
            'pool': everything, 'closeness': Closeness([p['text'] for p in everything]),
            'pages': pages, 'parts': parts, 'actions': view['raw_actions'], 'college': college,
            'not_started': not_started_ids}
