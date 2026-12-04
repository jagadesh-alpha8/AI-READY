"""Score explanations: why each requirement, key indicator and area scored what it did, written for the institution.

Harsha (12 Nov 2026): every score needs an explanation that supports it and credits the institution for what it did
("you did this, it is good; because only this much is done, this is how you scored"), low scores included; for what
was not found, say where we looked. Siddharth (19 Nov): model-written, not templates, and warm, since the readers are
our customers.

One model call per area (9 per run). Each area's input is built from the run's own record and nothing else: each
requirement's result, the parts it asks for and how each was judged, the quotations its judgment rests on (with the
document and page), the documents its key indicator's judge actually read, what is still missing and whether it is in
the priority plan, and for a final result what the second layer changed. The output has the front end's shape
(frontend-new ScoreExplanation): found, text (how it was reached), looked, next_step.

The warmth is in the framing only. validate() rejects an explanation that:
- cites a quotation id it was not given, or credits a requirement with no quotation, or says something was found
  where nothing was credited;
- puts words in quotation marks that are not in that requirement's quotations;
- says "fully", "completely" or "entirely" about anything not credited in full;
- writes a number (in digits or words) or a percentage that is not in that requirement's own input;
- widens scope ("every department", "the whole college") beyond what its quotations say;
- credits a requirement without naming the document or quoting it;
- names the assessment's machinery (rubric codes, requirement ids, packets);
- leaves out "where we looked" or the next step for something not shown, or adds them where all is shown.
A rejected area is asked once more with the problems listed; whatever still fails gets a plain factual explanation
built from the same input (marked fallback), so a report never shows an unchecked claim or an empty space.
Explanations never change a score: they are stored beside the run (CapabilityExplanation), not in it.
"""
import json
import re

from .grounding import names_not_in, strong_words
from .house_style import add_notes, style_notes, vocabulary_problems

VERSION = 'explanations-0.17'   # 0.17 (4 Dec 2026, walkthrough audit): an in-place finding makes its case in the standard's terms, never "on the same page" (Results-3); gaps a principal can picture (Results-4); a weak pillar's caution said once (Results-5); recommendations name the office only where that is the gap (Results-12). 0.16 (4 Dec 2026): for a requirement partly in place, text says only what is missing (Results-2: it restated found, and the screens and the detailed report printed both); the report labels it "What is missing". 0.15 (3 Dec 2026): in place / partly in place / not found, never "evidenced"; gaps with a short concrete subject, never a practice label in a sentence; the first-time reader. 0.14 (1 Dec 2026): the writer may spell out an abbreviation the documents leave short. 0.13 (1 Dec 2026): fail small, evidence-built fallbacks, names and strong-word checks, the verifier
#: 0.8 (30 Nov 2026): the executive summary (executive.py), written after the nine cards: page 1's argument.
#: 0.7 (30 Nov 2026): the house style (house_style.py): third person, the practice's label and standard in the input,
#: conclusion first, "evidenced" words; the pillar card written in its own call from the finished findings (it was one
#: item at the end of a call of about 125 fields); vocabulary checks (no "you", no "owner") and style counts.
#: 0.6 (26 Nov): a verdict for each key indicator, for the detailed report
#: 0.5 (26 Nov 2026): a weak area's card lists "the closest things you have" (presentation.card_view: the starting
#: points its next step was written from), so its writer is given them and writes the verdict from them; written after
#: the next steps (publication.keep_going). In 0.4 a verdict could name an ERP portal and a firewall as the area's
#: assets while the card beside it listed a plagiarism policy.
MAX_QUOTES = 4
QUOTE_CHARS = 400
MAX_FIELD_CHARS = 700
MAX_DOCUMENTS = 8
MAX_LOOKED = 3
FIELDS = ('found', 'text', 'looked', 'next_step')
#: The area card of the leadership report (build brief, part D): a stand-alone verdict in the third person, one short
#: fact for page 1's summary, two or three strengths each resting on a quotation, and two or three gaps.
AREA_FIELDS = ('verdict', 'headline', 'strengths', 'gaps')
MAX_CARD_ITEMS = 3
MAX_VERDICT_CHARS = 320
MAX_VERDICT_WORDS = 45   # what the prompts ask for; the check counts characters
MAX_HEADLINE_CHARS = 160   # the pillar's conclusion, its title in the report (0.7; a short fact before)

ROWS_TASK = """Your task: the findings for one pillar of the assessment.

You receive one pillar: its indicators and their requirements. For each requirement you get its label and \
standard (its reader-facing wording), its result, the parts it asks for and how each was judged, quotations from the \
institution's documents that the result rests on (each with an id and its document), the documents reviewed for it, \
and what is still missing (assessor wording: understand it, do not copy it).

For each requirement write four fields:
- found: only when something is in place (in full or in part): what the institution has, with the institution or \
one of its offices as the subject ("The Internal Quality Assurance Cell (IQAC) runs an annual academic audit against \
a set of indicators."). List the quotations it rests on in quote_ids, using only that requirement's own \
quotation ids (every id in the pillar is different). The report prints the document and page beside \
it, so the document need not be named. You may quote a few words in double quotes, exactly as given, when they read \
as a whole phrase; a quotation cut off by the document's layout ("The firewall is upgraded to") is said in your own \
words. For a requirement in place in full, say what the documents show in the terms of its standard, so that a \
sceptical reader sees why it counts ("The Research Committee recorded its decision to fund the AI-assisted diagnosis \
project."); something that only sits near it, or on the same page, is not a reason. Empty when nothing was found.
- text: one or two sentences. In place: say so briefly. Partly in place: only what is missing, never what is in \
place again: found has already said that, and the report prints this field under the heading "What is missing" \
("No record shows what participants learned.", not "Workshops are on record, but no record shows what participants \
learned."). Not found: that the documents reviewed do not show it. Concrete subject first.
- looked: only when the requirement is not in place in full: which documents were reviewed for it (at most three, by \
name) and that they do not show it ("The Self-Study Report and the Annual Quality Assurance Report were reviewed; \
neither shows a register of follow-up actions."). Empty when in place in full.
- next_step: only when the requirement is not in place in full: one recommendation that opens with a verb and says what \
must exist when it is done ("Record each corrective action from the academic audit in one register."). Name who is \
responsible only where what is missing is that nobody is named; do not end every recommendation with "the office \
responsible". Empty when in place in full.

For each indicator, and for the pillar as a whole, write the same four fields as a short summary of at most three \
sentences each, conclusion first.

For each indicator also write a verdict, which the detailed report prints under the indicator's name: one or two \
sentences, at most 45 words in all, first what is in place, named as its quotations name it (a programme, policy, office, system), then what \
is not. No numbers. When nothing is in place, say so plainly.

Further rules:
1. A requirement that could not be judged because of a processing problem: say only that it will be checked again.
2. If a result went down because the institution's own document contradicts it, say so plainly, citing the quotation.
3. Use digits only for numbers that appear in the input; do not write numbers out in words unless a quotation does.
4. Name documents only as they appear in the input (documents_read, documents_searched, quotations).
5. Keep to the scope the quotations show: if a quotation names one programme, department or group, say that one."""

CARD_TASK = """Your task: the pillar's card, which the leadership report prints for this pillar.

You receive the pillar's name and definition and its finished findings: each indicator's verdict, and for each \
requirement its label, its result, what was found, and the quotations it rests on (each with an id). Write:
- headline: the pillar's conclusion in one sentence of at most 22 words, beginning "The {word}": what the {word} has \
in this pillar, and the most important thing not yet shown. It is the pillar's title in the report. (Sample College: \
"The College's digital infrastructure is established, but responsibility for its data and security is not \
documented.")
- verdict: one or two sentences, at most 45 words in all, that add to the headline without repeating it: what is in \
place, named as the quotations name it, and what the documents do not show. No numbers.
- strengths: two or three things the {word} has in this pillar, each one sentence that names the thing as its \
quotation names it and draws a measured judgment, citing exactly one quotation (condition_id and quote_id) from a \
requirement in place in full or in part. Empty when nothing in the pillar is in place.
- gaps: two or three conditions the documents do not show, each one sentence with a short concrete subject, stated \
once and without blame, listing the condition_ids of the requirements it is about (requirements not in place in full). \
Never put a requirement's label in the sentence: say what is missing in everyday words a principal would use, about \
something they can picture ("There is no single list of the records behind the institution's quality figures, and no \
office is named to keep them.", not "The documents do not show repeatable calculations."). Begin with the most basic. \
Vary the form: do not open every gap with "No".

Some weak pillars come with closest_things_on_the_card: the starting points the card lists in place of strengths. For \
such a pillar the headline and verdict name those things as they are named there, and the verdict says once, plainly, \
that they do not yet cover AI where that is so; the headline and the gaps do not say it again. Never present anything \
else as what the pillar has. The strengths then stay empty."""


def rows_prompt(word='institution'):
    from . import house_style
    return house_style.prompt(house_style.REPORT, ROWS_TASK, word)


def card_prompt(word='institution'):
    from . import house_style
    return house_style.prompt(house_style.REPORT, CARD_TASK.replace('{word}', word or 'institution'), word)


#: The prompt as it stood in 0.6 is gone; this name stays for callers that print the rows prompt.
SYSTEM_PROMPT = rows_prompt()


def _entry(extra=None):
    properties = {f: {'type': 'string'} for f in FIELDS}
    properties.update(extra or {})
    return {'type': 'object', 'additionalProperties': False, 'required': sorted(properties), 'properties': properties}


def _card():
    strength = {'type': 'object', 'additionalProperties': False, 'required': ['text', 'condition_id', 'quote_id'],
                'properties': {'text': {'type': 'string'}, 'condition_id': {'type': 'string'},
                               'quote_id': {'type': 'string'}}}
    gap = {'type': 'object', 'additionalProperties': False, 'required': ['text', 'condition_ids'],
           'properties': {'text': {'type': 'string'}, 'condition_ids': {'type': 'array', 'items': {'type': 'string'}}}}
    return {'verdict': {'type': 'string'}, 'headline': {'type': 'string'},
            'strengths': {'type': 'array', 'items': strength}, 'gaps': {'type': 'array', 'items': gap}}


def card_schema():
    card = _card()
    return {'type': 'object', 'additionalProperties': False, 'required': sorted(card), 'properties': card}


def schema(condition_ids, indicator_codes):
    """The rows' answer. A list with nothing left to write is left out of the schema, never sent as an empty enum:
    the API refuses a request whose schema allows no value (3 Dec 2026, run 4: the repair for a dimension whose
    practices had all passed, and only its summary was missing, was rejected with 400 Bad Request, and the job
    failed)."""
    properties = {'area': _entry()}
    if indicator_codes:
        properties['indicators'] = {'type': 'array', 'items': _entry(
            {'code': {'type': 'string', 'enum': list(indicator_codes)}, 'verdict': {'type': 'string'}})}
    if condition_ids:
        properties['requirements'] = {'type': 'array', 'items': _entry(
            {'condition_id': {'type': 'string', 'enum': list(condition_ids)},
             'quote_ids': {'type': 'array', 'items': {'type': 'string'}}})}
    return {'type': 'object', 'additionalProperties': False, 'required': sorted(properties), 'properties': properties}


def _still_to_write(indicator, passed):
    """One dimension as a retry or repair sends it: the practices still to write under requirements, and the ones
    already accepted under accepted_practices, as context only. The dimension's summary is checked against the
    quotations of all its practices, so a summary asked for again must see them (3 Dec 2026: with the accepted ones
    left out, a summary-only repair was asked to summarise a dimension with no practices in front of it)."""
    left = [r for r in indicator['requirements'] if r['condition_id'] not in passed['requirements']]
    accepted = [r for r in indicator['requirements'] if r['condition_id'] in passed['requirements']]
    out = {**indicator, 'requirements': left, 'already_accepted': len(accepted)}
    if accepted and indicator['code'] not in passed['indicators']:
        out['accepted_practices'] = accepted
    return out, left


# ------------------------------------------------------------------ input


def _names():
    from .report_projection import AREA_TITLES, PILLARS
    return PILLARS, AREA_TITLES


#: The naming rule for documents (1 Dec 2026): the standard accreditation documents by their proper names, whatever
#: the college called the file ("NAAC SSR Latest Self-Study Report" is the Self-Study Report), with a year kept.
STANDARD_DOCUMENTS = (
    (re.compile(r'\bSSR\b|self[\s-]*study[\s-]*report', re.I), 'Self-Study Report'),
    (re.compile(r'\bAQAR\b|annual[\s-]*quality[\s-]*assurance[\s-]*report', re.I), 'Annual Quality Assurance Report'),
    (re.compile(r'\bIIQA\b|institutional[\s-]*information[\s-]*for[\s-]*quality[\s-]*assessment', re.I),
     'Institutional Information for Quality Assessment'),
)
#: Acronyms spelt out in a document's name.
SPELT_OUT = {'BOS': 'Board of Studies', 'BoS': 'Board of Studies'}
#: Words that say nothing about the document.
FILLER_WORDS = re.compile(r'\b(?:latest|updated|copy\s+of)\b\s*', re.I)
PART = re.compile(r'\b(?:part|volume|vol\.?|section)\s*[\w.]+', re.I)
YEAR = re.compile(r'\b(?:19|20)\d{2}(?:\s*[-\u2013/]\s*(?:19|20)?\d{2})?\b')


def _tidy_name(name):
    """The generic part of the naming rule: "&" as "and", filler words out, an acronym dropped where its own expansion
    follows it ("AQAR Annual Quality ..."), and the acronyms in SPELT_OUT written out."""
    name = re.sub(r'\s*&\s*', ' and ', name)
    name = FILLER_WORDS.sub('', name)
    words = name.split(' ')
    kept = []
    for i, word in enumerate(words):
        if len(word) >= 2 and word.isalpha() and word.isupper():
            initials = ''.join(w[0] for w in re.split(r'[\s-]+', ' '.join(words[i + 1:])) if w)
            if initials.upper().startswith(word):
                continue
        kept.append(SPELT_OUT.get(word, word))
    name = re.sub(r'\s+', ' ', ' '.join(kept)).strip()
    return name[:1].upper() + name[1:]


def _readable(filename, standard=True):
    """(name, group) for an uploaded file, by the naming rule (1 Dec 2026). Colleges upload files under a group
    ("criteria 3 - 3.2.1.pdf"): the name keeps both ("Criteria 3 (3.2.1)"), the group lets several files be named
    together ("the Criteria 3 files"); an item that is only a raw file name ("AICTE-Engineering-Approvals-Upto-2026")
    is left out. The standard accreditation documents get their proper names (STANDARD_DOCUMENTS)."""
    stem = re.sub(r'\.[A-Za-z0-9]{2,5}$', '', filename or '').replace('_', ' ')
    stem = re.sub(r'\s*\(\d+\)$', '', re.sub(r'\s+', ' ', stem)).strip()
    if not stem:
        return 'an uploaded document', None
    for pattern, proper in STANDARD_DOCUMENTS if standard else ():
        if pattern.search(stem):
            extra = [m.group(0) for m in (YEAR.search(stem), PART.search(stem)) if m]
            return ' '.join([proper] + [x[:1].upper() + x[1:] for x in extra]), None
    group, _, item = stem.partition(' - ')
    group = _tidy_name(group)
    item = item.strip()
    if item and ' ' not in item and len(item) > 15:   # a raw file name, not a code like "3.2.1" or "b"
        item = ''
    if item:
        return f'{group} ({_tidy_name(item) if " " in item else item})', group
    return group, (group if stem.partition(' - ')[2] else None)


def document_names(manifest):
    """{document id: readable name} from the run's manifest, by the naming rule (_readable). Two files the rule would
    give one name (two files both read as the Self-Study Report) keep their own tidied file names instead, so a
    citation never points at two documents."""
    entries = [(str(entry['document_id']), entry.get('filename')) for entry in manifest or []]
    names = {doc: _readable(filename)[0] for doc, filename in entries}
    counts = {}
    for name in names.values():
        counts[name] = counts.get(name, 0) + 1
    for doc, filename in entries:
        if counts[names[doc]] > 1:
            names[doc] = _readable(filename, standard=False)[0]
    # Still the same name (Global-10, walkthrough audit of 4 Dec 2026: "Criteria 6 (d), page 1" was any of nine files,
    # "criteria 6 - d.pdf", "criteria 6 - d (1).pdf" ...): those files are cited by their exact file names, as the
    # Documents list shows them, so a coordinator can find the one meant.
    counts = {}
    for name in names.values():
        counts[name] = counts.get(name, 0) + 1
    for doc, filename in entries:
        if counts[names[doc]] > 1 and filename:
            exact = re.sub(r'\s+', ' ', filename).strip()
            names[doc] = exact[:1].upper() + exact[1:]
    return names


def document_groups(manifest):
    """{document id: group} for files uploaded under a group (_readable)."""
    return {str(entry['document_id']): _readable(entry.get('filename'))[1] for entry in manifest or []}


def _where(source_id, sources, names):
    source = sources.get(source_id) or {}
    name = names.get(str(source.get('document_id')), 'an uploaded document')
    return f"{name}, page {source['page_number']}" if source.get('page_number') is not None else name


def _part_result(part):
    found = [part.get('credited_as')] + [part[k] for k in ('second_credited_as', 'third_credited_as') if k in part]
    if 'contradicted' in found and len(set(found)) == 1:
        return 'contradicted by the college\'s own document'
    if all(x == 'full' for x in found):
        return PART_SHOWN
    if 'full' in found or 'related' in found:
        return 'shown in part'
    if 'digital_only' in found:
        return 'shown only for digital work that is not AI, which this part does not count'
    return 'not found'


#: A part's result when every pass found it in full (the fallback lists these as what is in place).
PART_SHOWN = 'shown in full'


NOT_JUDGED = 'not judged yet (a processing problem; it will be checked again)'
#: A practice's result as the writers read it: the report's own status words (glossary-4, 3 Dec 2026: in place,
#: partly in place, not found), so the text the model writes uses them too. (glossary-2's "evidenced" words reached
#: every sentence: "Named responsibility for ... is partly evidenced or not evidenced in ...", run 4.)
EVIDENCED, PARTLY, NOT_EVIDENCED = 'in place', 'partly in place', 'not found'


def _result(record):
    """The result follows the credit the report shows, always: anything else (sources disagreeing, a change after
    follow-up) is a separate note, so an explanation can never contradict the number beside it."""
    from .action_plan import credit_of
    from .decision_causes import is_processing
    if is_processing(record):
        return NOT_JUDGED
    credit = credit_of(record)
    return EVIDENCED if credit >= 1 else PARTLY if credit > 0 else NOT_EVIDENCED


def _looked(trace, sources, names, groups=None):
    """The (at most MAX_LOOKED) documents that held the most passages the key indicator's judge read, from its trace's
    source ids. Several files from one upload group count as one source, named "the <group> files"."""
    groups = groups or {}
    passages, members = {}, {}
    for source_id in (trace or {}).get('source_ids') or []:
        source = sources.get(source_id)
        if not source:
            continue
        document = str(source.get('document_id'))
        key = groups.get(document) or names.get(document, 'an uploaded document')
        passages[key] = passages.get(key, 0) + 1
        members.setdefault(key, set()).add(document)
    ranked = sorted(passages, key=lambda key: -passages[key])[:MAX_LOOKED]
    out = []
    for key in ranked:
        if key in set(groups.values()) and len(members[key]) > 1:
            out.append({'document': f'the {key} files'})
        else:
            out.append({'document': names.get(next(iter(members[key])), key)})
    return out


def area_input(area, target):
    """The model's input for one area (AIQIF-C1 ... C9) of a target (see build_target)."""
    from .action_plan import credit_of, missing_parts
    from .part_judgment import _load
    from .presentation import practice_label
    pillars, titles = _names()
    spec = _load()[0]['conditions']
    rubric, sources, names = target['rubric'], target['sources'], target['names']
    groups = target.get('groups') or {}
    by_id = {r['condition_id']: r for r in target['records']}
    traces = {t.get('indicator'): t for t in target['traces']}
    merge = {row['condition_id']: row for row in target.get('merge') or []}
    planned = set((target.get('plan') or {}).get('condition_ids') or [])
    indicators = []
    numbered = 0   # 0.9: quotation ids run across the pillar (Q1 to Qn), so no two practices share one
    for indicator in rubric['indicators']:
        if indicator.get('pillar') != area:
            continue
        looked = _looked(traces.get(indicator['code']), sources, names, groups)
        requirements = []
        for condition in indicator['conditions']:
            cid = condition['id']
            record = by_id.get(cid) or {'condition_id': cid, 'state': 'unknown'}
            row = merge.get(cid)
            parts_spec = {p['id']: p for p in (spec.get(cid) or {}).get('parts') or []}
            parts = [{'asks': (parts_spec.get(p['id']) or {}).get('full') or p['id'], 'result': _part_result(p)}
                     for p in record.get('parts') or []]
            quotes = []
            for citation in (record.get('citations') or [])[:MAX_QUOTES]:
                numbered += 1
                quotes.append({'id': f'Q{numbered}', 'document': _where(citation.get('source_id'), sources, names),
                               'text': (citation.get('quote') or '')[:QUOTE_CHARS]})
            credit = credit_of(record)
            if credit >= 1:
                missing = []
            elif credit > 0:
                missing = missing_parts(record)
            else:
                missing = [p['full'] for p in parts_spec.values() if p.get('full')] or [condition['text']]
            label, standard = practice_label(cid, condition['text'])
            entry = {'condition_id': cid, 'label': label, 'standard': standard, 'requirement': condition['text'],
                     'stage': {'F': 'starting capability', 'A': 'repeated use', 'O': 'results and review'}.get(
                         condition.get('level'), condition.get('level')),
                     'result': _result(record), 'parts': parts, 'quotations': quotes,
                     'still_missing': missing, 'in_priority_plan': cid in planned}
            if record.get('state') == 'conflicting':
                entry['note'] = 'some of the college\'s documents disagree with each other on this'
            if row and row.get('decision') == 'replaced':
                entry['changed_after_follow_up'] = 'raised by evidence the college sent after the first assessment'
            if row and row.get('decision') == 'lowered':
                entry['changed_after_follow_up'] = ('lowered: a document the college sent after the first assessment '
                                                    'contradicts it')
            requirements.append(entry)
        results = [r['result'] for r in requirements]
        indicators.append({'code': indicator['code'], 'name': titles.get(indicator['code'], indicator.get('name')),
                           'documents_read': looked, 'requirements': requirements,
                           'counts': {'requirements': len(results), 'evidenced': results.count(EVIDENCED),
                                      'partly_evidenced': results.count(PARTLY),
                                      'not_evidenced': results.count(NOT_EVIDENCED)}})
    labels = sorted({f'the {g} files' for g in groups.values() if g} |
                    {n for d, n in names.items() if not groups.get(d)})
    out = {'area': area, 'name': pillars.get(area, area), 'indicators': indicators,
           'institution_word': target.get('institution_word') or 'institution',
           'documents_searched': {'count': len(names), 'names': labels[:20]}}
    closest = closest_on_card(area, target)
    if closest:
        out['closest_things_on_the_card'] = [c['text'] for c in closest]
    return out


def closest_on_card(area, target):
    """What a weak area's card lists under "The closest things you have" (presentation.card_view), from its written
    next step: [] for an area at or above CLOSEST_BELOW, or with no written step that builds on something."""
    from .presentation import CLOSEST_BELOW
    score = (target.get('area_scores') or {}).get(area)
    if score is None or score >= CLOSEST_BELOW:
        return []
    for key, step in ((target.get('next_steps') or {}).get('actions') or {}).items():
        if key.split(':', 1)[0].rsplit('.', 1)[0] == area and step.get('kind') != 'start':
            return [{'text': x['text'], 'sources': x.get('sources') or []}
                    for x in (step.get('have') or []) + (step.get('related') or [])][:MAX_CARD_ITEMS]
    return []


def institution_word(profile):
    """How the card's verdict names the institution: "university" or "college" from its profile, else "institution"."""
    kind = ' '.join(str((profile or {}).get(k) or '') for k in ('institution_type', 'type', 'name')).lower()
    if 'universit' in kind:
        return 'university'
    if 'college' in kind:
        return 'college'
    return 'institution'


# ------------------------------------------------------------------ checks

QUOTED = re.compile(r'[\u201c"]([^\u201d"]{3,})[\u201d"]|\u2018([^\u2019]{3,})\u2019')
NUMBER = re.compile(r'\d+(?:[.,]\d+)*')
NUMBER_WORDS = re.compile(r'\b(two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|'
                          r'forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|dozen|lakh|crore)s?\b', re.I)
PERCENT = re.compile(r'%|\bper ?cent\b', re.I)
#: Results-3 (walkthrough audit, 4 Dec 2026): "… lists an AI-assisted BOT for diagnosis on the same page" as the reason a
#: funding decision was in place. Being near something is not evidence of it.
SAME_PAGE = re.compile(r'\b(?:on|in) the same (?:page|passage|document|list)\b', re.I)
OVERCLAIM = re.compile(r'\b(fully|completely|entirely)\b', re.I)
WIDENING = re.compile(r'\b(?:every|all|each)\s+(?:of\s+(?:the|its|your)\s+)?(?:department|student|faculty|teacher|staff|'
                      r'programme|program|course|classroom|school|campus|discipline)s?\b|\b(?:institution|college|'
                      r'university|campus)-wide\b|\b(?:whole|entire)\s+(?:college|institution|university|campus)\b|'
                      r'\bacross\s+the\s+(?:college|institution|university|campus)\b', re.I)
THIRD_PERSON = re.compile(r'\bthe (?:institution|college|university)(?:\'s)?\b', re.I)
SECOND_PERSON = re.compile(r'\b(?:you|your|yours)\b', re.I)
MACHINERY = re.compile(r'AIQIF|\bC\d\.\d|\bpacket|\brubric|\bcondition[_ ]id|\b[FAO]\d\b')


def _norm(text):
    return re.sub(r'\s+', ' ', (text or '').replace('\u2019', "'").replace('\u2018', "'")).strip().lower()


def _clean(entry):
    return {f: re.sub(r'\s+', ' ', str((entry or {}).get(f) or '')).strip() for f in FIELDS}


def _cut_off(span):
    """A quoted span a reader can't make sense of (26 Nov): it stops on a word that needs more after it ("The firewall is
    upgraded to") or starts mid-sentence. The quotation check in presentation.unreadable, for a few quoted words."""
    from .presentation import _STOP_END
    t = re.sub(r'\s+', ' ', span).strip().rstrip(',;:')
    return bool(_STOP_END.search(t)) or (len(t.split()) > 3 and bool(re.match(r'[a-z]', t)) and
                                         not re.match(r'(?:e-|i[A-Z])', t))


def _spans(value):
    return [a or b for a, b in QUOTED.findall(value)]


def _scope(requirements, *, extra=''):
    """What a field may draw on: the numbers, words and quotations of these requirements only (their text, parts,
    quotations and document labels), never ids or codes."""
    texts, labels, quotes = [], [extra], []
    for r in requirements:
        texts += [r['requirement']] + [p['asks'] for p in r['parts']] + list(r['still_missing'])
        texts += [r.get('label') or '', r.get('standard') or '']
        for q in r['quotations']:
            texts.append(q['text'])
            labels.append(q['document'])
            quotes.append(_norm(q['text']))
    text = ' '.join(texts)
    # A number in a document's name or page counts only where it is written as that name or page ("SSR 2024",
    # "page 3"), so a page number cannot license an invented "3 workshops".
    names = {_norm(re.sub(r', page \d+$', '', label)) for label in labels if label}
    pages = {m for label in labels for m in re.findall(r', page (\d+)$', label or '')}
    return {'numbers': {n.replace(',', '') for n in NUMBER.findall(text)}, 'text': _norm(' '.join([text] + labels)),
            # The same with its capitals, for the names check (grounding.names_not_in), which pairs abbreviations.
            'raw': ' '.join([text] + [label for label in labels if label]),
            'quotes': quotes, 'names': sorted((n for n in names if n), key=len, reverse=True), 'pages': pages,
            'full': bool(requirements) and all(r['result'] == EVIDENCED for r in requirements)}


def _loose(text):
    """Lower case, punctuation as spaces: "criteria 6 - h" and "Criteria 6 (h)" match."""
    return ' '.join(re.sub(r'[^0-9a-z]+', ' ', _norm(text)).split())


def _numbers_outside_names(value, scope):
    text = _loose(value)
    for name in sorted({_loose(n) for n in scope.get('names', []) if _loose(n)}, key=len, reverse=True):
        text = re.sub(rf'(?<![0-9a-z]){re.escape(name)}(?![0-9a-z])', ' ', text)
    text = re.sub(r'\bpages? (\d+)', lambda m: ' ' if m.group(1) in scope.get('pages', ()) else m.group(0), text)
    # _loose turned "2.5" into "2 5": read numbers back from the original where they survive outside names
    kept = set(text.split())
    return [n for n in NUMBER.findall(value) if all(part in kept for part in re.split(r'[.,]', n))]


def _framework_words():
    """The framework's own names (pillars, dimensions), which any text may use."""
    from . import glossary
    return ' '.join(list(glossary.pillars().values()) + list(glossary.dimensions().values()))


#: The fields that state what the documents show. "looked" describes the standard and "next_step" recommends, so a
#: wide scope ("each faculty member") or "fully" there is not a claim about the institution (run 4, 1 Dec 2026).
CLAIM_FIELDS = ('found', 'text')


def _check(where, entry, scope, errors):
    for field in FIELDS:
        value = entry[field]
        if len(value) > MAX_FIELD_CHARS:
            errors.append(f'{where}: {field} is too long.')
        if MACHINERY.search(value):
            errors.append(f'{where}: {field} mentions codes or internal terms; write plain English.')
        if PERCENT.search(value):
            errors.append(f'{where}: {field} gives a percentage; the report shows the score.')
        for number in _numbers_outside_names(value, scope):
            if number.replace(',', '') not in scope['numbers']:
                errors.append(f'{where}: {field} has the number {number}, which is not in its input.')
        for word in NUMBER_WORDS.findall(value):
            if not re.search(rf'\b{word}s?\b', scope['text']):
                errors.append(f'{where}: {field} writes the number "{word}", which is not in its input.')
        for phrase in WIDENING.findall(value) if field in CLAIM_FIELDS else ():
            if _norm(phrase) not in scope['text']:
                errors.append(f'{where}: {field} says "{phrase}", wider than its quotations show.')
        if field in CLAIM_FIELDS:
            # 1 Dec 2026: the names check the next steps had, for what the explanations say was found; an
            # abbreviation and its full name count as one (grounding.py).
            for name in names_not_in(value, scope.get('raw', ''), allowed=_framework_words()):
                errors.append(f'{where}: {field} names "{name}", which is in none of its quotations.')
            if not scope['full']:
                for word in strong_words(value, scope.get('raw', '')):
                    errors.append(f'{where}: {field} says "{word}", more than a requirement only partly in place '
                                  'carries. Say plainly what is in place and what is not ("has begun", "in part"); '
                                  'do not soften it with "appears" or "may".')
        for span in _spans(value):
            if not any(_norm(span) in q for q in scope['quotes']):
                errors.append(f'{where}: {field} quotes words that are not in its quotations.')
            elif _cut_off(span):
                errors.append(f'{where}: {field} quotes "{span}", which stops mid-phrase; quote a whole phrase or '
                              'say it in your own words.')
        if field == 'found' and SAME_PAGE.search(value):
            errors.append(f'{where}: found rests on what is "on the same page"; say what the documents show that '
                          'meets the standard, or say what is in place and what is not.')
        if field in CLAIM_FIELDS and not scope['full'] and OVERCLAIM.search(value):
            errors.append(f'{where}: {field} says fully, completely or entirely, but not everything is in place.')
        errors += vocabulary_problems(f'{where}: {field}', value, allowed=' '.join(scope['quotes']))
    if not entry['text']:
        errors.append(f'{where}: text is empty.')


#: Words that say where a thing was looked for, not what it is: shared by a finding and its gap without repeating it.
_SAYING = {'documents', 'document', 'show', 'shows', 'shown', 'reviewed', 'record', 'records', 'recorded', 'place',
           'partly', 'institution', 'college', 'university', 'which', 'there', 'their', 'these', 'those', 'that',
           'this', 'with', 'from', 'into', 'also', 'have', 'been', 'were'}
_NEGATION = re.compile(r"\b(?:not|no|none|nor|without|yet|never|neither|only)\b|n't\b", re.I)


def _stems(text):
    return [w[:4] for w in re.findall(r'[a-z]+', (text or '').lower()) if len(w) > 3 and w not in _SAYING]


def restates(found, text):
    """The clause of text that only says again what found says (Results-2, walkthrough audit of 4 Dec 2026: "The
    Finance Committee reviews expenditure proposals, but the documents do not compare ..." under a finding that the
    Finance Committee reviews expenditure proposals), or ''. A clause with a negation is about what is missing and
    never counts; words compare by their first four letters ("recorded" and "records", "technology" and
    "technological")."""
    have = set(_stems(found))
    if not have:
        return ''
    for clause in re.split(r'[.;:]\s+|,\s*(?:but|while|although|though|whereas|yet)\b', text or ''):
        if _NEGATION.search(clause):
            continue
        words = _stems(clause)
        if len(words) >= 2 and sum(w in have for w in words) / len(words) >= 0.75:
            return clause.strip()
    return ''


def _summary_scope(requirements, counts, extra=''):
    scope = _scope(requirements, extra=extra)
    scope['numbers'] |= {str(v) for v in counts.values()}
    return scope


def _documents_named(value, area):
    """The documents of the area's input that a field names (longest names first, each counted once)."""
    text = ' ' + _loose(value) + ' '
    names = {d['document'] for i in area['indicators'] for d in i['documents_read']}
    names |= set(area['documents_searched']['names'])
    found = []
    for name in sorted(names, key=lambda n: len(_loose(n)), reverse=True):
        bare = _loose(re.sub(r'^the ', '', name, flags=re.I))
        bare = re.sub(r' files$', '', bare)   # "the Criteria 3 files" is named by "Criteria 3"
        if bare and f' {bare} ' in text:
            found.append(name)
            text = text.replace(f' {bare} ', ' ')
    return found


def _with_documents(scope, area, title=''):
    """Let a field name any document searched or read for the area (by name, with its pages), and use its title."""
    names = list(area['documents_searched']['names'])
    pages = set()
    for indicator in area['indicators']:
        for document in indicator['documents_read']:
            names.append(document['document'])
            pages |= {str(p) for p in document.get('pages') or []}
    scope['names'] = sorted({_norm(n) for n in names if n} | set(scope['names']), key=len, reverse=True)
    scope['pages'] = set(scope['pages']) | pages
    scope['numbers'] = set(scope['numbers']) | {str(area['documents_searched']['count'])}
    scope['text'] += ' ' + _norm(' '.join(names + [title]))
    scope['raw'] = scope.get('raw', '') + ' ' + ' '.join(names + [title])


def validate(area, output):
    """(explanations, errors) for a whole answer, findings and card together (the area entry carries the card's
    fields): validate_rows, then the card. explanations: {'area', 'indicators', 'requirements'} with only the entries
    that passed; the area passes only with its card."""
    passed, errors = validate_rows(area, output)
    raw = (output or {}).get('area') or {}
    card, problems = check_card(area, raw)
    errors += problems
    passed['area'] = {**passed['area'], **card} if passed['area'] is not None and not problems else None
    return passed, errors


def _area_scope(area):
    everything = [r for i in area['indicators'] for r in i['requirements']]
    totals = {k: sum(i['counts'][k] for i in area['indicators']) for k in area['indicators'][0]['counts']} \
        if area['indicators'] else {}
    scope = _summary_scope(everything, totals)
    _with_documents(scope, area, area['name'])
    # A weak pillar's card is written from its step's starting points too (closest_things_on_the_card): what they
    # name ("the Plagiarism Policy") is evidence for the card (run 4's audit, 1 Dec 2026).
    closest = ' '.join(area.get('closest_things_on_the_card') or [])
    scope['raw'] = scope.get('raw', '') + ' ' + closest
    scope['text'] += ' ' + _norm(closest)
    return scope


def check_card(area, raw):
    """(card, problems) for a pillar card against the pillar's input."""
    given = {r['condition_id']: r for i in area['indicators'] for r in i['requirements']}
    return _check_card(raw or {}, area, given, _area_scope(area))


def validate_rows(area, output):
    """(explanations, errors) for the findings: every practice, every dimension, and the pillar's own summary (no
    card). explanations: {'area', 'indicators': {code: ...}, 'requirements': {cid: ...}} with only the entries that
    passed; errors: one line per problem, phrased for the retry."""
    errors, passed = [], {'area': None, 'indicators': {}, 'requirements': {}}
    given = {r['condition_id']: r for i in area['indicators'] for r in i['requirements']}
    indicator_of = {r['condition_id']: i for i in area['indicators'] for r in i['requirements']}
    seen = {}
    for item in (output or {}).get('requirements') or []:
        cid = item.get('condition_id')
        if cid in given and cid not in seen:
            seen[cid] = item
    for cid, requirement in given.items():
        if cid not in seen:
            errors.append(f'{cid}: missing.')
            continue
        item, entry, problems = seen[cid], _clean(seen[cid]), []
        ids = {q['id'] for q in requirement['quotations']}
        cited = [q for q in item.get('quote_ids') or [] if isinstance(q, str)]
        full = requirement['result'] == EVIDENCED
        credited = requirement['result'] in (EVIDENCED, PARTLY)
        lowered = 'contradicts' in requirement.get('changed_after_follow_up', '')
        if not credited and not lowered and (entry['found'] or cited):
            # 0.9: repaired, not rejected. found is never printed for a practice with no credit (run 4 on live,
            # 1 Dec 2026: Haiku described related passages here, and whole pillars fell back for it).
            entry['found'], cited = '', []
        if set(cited) - ids:
            own = ', '.join(sorted(ids, key=_quote_order)) or 'none'
            problems.append(f'{cid}: quote_ids {sorted(set(cited) - ids, key=_quote_order)} belong to other requirements; '
                            f'its own quotations are {own}.')
        if credited and requirement['quotations'] and not (set(cited) & ids):
            problems.append(f'{cid}: it is credited, so found must rest on at least one of its quotations.')
        if credited and not entry['found']:
            problems.append(f'{cid}: found is empty, but something was credited.')
        if credited and entry['found'] and requirement['quotations'] and not lowered:
            # 0.7: the report cites document and page beside the finding, so it need not name the document; it must
            # name what its quotations name (the check the card's strengths already had).
            cited_text = ' '.join(q['text'] for q in requirement['quotations'] if q['id'] in cited)
            if not _names_its_quotation(entry['found'], cited_text):
                problems.append(f'{cid}: found must name what its quotations name, in their words.')
        if entry['looked'] and len(_documents_named(entry['looked'], area)) > MAX_LOOKED:
            problems.append(f'{cid}: looked names more than {MAX_LOOKED} documents; name the most relevant.')
        processing = requirement['result'] == NOT_JUDGED
        if full and (entry['looked'] or entry['next_step']):
            entry['looked'] = entry['next_step'] = ''   # 0.9: repaired, as found above
        if not full and not processing and (not entry['next_step'] or not entry['looked'] and not lowered):
            # 0.10: filled from the checked plain text rather than losing the model's finding (C9.3.F1, run 4).
            plain = fallback_requirement(requirement, indicator_of[cid])
            entry['next_step'] = entry['next_step'] or plain['next_step']
            entry['looked'] = entry['looked'] or ('' if lowered else plain['looked'])
        scope = _scope([requirement])
        _with_documents(scope, area)
        _check(cid, entry, scope, problems)
        if requirement['result'] == PARTLY and entry['found'] and restates(entry['found'], entry['text']):
            problems.append(f'{cid}: text says again what found says ("{restates(entry["found"], entry["text"])}"); '
                            'for a requirement partly in place, text says only what is missing.')
        if any(p.startswith(f'{cid}: looked') for p in problems):
            # Fail small (1 Dec 2026): "where we looked" is not printed in the v6 reports, so a slip there clears it
            # instead of sending the practice to plain wording.
            entry['looked'] = ''
            problems = [p for p in problems if not p.startswith(f'{cid}: looked')]
        errors += problems
        if not problems:
            passed['requirements'][cid] = {**entry, 'quote_ids': cited}
    codes = {i['code']: i for i in area['indicators']}
    summaries = {}
    for item in (output or {}).get('indicators') or []:
        if item.get('code') in codes:
            summaries.setdefault(item['code'], item)
    for code, indicator in codes.items():
        if code not in summaries:
            errors.append(f'{code}: missing.')
            continue
        entry, problems = _clean(summaries[code]), []
        scope = _summary_scope(indicator['requirements'], indicator['counts'])
        _with_documents(scope, area, indicator['name'])
        _check(code, entry, scope, problems)
        verdict = _topic_verdict(code, summaries[code].get('verdict'), scope, problems)
        errors += problems
        if not problems:
            passed['indicators'][code] = {**entry, **({'verdict': verdict} if verdict else {})}
    scope = _area_scope(area)
    raw = (output or {}).get('area') or {}
    entry, problems = _clean(raw), []
    _check('area', entry, scope, problems)
    errors += problems
    if not problems:
        passed['area'] = entry
    return passed, errors


def _topic_verdict(code, value, scope, problems):
    """A key indicator's verdict (explanations-0.6): one or two sentences in the third person, no numbers, codes or
    widening beyond its quotations. Appends to problems; returns the cleaned text."""
    verdict = re.sub(r'\s+', ' ', str(value or '')).strip()
    if not verdict:   # left out: the detailed report prints the topic's plain line, and readiness warns
        return verdict
    problems += _verdict_length(code, verdict)
    if NUMBER.search(verdict) or PERCENT.search(verdict) or MACHINERY.search(verdict):
        problems.append(f'{code}: verdict carries no numbers, codes or internal terms.')
    if SECOND_PERSON.search(verdict):
        problems.append(f'{code}: the verdict is in the third person, not "you".')
    sub = []   # widening, quotations and the rest: the summaries' own check
    _check(f'{code} verdict', {'found': '', 'text': verdict, 'looked': '', 'next_step': ''}, scope, sub)
    problems += [p for p in sub if 'the institution' not in p]
    return verdict


def _verdict_length(where, verdict):
    """The verdict's limit, two sentences and MAX_VERDICT_CHARS characters, as one problem that says which was
    broken and by how much. Before 0.9 the message named only the sentences, so a retry kept two long sentences and
    failed again (run 4 on live, 1 Dec 2026: six pillar cards fell back on this alone)."""
    sentences = len(re.findall(r'[.!?](?:\s|$)', verdict))
    if len(verdict) <= MAX_VERDICT_CHARS and sentences <= 2:
        return []
    return [f'{where}: verdict is at most two sentences and {MAX_VERDICT_CHARS} characters (about '
            f'{MAX_VERDICT_WORDS} words); yours has {sentences} sentence{"s" * (sentences != 1)} and '
            f'{len(verdict)} characters. Shorten it.']


def _quote_order(qid):
    digits = re.sub(r'\D', '', str(qid))
    return (int(digits) if digits else 0, str(qid))


def _names_its_quotation(text, quotation):
    """True when a sentence names what a quotation names: two longer words in common, or a phrase quoted from it."""
    shared = {w for w in re.findall(r'[a-z]{5,}', _norm(text)) if w not in _CARD_STOP} & \
        set(re.findall(r'[a-z]{5,}', _norm(quotation)))
    return len(shared) >= 2 or any(_norm(sp) in _norm(quotation) for sp in _spans(text))


_CARD_STOP = {'which', 'their', 'there', 'these', 'those', 'about', 'other', 'under', 'within', 'shows', 'where',
              'while', 'every', 'being', 'would', 'should', 'could', 'after', 'before'}


#: Problems about one strength or gap, or about how many there are: the card can stand without them (fail small,
#: 1 Dec 2026). Anything else is about the conclusion or the verdict, and the card cannot.
_ITEM_PROBLEM = re.compile(r'^area(?::| )(?: (?:strength|gap)| at most| give two)|^area (?:strength|gap) ')


def card_core_problems(problems):
    """The problems a card cannot stand without fixing: its conclusion (headline) and verdict."""
    return [p for p in problems if not _ITEM_PROBLEM.match(p)]


def _check_card(raw, area, given, scope):
    """The area card (AREA_FIELDS): the verdict stands alone in the third person, the headline is short and has no
    numbers, every strength names something its one quotation names, every gap is about practices not shown in
    full. Returns (card, problems)."""
    problems = []
    word = area.get('institution_word') or 'institution'
    clean = lambda v: re.sub(r'\s+', ' ', str(v or '')).strip()
    verdict, headline = clean(raw.get('verdict')), clean(raw.get('headline'))
    sentences = re.split(r'(?<=[.!?])\s+', verdict)
    if len(sentences) > 2 and len(' '.join(sentences[:2])) <= MAX_VERDICT_CHARS:
        # A format slip, repaired rather than rejected (1 Dec 2026): the first two sentences stand on their own, and
        # leaving out the third adds nothing (run 4's Student AI Skills and Careers fell back on a third sentence).
        verdict = ' '.join(sentences[:2])
    if not headline.lower().startswith(f'the {word}'):
        problems.append(f'area: headline must begin "The {word}": the pillar\'s conclusion about the {word}.')
    problems += _verdict_length('area', verdict)
    if not headline or len(headline) > MAX_HEADLINE_CHARS:
        problems.append(f'area: headline is one short sentence (at most {MAX_HEADLINE_CHARS} characters).')
    if NUMBER.search(headline) or NUMBER.search(verdict):
        problems.append('area: verdict and headline carry no numbers.')
    for where, value in (('verdict', verdict), ('headline', headline)):
        if MACHINERY.search(value) or PERCENT.search(value):
            problems.append(f'area: {where} uses codes, internal terms or a percentage.')
        problems += vocabulary_problems(f'area: {where}', value, allowed=' '.join(scope['quotes']))
        for phrase in WIDENING.findall(value):
            if _norm(phrase) not in scope['text']:
                problems.append(f'area: {where} says "{phrase}", wider than its quotations show.')
        for name in names_not_in(value, scope.get('raw', ''), allowed=_framework_words() + ' ' + word):
            problems.append(f'area: {where} names "{name}", which is in none of the pillar\'s quotations.')
    strengths = []
    for n, item in enumerate((raw.get('strengths') or [])[:MAX_CARD_ITEMS + 1], 1):
        text, cid, qid = clean((item or {}).get('text')), (item or {}).get('condition_id'), (item or {}).get('quote_id')
        requirement = given.get(cid)
        quote = next((q for q in (requirement or {}).get('quotations') or [] if q['id'] == qid), None)
        if n > MAX_CARD_ITEMS:
            problems.append(f'area: at most {MAX_CARD_ITEMS} strengths.')
            break
        if requirement is None or quote is None:
            problems.append(f'area: strength {n} must cite a quotation given (condition_id and quote_id).')
            continue
        own = []
        if requirement['result'] not in (EVIDENCED, PARTLY):
            own.append(f'area: strength {n} cites a requirement with no credit.')
        shared = {w for w in re.findall(r'[a-z]{5,}', _norm(text)) if w not in _CARD_STOP} & \
            set(re.findall(r'[a-z]{5,}', _norm(quote['text'])))
        if len(shared) < 2 and not any(_norm(sp) in _norm(quote['text']) for sp in _spans(text)):
            own.append(f'area: strength {n} must name what its quotation names, in its words.')
        one = _scope([requirement])
        _with_documents(one, area)
        sub = []
        _check(f'area strength {n}', {'found': '', 'text': text, 'looked': '', 'next_step': ''}, one, sub)
        own += [p for p in sub if 'the institution' not in p]
        problems += own
        if not own:   # fail small (1 Dec 2026): a strength that fails is left out; the others stand
            strengths.append({'text': text, 'condition_id': cid, 'quote_id': qid, 'source': quote['document']})
    # Strengths are required where a practice is shown in full. Where everything is only partly shown (run 4's
    # Responsible and Safe AI, 1 Dec 2026), the model may fairly name none; the card then prints the plain
    # strengths (presentation.card_view) rather than falling back whole.
    credited = any(r['result'] == EVIDENCED and r['quotations'] for r in given.values())
    if credited and not strengths:
        problems.append('area: give two or three strengths; a requirement in this area is in place.')
    gaps = []
    for n, item in enumerate((raw.get('gaps') or [])[:MAX_CARD_ITEMS + 1], 1):
        text = clean((item or {}).get('text'))
        ids = [c for c in (item or {}).get('condition_ids') or [] if isinstance(c, str)]
        if n > MAX_CARD_ITEMS:
            problems.append(f'area: at most {MAX_CARD_ITEMS} gaps.')
            break
        if not text or not ids or any(c not in given or given[c]['result'] == EVIDENCED for c in ids):
            problems.append(f'area: gap {n} must name the requirements not in place that it is about.')
            continue
        sub = []
        _check(f'area gap {n}', {'found': '', 'text': text, 'looked': '', 'next_step': ''}, scope, sub)
        own = [p for p in sub if 'the institution' not in p]
        problems += own
        if not own:   # fail small: a gap that fails is left out
            gaps.append({'text': text, 'condition_ids': ids})
    if not gaps and any(r['result'] != EVIDENCED for r in given.values()):
        problems.append('area: give two or three gaps; not everything in this area is in place.')
    return {'verdict': verdict, 'headline': headline, 'strengths': strengths, 'gaps': gaps}, problems


# ------------------------------------------------------------------ plain fallback


def _list(items):
    items = [i for i in items if i]
    return items[0] if len(items) == 1 else ', '.join(items[:-1]) + ' and ' + items[-1] if items else ''


def _lower_first(text):
    return text[:1].lower() + text[1:] if text else text


def fallback_requirement(requirement, indicator):
    result, quotes = requirement['result'], requirement['quotations']
    found = ''
    if quotes and result == EVIDENCED and requirement.get('standard'):
        # Built from the result (1 Dec 2026): what the standard asks, which the assessment found in place, rather
        # than a raw quotation; the report cites the document and page beside it.
        found = requirement['standard'].rstrip('.') + '.'
    elif quotes and result in (EVIDENCED, PARTLY):
        found = f"Partly in place, in the {quotes[0]['document']}." if result == PARTLY else \
            f"In place, in the {quotes[0]['document']}."
    shown = [p['asks'] for p in requirement['parts'] if p['result'] == PART_SHOWN]
    if result == EVIDENCED:
        text = 'This is in place, in the documents reviewed.'
    elif result == PARTLY:
        text = ('This is partly in place' + (f': {_lower_first(_list(shown))} is shown' if shown else '') + '.')
    elif result == NOT_JUDGED:
        return {'found': '', 'text': 'This could not be checked this time; it will be checked again.', 'looked': '',
                'next_step': '', 'quote_ids': [], 'fallback': True}
    else:
        text = 'The documents reviewed do not show this.'
    if 'contradicts' in requirement.get('changed_after_follow_up', ''):
        text += ' A document submitted after the first assessment shows otherwise for part of it.'
    full = result == EVIDENCED
    documents = [d['document'] for d in indicator['documents_read'][:MAX_LOOKED]]
    looked = '' if full else (f'Every document submitted was reviewed; the closest passages were in '
                              f'{_list(documents)}.' if documents else 'Every document submitted was reviewed.')
    missing = requirement['still_missing']
    # The reports and screens put "Next step:" in front of it themselves.
    next_step = '' if full else (f'Show {_lower_first(missing[0]).rstrip(".")}.' if missing else '')
    return {'found': found, 'text': text, 'looked': looked, 'next_step': next_step,
            'quote_ids': [quotes[0]['id']] if found else [], 'fallback': True}


def fallback_summary(requirements, name):
    results = [r['result'] for r in requirements]
    full, part = results.count(EVIDENCED), results.count(PARTLY)
    rest = len(results) - full - part
    pieces = []
    if full:
        pieces.append(f"{full} {'is' if full == 1 else 'are'} in place")
    if part:
        pieces.append(f"{part} {'is' if part == 1 else 'are'} partly in place")
    if rest:
        pieces.append(f"{rest} {'is' if rest == 1 else 'are'} not found")
    return {'found': '', 'text': f"Of the {len(results)} requirements under {name}, {_list(pieces)}.",
            'looked': '',
            'next_step': 'The recommendations under each requirement show what would add most.' if rest or part else '',
            'fallback': True}


# ------------------------------------------------------------------ evidence-built text (1 Dec 2026)
# When the model's text for a pillar cannot be used after every attempt, the card is built from the run's own
# results instead of generic wording: the practices evidenced and not evidenced, by their labels and standards, and
# the documents that evidence them. It says only what the assessment decided, so it cannot invent anything; it is
# plainer than written text but specific to the institution, so the page is not left sparse.

_LEVEL_ORDER = {'F': 0, 'A': 1, 'O': 2}


def _order(requirement):
    """Foundational practices first (F, then A, then O), in rubric order."""
    cid = requirement['condition_id']
    return (_LEVEL_ORDER.get(cid.rsplit('.', 1)[-1][:1], 3), cid)


def _in_sentence(label):
    """A practice label inside a sentence: "AI ..." and other acronyms keep their capitals."""
    return label if label[1:2].isupper() else _lower_first(label)


_WORDS = ['no', 'one', 'two', 'three', 'four', 'five', 'six']


def _count(n):
    return _WORDS[n] if n < len(_WORDS) else str(n)


def evidence_strengths(payload, limit=MAX_CARD_ITEMS):
    """Strengths from the results: evidenced practices by their standard (what is in place), then partly evidenced
    ones, each with the document that evidences it."""
    rows = [r for i in payload['indicators'] for r in i['requirements'] if r['quotations']]
    full = sorted((r for r in rows if r['result'] == EVIDENCED), key=_order)
    part = sorted((r for r in rows if r['result'] == PARTLY), key=_order)
    out = []
    for r in (full + part)[:limit]:
        text = (r.get('standard') or r['label']).rstrip('.') + '.' if r['result'] == EVIDENCED \
            else f"In part: {_lower_first((r.get('standard') or r['label']).rstrip('.'))}."
        out.append({'text': text, 'condition_id': r['condition_id'], 'quote_id': r['quotations'][0]['id'],
                    'source': r['quotations'][0]['document'], 'from_evidence': True})
    return out


def evidence_gaps(payload, limit=MAX_CARD_ITEMS):
    """Gaps from the results: foundational practices not evidenced first, then those only partly evidenced. Worded
    so that no verb has to agree with a practice's label ("Resources committed" is a plural)."""
    rows = [r for i in payload['indicators'] for r in i['requirements']]
    none = sorted((r for r in rows if r['result'] == NOT_EVIDENCED), key=_order)
    part = sorted((r for r in rows if r['result'] == PARTLY), key=_order)
    # Each from the practice's standard sentence, never its label inside a sentence (3 Dec 2026).
    out = [{'text': f"The documents do not show that {_that(r)}.",
            'condition_ids': [r['condition_id']], 'from_evidence': True} for r in none]
    out += [{'text': f"The documents show only in part that {_that(r)}.",
             'condition_ids': [r['condition_id']], 'from_evidence': True} for r in part]
    return out[:limit]


def _that(requirement):
    """A practice's standard as a clause after "that": "a person or office is responsible for ..."."""
    return _lower_first((requirement.get('standard') or requirement['label']).rstrip('.'))


def evidence_card(payload):
    """A whole card from the results, for a pillar whose written card could not be used."""
    word = payload.get('institution_word') or 'institution'
    dims = [(i['name'], any(r['result'] in (EVIDENCED, PARTLY) for r in i['requirements']),
             any(r['result'] == PARTLY for r in i['requirements'])) for i in payload['indicators']]
    with_ = [_in_sentence(n) for n, has, _ in dims if has]
    without = [_in_sentence(n) for n, has, _ in dims if not has]
    partial = any(p for _, _, p in dims)
    if not with_:
        headline = f"The {word}'s documents do not yet show the requirements in this pillar."
    elif not without:
        headline = (f"The {word} has evidence in all {_count(len(dims))} indicators of this pillar"
                    + (', much of it partial.' if partial else '.'))
    else:
        rest = f"the other {_count(len(without))} indicator{'s' if len(without) != 1 else ''}"
        headline = f"The {word} has evidence in {_list(with_)}, but not in {rest} of this pillar."
        if len(headline) > MAX_HEADLINE_CHARS:
            headline = (f"The {word} has evidence in {_count(len(with_))} of the {_count(len(dims))} indicators of "
                        f"this pillar, but not in {_list(without)}.")
        if len(headline) > MAX_HEADLINE_CHARS:
            headline = f"The {word} has evidence in {_count(len(with_))} of the {_count(len(dims))} indicators of this pillar."
    rows = [r for i in payload['indicators'] for r in i['requirements']]
    pick = lambda result: [_in_sentence(r['label']) for r in sorted((r for r in rows if r['result'] == result),
                                                                     key=_order)][:2]
    full, part, none = pick(EVIDENCED), pick(PARTLY), pick(NOT_EVIDENCED)
    first = (f"Requirements in place include {_list(full)}." if full else
             f"Some requirements are partly in place: {_list(part)}." if part else '')
    second = f"The documents reviewed do not show {' or '.join(none)}." if none else ''
    verdict = ' '.join(x for x in (first, second) if x)
    if len(verdict) > MAX_VERDICT_CHARS:
        verdict = first if first and len(first) <= MAX_VERDICT_CHARS else second
    return {'headline': headline, 'verdict': verdict, 'strengths': evidence_strengths(payload),
            'gaps': evidence_gaps(payload), 'fallback': True, 'from_evidence': True}


# ------------------------------------------------------------------ a run


def next_steps_stored(run_id, event_id):
    from .next_steps import stored
    return stored(run_id, event_id)


def build_target(run):
    """What the explanations read for a completed run (provisional or final), from this database."""
    from .action_plan import build as build_plan
    event = run.events.filter(state='completed', payload__result__isnull=False).last()
    if event is None:
        raise ValueError(f'Run {run.pk} has no completed assessment.')
    inputs = run.inputs or {}
    records = event.payload.get('records') or []
    return {'run_id': str(run.pk), 'event_id': event.pk, 'rubric': inputs['rubric'], 'records': records,
            'traces': event.payload.get('traces') or [],
            'sources': {s['id']: s for s in inputs.get('sources') or []},
            'names': document_names(inputs.get('manifest')), 'groups': document_groups(inputs.get('manifest')),
            'merge': (inputs.get('second_layer') or {}).get('merge') or [],
            'institution_word': institution_word(inputs.get('profile')),
            'plan': build_plan(inputs['rubric'], records),
            # A weak area's card lists its step's starting points (closest_on_card): the writer sees them.
            'area_scores': {p['code']: p['score'] for p in
                            ((event.payload.get('result') or {}).get('documented') or {}).get('pillars') or []},
            # The overall score as the reports print it (presentation.build), for the executive summary.
            'overall_score': next((float((event.payload.get('result') or {})[k]) for k in ('score', 'exact_score', 'lower')
                                   if (event.payload.get('result') or {}).get(k) is not None), 0.0),
            'next_steps': next_steps_stored(str(run.pk), event.pk)[1]}


def card_input(payload, rows):
    """What the card writer reads (explanations-0.7): the pillar's name and definition, each dimension's verdict, and
    each practice's label, result, written finding and quotations, plus the starting points of a weak pillar."""
    from .report_projection import AREA_DEFINITIONS
    dimensions = []
    for indicator in payload['indicators']:
        written = rows['indicators'].get(indicator['code']) or {}
        practices = []
        for r in indicator['requirements']:
            done = rows['requirements'].get(r['condition_id']) or {}
            practices.append({'condition_id': r['condition_id'], 'label': r['label'], 'standard': r['standard'],
                              'result': r['result'], 'found': done.get('found', ''),
                              'quotations': r['quotations'] if r['result'] in (EVIDENCED, PARTLY) else []})
        dimensions.append({'name': indicator['name'], 'verdict': written.get('verdict', ''), 'practices': practices})
    out = {'pillar': payload['name'], 'definition': AREA_DEFINITIONS.get(payload['area'], ''),
           'institution_word': payload['institution_word'], 'dimensions': dimensions}
    if payload.get('closest_things_on_the_card'):
        out['closest_things_on_the_card'] = payload['closest_things_on_the_card']
    return out


def _ask(model, prompt, content, schema_, name, take_call, skip_error, check, retry=None, attempts=2,
         split_on_truncation=False):
    """Up to two calls: the answer, then once more with its problems listed. Returns (best, problems, calls), where
    best is what check kept across both attempts. check(response, best) -> (best, problems). retry(best, problems):
    the second call's content, when it should ask only for what is still missing or wrong (the rows); by default
    the whole input again. split_on_truncation: a reply that ran past the output allowance ends the attempts with
    every entry still to do, for the caller to ask again in smaller pieces (_repair_by_dimension), rather than
    repeating the same oversized request."""
    best, problems, calls = None, [], 0
    message = content
    for attempt in range(attempts):
        if not take_call():
            break
        if attempt and problems:
            message = retry(best, problems) if retry else json.dumps(
                {**json.loads(content), 'your_previous_answer_had_these_problems': problems[:40],
                 'instruction': 'Write the whole answer again, fixing every problem.'}, ensure_ascii=False)
        calls += 1
        try:
            response = model(prompt, message, schema_, name)
        except Exception as exc:
            from apps.extraction.exceptions import AIOutputTruncated
            if split_on_truncation and isinstance(exc, AIOutputTruncated):
                best, problems = check({}, best)   # everything not yet accepted is still to do
                break
            if skip_error is None or not skip_error(exc):
                raise
            problems = [f'request failed: {type(exc).__name__}']
            break
        best, problems = check(response, best)
        if not problems:
            break
    return best, problems, calls


def _repair_by_dimension(payload, passed, errors, model, word, take_call, skip_error, check_rows, attempts=2):
    """Ask again, one dimension at a time, for whatever is still missing or wrong after the whole-pillar requests.
    Each request carries one dimension (and the pillar's own summary while that is still missing), the entries of it
    already accepted left out, and the problems found for it. Returns (passed, errors, calls); errors are those
    still left, for the fallbacks."""
    calls = 0
    for indicator in payload['indicators']:
        code = indicator['code']
        for attempt in range(attempts):
            left = [r for r in indicator['requirements'] if r['condition_id'] not in passed['requirements']]
            if not left and code in passed['indicators'] and passed['area'] is not None:
                break
            if not left and code in passed['indicators']:
                break   # only the pillar summary is left: it is asked with the next dimension, or falls back
            if not take_call():
                return passed, errors, calls
            mine = [e for e in errors if e.split(':')[0].split(' ')[0] in
                    {code} | {r['condition_id'] for r in left} or e.startswith('area')]
            shown, _ = _still_to_write(indicator, passed)
            piece = {**payload, 'indicators': [shown]}
            content = {**piece, 'instruction': (
                'Write the area entry, this one indicator, and each requirement under requirements, one entry each, '
                'fixing every problem listed. Do not leave any out.' if left else
                'Write the area entry and this one indicator\'s summary, fixing every problem listed.') + (
                ' The requirements under accepted_practices are accepted already: write no entries for them, but base '
                'the indicator\'s summary on them.' if 'accepted_practices' in shown else '')}
            if mine:
                content['your_previous_answer_had_these_problems'] = mine[:40]
            calls += 1
            try:
                response = model(rows_prompt(word), json.dumps(content, ensure_ascii=False),
                                 schema([r['condition_id'] for r in left], [code]), 'score_explanations')
            except Exception as exc:
                from apps.extraction.exceptions import AIOutputTruncated
                if isinstance(exc, AIOutputTruncated):
                    break   # one dimension that still does not fit: its rows fall back
                if skip_error is None or not skip_error(exc):
                    raise
                break
            passed, problems = check_rows(response, passed)
            errors = problems
            if not [e for e in problems if e.split(':')[0].split(' ')[0] in {code} | {r['condition_id'] for r in left}]:
                break
    return passed, errors, calls


def _style(passed, payload):
    """Style counts over everything that passed (house_style.style_notes): kept with the text, never a rejection."""
    own = ' '.join(q['text'] for i in payload['indicators'] for r in i['requirements'] for q in r['quotations'])
    notes = {}
    texts = [v for entry in [passed['area'] or {}, *passed['indicators'].values(), *passed['requirements'].values()]
             for k, v in entry.items() if isinstance(v, str) and k not in ('source', 'condition_id')]
    texts += [x['text'] for x in (passed['area'] or {}).get('strengths') or []]
    texts += [x['text'] for x in (passed['area'] or {}).get('gaps') or []]
    for text in texts:
        add_notes(notes, style_notes(text, allowed=own))
    gaps = [x['text'] for x in (passed['area'] or {}).get('gaps') or []]
    notes['gaps_opening_no'] = int(len(gaps) > 1 and all(g.lower().startswith('no ') for g in gaps))
    return notes


def _explain_area(area, target, model, take_call, skip_error=None, verifier=None):
    """One pillar (explanations-0.7): the findings in one call, then the card in a second call from the findings that
    passed; each asked once more with its problems listed, and fallbacks for whatever still fails. take_call()
    reserves one call under the explanation's own cap (False when the cap is spent). skip_error: a test for request
    failures (a timeout, a malformed reply) that leave this pillar on the plain fallback text instead of failing the
    whole job; anything else (a spent budget, a cancelled job) still stops it."""
    payload = area_input(area, target)
    ids = [r['condition_id'] for i in payload['indicators'] for r in i['requirements']]
    codes = [i['code'] for i in payload['indicators']]
    word = payload['institution_word']

    def check_rows(response, best):
        checked, errors = validate_rows(payload, response)
        best = best or {'area': None, 'indicators': {}, 'requirements': {}}
        # Keep the best of each entry across attempts: an entry that passed once stays.
        best['requirements'].update({k: v for k, v in checked['requirements'].items() if k not in best['requirements']})
        best['indicators'].update({k: v for k, v in checked['indicators'].items() if k not in best['indicators']})
        best['area'] = best['area'] or checked['area']
        done = len(best['requirements']) == len(ids) and len(best['indicators']) == len(codes) and best['area']
        # Problems only for what is still not accepted: an entry that passed once is not asked for again.
        accepted = set(best['requirements']) | set(best['indicators'])
        return best, [] if done else [e for e in errors if e.split(':')[0] not in accepted]

    def retry_rows(best, problems):
        """The second call asks only for the entries still missing or wrong (run 4, 1 Dec 2026: asked for all 24
        practices again, Haiku left out 27 entries of Student AI Skills and Careers twice)."""
        best = best or {'area': None, 'indicators': {}, 'requirements': {}}
        rest = []
        for indicator in payload['indicators']:
            shown, left = _still_to_write(indicator, best)
            if left or indicator['code'] not in best['indicators']:
                rest.append(shown)
        return json.dumps({**payload, 'indicators': rest, 'your_previous_answer_had_these_problems': problems[:40],
                           'instruction': 'Some entries were accepted already. Write the area entry, every indicator '
                                          'given here, and every requirement under requirements, one entry each, fixing '
                                          'every problem. Do not leave any out. Requirements under accepted_practices '
                                          'are accepted already: write no entries for them, but base their '
                                          'indicator\'s summary on them.'}, ensure_ascii=False)

    passed, errors, calls = _ask(model, rows_prompt(word), json.dumps(payload, ensure_ascii=False),
                                 schema(ids, codes), 'score_explanations', take_call, skip_error, check_rows,
                                 retry=retry_rows, split_on_truncation=True)
    passed = passed or {'area': None, 'indicators': {}, 'requirements': {}}
    # Repair, dimension by dimension (3 Dec 2026, run 4: Pillar 7's whole-pillar answer left out most of its rows
    # twice, so the pillar and its card fell back to plain wording, as Student AI Skills and Careers did on 1 Dec).
    # Whatever is still missing or wrong is asked for one dimension at a time, with only that dimension's practices,
    # up to two requests each; a smaller request rarely drops entries, and each retry names its own problems.
    if errors:
        passed, errors, more = _repair_by_dimension(payload, passed, errors, model, word, take_call, skip_error,
                                                    check_rows)
        calls += more
    written_rows = bool(passed['requirements'] or passed['indicators'])   # before any fallback is filled in
    fallbacks = []
    for indicator in payload['indicators']:
        for requirement in indicator['requirements']:
            cid = requirement['condition_id']
            if cid not in passed['requirements']:
                passed['requirements'][cid] = fallback_requirement(requirement, indicator)
                fallbacks.append(cid)
        if indicator['code'] not in passed['indicators']:
            passed['indicators'][indicator['code']] = fallback_summary(indicator['requirements'], indicator['name'])
            fallbacks.append(indicator['code'])
    # 0.10 (run 4 on live, 1 Dec 2026): the card is written whether or not the pillar's own four-field summary passed.
    # The card reads the findings, not that summary, and the v6 reports print the card; C9 fell back only because its
    # summary named two numbers. A summary that failed is replaced by the plain one beneath the card.
    summary = passed['area'] or {k: v for k, v in fallback_summary(
        [r for i in payload['indicators'] for r in i['requirements']], payload['name']).items() if k != 'fallback'}
    card = None
    if written_rows:   # a pillar whose findings all failed (a failed request) gets no card: nothing to write from

        def check(response, best):
            checked, problems = check_card(payload, response)
            # Fail small (1 Dec 2026): a card whose conclusion and verdict pass keeps the strengths and gaps that
            # passed; the others are left out. Retried while anything failed, so a retry can still replace them.
            return (checked if not card_core_problems(problems) else best), problems

        card, card_errors, card_calls = _ask(model, card_prompt(word),
                                             json.dumps(card_input(payload, passed), ensure_ascii=False),
                                             card_schema(), 'score_explanations_card', take_call, skip_error, check,
                                             attempts=3)
        calls += card_calls
        errors += [f'card: {e}' for e in card_errors]
    if card is not None:
        # Strengths or gaps all left out: built from the results instead, so the card is never empty.
        credited = any(r['result'] in (EVIDENCED, PARTLY) and r['quotations']
                       for i in payload['indicators'] for r in i['requirements'])
        if not card.get('strengths') and credited:
            card = {**card, 'strengths': evidence_strengths(payload)}
        if not card.get('gaps'):
            card = {**card, 'gaps': evidence_gaps(payload)}
        passed['area'] = {**summary, **card}
    else:
        # Built from the results, not generic wording (1 Dec 2026).
        passed['area'] = {**fallback_summary([r for i in payload['indicators'] for r in i['requirements']],
                                             payload['name']), **evidence_card(payload)}
        fallbacks.append(area)
    verification = None
    if verifier is not None:
        # A second model reads the finished text beside its evidence (verify.py, 1 Dec 2026).
        from . import verify
        verification = verify.ask(verifier, verify.area_items(payload, passed),
                                  {'pillar': payload['name'], 'institution_word': word}, )
        if verify.mode() == 'repair':
            changed = set(_repair_area(payload, passed, verification, fallbacks))
            for row in verification:
                row['applied'] = row['id'] in changed
    return {'passed': passed, 'errors': errors[:40], 'calls': calls, 'fallbacks': fallbacks,
            'style': _style(passed, payload), 'verification': verification}


def explain(target, model, *, max_calls=None, concurrency=1, skip_error=None, verifier=None):
    """{'version', 'run_id', 'event_id', 'areas': {code: ...}, 'indicators': {code: ...}, 'requirements': {cid: ...},
    'fallbacks': [ids], 'calls': n}. model: the depth code's interface (system, content, schema, name) -> dict.
    concurrency: areas written side by side (the assessment's indicator concurrency in the job); the meter's
    reservations are already serialised, and each worker thread gets its own database connection. verifier: the
    model that reads the text beside its evidence (verify.py), or None; what it may change is CAPABILITY_TEXT_VERIFY."""
    import threading
    out = {'version': VERSION, 'run_id': target['run_id'], 'event_id': target['event_id'], 'areas': {},
           'indicators': {}, 'requirements': {}, 'fallbacks': [], 'calls': 0, 'errors': {}, 'style': {}}
    areas = []
    for indicator in target['rubric']['indicators']:
        if indicator.get('pillar') not in areas:
            areas.append(indicator.get('pillar'))
    lock, taken = threading.Lock(), [0]

    def take_call():
        with lock:
            if max_calls is not None and taken[0] >= max_calls:
                return False
            taken[0] += 1
            return True

    if concurrency <= 1:
        results = [_explain_area(area, target, model, take_call, skip_error, verifier) for area in areas]
    else:
        import contextvars
        from concurrent.futures import ThreadPoolExecutor
        from django.db import connections

        def run_in_thread(area):
            try:
                return _explain_area(area, target, model, take_call, skip_error, verifier)
            finally:
                connections.close_all()
        executor = ThreadPoolExecutor(max_workers=concurrency, thread_name_prefix='capability-explain')
        try:
            futures = [executor.submit(contextvars.copy_context().run, run_in_thread, area) for area in areas]
            results = [future.result() for future in futures]
        except BaseException:
            executor.shutdown(wait=False, cancel_futures=True)
            raise
        executor.shutdown(wait=True)
    for area, result in zip(areas, results):   # assembled in area order, whatever finished first
        if result['errors']:
            out['errors'][area] = result['errors']
        out['calls'] += result['calls']
        out['fallbacks'] += result['fallbacks']
        add_notes(out['style'], result.get('style') or {})
        out['areas'][area] = {**result['passed']['area'], 'closest_seen': bool(closest_on_card(area, target))}
        out['indicators'].update(result['passed']['indicators'])
        out['requirements'].update(result['passed']['requirements'])
        if result.get('verification') is not None:
            out.setdefault('verification', {})[area] = result['verification']
    # The executive summary (0.8): one call over the nine finished cards. A summary that fails its checks twice is
    # left out (page 1 then prints the code-built lines): a warning in the run's errors, never a fallback that blocks.
    out['executive'] = None
    # Since 1 Dec 2026 every card has text (written, or built from the results), so the summary is always asked for.
    if out['areas']:
        from . import executive
        summary, problems, calls = executive.write(target, out, model, take_call, skip_error)
        out['executive'], out['calls'] = summary, out['calls'] + calls
        if problems:
            out['errors']['executive'] = problems
    if out['executive'] and verifier is not None:
        from . import verify
        out.setdefault('verification', {})['executive'] = verify.ask(
            verifier, executive_items(out, target), {'what': 'the executive summary over the nine pillars'})
    if out.get('verification'):
        from . import verify
        out['verification_counts'] = verify.counts([row for rows in out['verification'].values() for row in rows])
        out['verification_mode'] = verify.mode()
    return out


def executive_items(out, target):
    """The executive summary's sentences, each with the pillars' results as its evidence: the score and rating
    tier, the card's conclusion and its gaps (verify.py checks them in report mode)."""
    from .glossary import pillars
    names = pillars()
    results = [{'pillar': names.get(code, code), 'score': round((target.get('area_scores') or {}).get(code) or 0),
                'conclusion': (card or {}).get('headline', ''),
                'gaps': [g.get('text', '') for g in (card or {}).get('gaps') or []]}
               for code, card in out['areas'].items()]
    e = out['executive'] or {}
    texts = [('E|governing', e.get('governing_sentence'))]
    texts += [(f'E|finding|{n}', f.get('text') if isinstance(f, dict) else f) for n, f in enumerate(e.get('key_findings') or [])]
    texts += [(f'E|priority|{n}', p.get('text')) for n, p in enumerate(e.get('priorities') or [])]
    return [{'id': i, 'text': t, 'evidence': results} for i, t in texts if t]


def _repair_area(payload, passed, labels, fallbacks):
    """Repair mode (verify.py): what the verifier found overstated or unsupported, corrected where its correction
    passes the writer's own checks, else left out or put on the evidence-built text. Returns the ids changed."""
    fixes = {row['id']: row for row in labels if row['label'] in ('overstated', 'unsupported')}
    if not fixes:
        return []
    applied = []
    reqs = {r['condition_id']: (r, i) for i in payload['indicators'] for r in i['requirements']}
    for key, row in fixes.items():
        kind, ref, field = (key.split('|') + ['', ''])[:3]
        if kind == 'R' and ref in passed['requirements'] and ref in reqs:
            requirement, indicator = reqs[ref]
            entry, problems = {**passed['requirements'][ref], field: row['correction']}, []
            if row['correction']:
                scope = _scope([requirement])
                _with_documents(scope, payload)
                _check(ref, entry, scope, problems)
            if row['correction'] and not problems:
                passed['requirements'][ref] = entry
            else:
                passed['requirements'][ref] = fallback_requirement(requirement, indicator)
                if ref not in fallbacks:
                    fallbacks.append(ref)
            applied.append(key)
        elif kind == 'T' and ref in passed['indicators']:
            entry = dict(passed['indicators'][ref])
            entry.pop('verdict', None)   # the topic prints its plain line instead
            if row['correction']:
                indicator = next(i for i in payload['indicators'] if i['code'] == ref)
                scope = _summary_scope(indicator['requirements'], indicator['counts'])
                _with_documents(scope, payload, indicator['name'])
                verdict = _topic_verdict(ref, row['correction'], scope, problems := [])
                if verdict and not problems:
                    entry['verdict'] = verdict
            passed['indicators'][ref] = entry
            applied.append(key)
    card_keys = [k for k in fixes if k.split('|')[0] in ('C', 'S', 'G')]
    area = passed.get('area') or {}
    if card_keys and area.get('verdict') and not area.get('fallback'):
        raw = {'headline': area.get('headline', ''), 'verdict': area.get('verdict', ''),
               'strengths': [dict(s) for s in area.get('strengths') or []],
               'gaps': [dict(g) for g in area.get('gaps') or []]}
        drop = {'strengths': set(), 'gaps': set()}
        for key in card_keys:
            kind, ref = key.split('|')[:2]
            correction = fixes[key]['correction']
            if kind == 'C':
                raw[ref] = correction   # empty: the card cannot stand, and is built from the results below
            else:
                group = 'strengths' if kind == 'S' else 'gaps'
                if correction and int(ref) < len(raw[group]):
                    raw[group][int(ref)]['text'] = correction
                else:
                    drop[group].add(int(ref))
        for group in drop:
            raw[group] = [x for n, x in enumerate(raw[group]) if n not in drop[group]]
        checked, problems = check_card(payload, raw)
        if card_core_problems(problems):
            passed['area'] = {**{k: v for k, v in area.items() if k not in AREA_FIELDS}, **evidence_card(payload)}
            if payload['area'] not in fallbacks:
                fallbacks.append(payload['area'])
        else:
            if not checked.get('strengths') and any(r['result'] in (EVIDENCED, PARTLY) and r['quotations']
                                                    for r, _ in reqs.values()):
                checked['strengths'] = evidence_strengths(payload)
            if not checked.get('gaps'):
                checked['gaps'] = evidence_gaps(payload)
            passed['area'] = {**area, **checked}
        applied += card_keys
    return applied


def import_cards(target, base, cards, written_by):
    """Area cards written outside the product (for example while the model keys are unavailable), on top of a
    stored payload's requirement, topic and area text: each card goes through the same checks as the model's
    (_check_card) against this run; a card that fails, or an area with none, keeps the area on the plain fallback, so
    the reports stay a draft for it (publication.readiness). Returns (payload, problems by area)."""
    out = {'version': VERSION, 'run_id': target['run_id'], 'event_id': target['event_id'],
           'areas': {}, 'indicators': dict(base.get('indicators') or {}),
           'requirements': dict(base.get('requirements') or {}), 'fallbacks': list(base.get('fallbacks') or []),
           'calls': 0, 'errors': {}, 'written_by': written_by,
           'base_version': base.get('version')}
    problems = {}
    areas = list(dict.fromkeys(i.get('pillar') for i in target['rubric']['indicators']))
    topics_wrong = {}
    for area in areas:
        topic_problems = []
        area_text = dict((base.get('areas') or {}).get(area) or {})
        for key in AREA_FIELDS:
            area_text.pop(key, None)
        card = cards.get(area)
        if not area_text or area_text.get('fallback'):
            problems[area] = ["the area's own text is on plain wording: write the explanations with the model"]
        elif card is None:
            problems[area] = ['no card was given']
        else:
            given_area = area_input(area, target)
            given = {r['condition_id']: r for i in given_area['indicators'] for r in i['requirements']}
            everything = [r for i in given_area['indicators'] for r in i['requirements']]
            totals = {k: sum(i['counts'][k] for i in given_area['indicators'])
                      for k in given_area['indicators'][0]['counts']}
            scope = _summary_scope(everything, totals)
            _with_documents(scope, given_area, given_area['name'])
            checked, errors = _check_card(card, given_area, given, scope)
            # Topic verdicts (explanations-0.6), checked like the model's; one that fails is left out (the detailed
            # report then prints the topic's plain line) and reported.
            for indicator in given_area['indicators']:
                code, wrong = indicator['code'], []
                text = (card.get('topics') or {}).get(code)
                if text is None:
                    continue
                one = _summary_scope(indicator['requirements'], indicator['counts'])
                _with_documents(one, given_area, indicator['name'])
                verdict = _topic_verdict(code, text, one, wrong)
                if wrong:
                    topic_problems.extend(wrong)
                elif code in out['indicators']:
                    out['indicators'][code] = {**out['indicators'][code], 'verdict': verdict}
            if errors:
                problems[area] = errors
            else:
                area_text.update(checked)
        if area in problems:
            area_text['fallback'] = True
            if area not in out['fallbacks']:
                out['fallbacks'].append(area)
        else:
            area_text.pop('fallback', None)
            out['fallbacks'] = [f for f in out['fallbacks'] if f != area]
        if topic_problems:
            topics_wrong[area] = topic_problems
        area_text['closest_seen'] = bool(closest_on_card(area, target))
        out['areas'][area] = area_text
    out['errors'] = {**problems, **{f'{a} topics': p for a, p in topics_wrong.items()}}
    return out, out['errors']


def latest(run):
    """The newest explanations stored for a run's current completed assessment, or None."""
    from apps.scoring.models import CapabilityExplanation
    # The id only: the completed payload is about 40 MB with its traces.
    event_id = run.events.filter(state='completed', payload__result__isnull=False).values_list('pk', flat=True).last()
    if event_id is None:
        return None
    row = CapabilityExplanation.objects.filter(run=run, event_id=event_id).order_by('-created_at').first()
    return row.payload if row else None


def attach(assessment, explanations, closed=False):
    """A copy of an assessment payload (records, result) with explanations attached where the front end reads them:
    records[].explanation, result.indicators[].explanation, result.documented.indicators[] and .pillars[]."""
    if not explanations:
        return assessment
    from .reserve import follow_up_note
    public = lambda e: {k: e.get(k) or None for k in FIELDS} if e else None

    def for_record(r):
        e = public(explanations['requirements'].get(r.get('condition_id')))
        # The credit held for follow-up answers (reserve.py); written here, not by the model; closed: the follow-up
        # stage is closed.
        note = follow_up_note(r, closed=closed)
        return {**e, 'follow_up': note} if e and note else e
    def for_indicator(code):
        # The topic's verdict (explanations-0.6) travels with it; a summary on plain wording is marked so.
        e = explanations['indicators'].get(code)
        out_e = public(e)
        if out_e is not None:
            out_e.update({'verdict': e.get('verdict') or None, 'fallback': bool(e.get('fallback'))})
        return out_e
    out = dict(assessment)
    out['records'] = [{**r, 'explanation': for_record(r)} for r in assessment.get('records') or []]
    result = dict(assessment.get('result') or {})
    if result.get('indicators'):
        result['indicators'] = [{**i, 'explanation': for_indicator(i.get('code'))} for i in result['indicators']]
    documented = result.get('documented')
    if isinstance(documented, dict):
        documented = dict(documented)
        documented['indicators'] = [{**i, 'explanation': for_indicator(i.get('code'))}
                                    for i in documented.get('indicators') or []]
        def for_area(code):
            e = explanations['areas'].get(code)
            out_e = public(e)
            if out_e is not None:
                out_e.update({k: e.get(k) for k in AREA_FIELDS if e.get(k)})
                out_e['fallback'] = bool(e.get('fallback'))
                out_e['closest_seen'] = bool(e.get('closest_seen'))
            return out_e
        documented['pillars'] = [{**p, 'explanation': for_area(p.get('code'))} for p in documented.get('pillars') or []]
        result['documented'] = documented
    if explanations.get('executive'):
        result['executive_summary'] = explanations['executive']
    out['result'] = result
    out['explanations_version'] = explanations.get('version')
    return out
