"""The readiness picture for people: what the leadership and detailed reports show (Vijay and Siddharth, 23 Nov).

One function, build(), turns a report payload (report_views.CapabilityReportView) into a plain view: the readiness
level with its stars, the nine areas each with its own stars, strengths quoted from the college's own documents, the
areas to focus on, what the next level takes, and a short list of actions. No model calls, no internal terms: the
templates print what this returns. The front end's workspace/useResult.ts shapes the screens the same way.

Design: claude/ai-ready-leadership-report-design.md (AI Readiness project).
"""
import math
import re
from functools import lru_cache

from .action_plan import LEVEL_MEANINGS, tier_for, tiers
from . import glossary
from .report_projection import AREA_DEFINITIONS, AREA_TITLES, PILLARS, TOPIC_DEFINITIONS

STAGE_ORDER = {'F': 0, 'A': 1, 'O': 2}

#: "How the score works" (claude/ai-ready-how-the-score-works-4-dec.md, section 1), word for word: the one box the site
#: (Help, Overview, Results) and both reports print, so they cannot drift (Global-1, Global-2, Detailed-2). Each
#: report's "Approach and limitations" prints it in full.
SCORE_BOX = [
    'Each area has four indicators, and each indicator has six requirements: two for Foundations (it is set up), two '
    'for In practice (it is being used) and two for Results (its results are reviewed).',
    'A requirement in place earns full credit. A requirement partly in place earns part of the credit, depending on how '
    'much of it the documents show. A requirement not found earns nothing.',
    'An indicator\u2019s score is the credit its six requirements earn, out of 100. Each requirement is worth about 17 '
    'points of its indicator.',
    'An area\u2019s score combines its four indicators, and the overall score combines all 36. Most indicators count in '
    'full. Eight come in four pairs that cover overlapping ground, and each of those counts half, so nothing is counted '
    'twice. Areas 3, 5, 6 and 8 hold such indicators, so they count for a little less in the overall score than the '
    'other five.',
    'At Stage 1, a quarter of the credit for each requirement in place is held until a follow-up answer, with a '
    'document, shows how widely and how regularly it is done. A requirement that is nearly in place has a smaller part '
    'held.',
    'Scores are rounded to whole numbers, and the rating tier follows the rounded score.',
]
#: The box's two-sentence form, where space is short (report page 2's note, the detailed report's page 1).
SCORE_SHORT = ('An area\u2019s score is the credit its requirements earn, out of 100: full credit for each requirement in '
               'place, part credit for each partly in place.')
SCORE_SHORT_STAGE1 = ('At Stage 1 a quarter of the credit for each requirement in place is held until the follow-up '
                      'answers confirm it.')
#: The four pairs of half-weight indicators, named as the note names them (credit_groups.SHARED_GROUPS).
HALF_PAIR_NAMES = {'literacy_provision': 'AI learning provided to students', 'student_ai_projects': 'student AI projects',
                   'learning_compute': 'computing for learning', 'career_pathways': 'career pathways'}
STAGE_WORDS = {'F': 'Foundation', 'A': 'In use', 'O': 'Results'}


def short_source(text):
    """A source as the reports print it, in the site's one style (Global-10; frontend-new utils/practices.plainSource):
    "Self-Study Report, pages 140 and 141", never "p." or "pp.", each document named once with its pages together; and
    an acronym dropped where the words after it spell it out ("AQAR Annual Quality Assurance Report" -> "Annual Quality
    Assurance Report"). Text it cannot read as a list of sources comes back with only "p."/"pp." spelled out."""
    text = re.sub(r',\s*pp\.\s*', ', pages ', re.sub(r',\s*p\.\s*', ', page ', str(text or '').strip()))
    pieces = re.split(r';\s*|(?<=\d),\s+(?=[A-Z][^,]*,\s*pages?\s)', text) if text else []
    by_doc = {}
    for piece in pieces:
        found = re.match(r'^(.*?),\s*pages?\s+(.+)$', piece)
        if not found:
            return _drop_acronym(text)
        pages = by_doc.setdefault(_drop_acronym(found.group(1).strip()), [])
        for page in (x.strip() for x in re.split(r'\s*(?:,|\band\b|&)\s*', found.group(2))):
            if page and page not in pages:
                pages.append(page)
    out = []
    for doc, pages in by_doc.items():
        pages = sorted(pages, key=lambda x: int(x) if x.isdigit() else 10 ** 9)
        out.append(f'{doc}, page {pages[0]}' if len(pages) == 1
                   else f"{doc}, pages {', '.join(pages[:-1])} and {pages[-1]}")
    return '; '.join(out)


def _drop_acronym(text):
    words = text.split(' ')
    if len(words) > 2 and words[0].isupper() and len(words[0]) >= 2 and words[0].isalpha():
        initials = ''.join(w[0] for w in re.split(r'[\s-]+', ' '.join(words[1:])) if w)
        if initials.upper().startswith(words[0]):
            return ' '.join(words[1:])
    return text


def _version_number(methodology):
    """The assessment standard's version for the reader: "0.3" from "AIQIF-CAP-0.3"."""
    found = re.search(r'(\d+(?:\.\d+)+)\s*$', str(methodology or ''))
    return found.group(1) if found else ''


NUMBER_WORDS = ['No', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine']


def _priorities_lead(n):
    """"Three priorities come", "One priority comes": the opening of the priorities title (glossary priorities_title:
    "... first on the way to the next rating tier"; 4 Dec 2026, Overview-5: they do not by themselves "stand between"
    the institution and the tier)."""
    return f"{NUMBER_WORDS[n]} priorit{'y comes' if n == 1 else 'ies come'}"


def indicator_weights():
    """{indicator code: 1 or 0.5}: an indicator in one of the four shared credit groups counts half (credit_groups)."""
    from .credit_groups import SHARED_GROUPS
    return {code: 0.5 for code in SHARED_GROUPS}


def pillar_shares(areas):
    """Each pillar's share of the overall score, grouped as the approach note prints it (how-the-score-works note,
    section 1): [{'pillars': '1, 2, 4, 7, 9', 'share': '12.5%', 'each': True}, ...], largest share first. Worked out
    from the indicator weights, so it follows credit_groups rather than a copy of the table."""
    half = indicator_weights()
    weight = {a['number']: sum(half.get(t['code'], 1.0) for t in a['subareas']) for a in areas}
    total = sum(weight.values()) or 1.0
    groups = {}
    for number in sorted(weight):
        groups.setdefault(round(100 * weight[number] / total, 1), []).append(number)
    return [{'pillars': ', '.join(str(n) for n in numbers), 'share': f'{share:g}%', 'each': len(numbers) > 1}
            for share, numbers in sorted(groups.items(), reverse=True)]


def half_pairs(areas):
    """"3.2 and 5.1 (AI learning provided to students); ...": the four pairs of half-weight indicators by number."""
    from .credit_groups import SHARED_GROUPS
    number = {t['code']: t['number'] for a in areas for t in a['subareas']}
    pairs = {}
    for code, group in SHARED_GROUPS.items():
        if code in number:
            pairs.setdefault(group, []).append(number[code])
    order = ['literacy_provision', 'student_ai_projects', 'learning_compute', 'career_pathways']
    return '; '.join(f"{' and '.join(sorted(pairs[g], key=lambda n: [int(x) for x in n.split('.')]))} "
                     f"({HALF_PAIR_NAMES[g]})" for g in order if len(pairs.get(g) or []) == 2)


def tier_spread_title(areas):
    """Exhibit 1's action title: how the nine pillars fall across the rating tiers, highest tier first
    ("Of the nine areas, three are rated Developing and six Emerging"). The areas table keeps the earlier level names,
    not the medals (15 Dec 2026: "in overview page table dont say medal, leave as it is")."""
    from .glossary import medals
    plain = {name: m['plain'] or name for name, m in medals().items()}
    counts = {}
    for area in areas:
        name = plain.get(area['level']['name'], area['level']['name'])
        counts[name] = counts.get(name, 0) + 1
    order = [plain.get(t['name'], t['name']) for t in reversed(levels_table())]
    order = [n for n in order if n in counts]
    if len(order) == 1:
        return f"All {NUMBER_WORDS[len(areas)].lower()} areas are rated {order[0]}"
    parts = [f"{NUMBER_WORDS[counts[n]].lower()} {'is' if counts[n] == 1 else 'are'} rated {n}" if i == 0
             else f"{NUMBER_WORDS[counts[n]].lower()} {n}" for i, n in enumerate(order)]
    return f"Of the {NUMBER_WORDS[len(areas)].lower()} areas, " + ', '.join(parts[:-1]) + ' and ' + parts[-1]


def dimensions_note(areas):
    """The note under the dimension map: the strongest dimension, and how many have nothing in place."""
    topics = [t for a in areas for t in a['subareas']]
    if not topics:
        return ''
    best = max(topics, key=lambda t: t['score'] or 0)
    empty = sum(1 for t in topics if not whole(t['score'] or 0))
    note = f"Indicator {best['number']} is the strongest, at {whole(best['score'] or 0)}" if best['score'] else ''
    if empty:
        tail = (f"{NUMBER_WORDS[empty].lower() if empty < 10 else empty} indicator{'s' if empty != 1 else ''} "
                f"{'have' if empty != 1 else 'has'} nothing in place")
        note = f'{note}; {tail}' if note else tail[:1].upper() + tail[1:]
    return note + '.' if note else ''


def _level_of(condition_id):
    return STAGE_ORDER.get(condition_id.rsplit('.', 1)[-1][:1], 3)


def _credit(record):
    if record is None:
        return 0.0
    if record.get('credit') is not None:
        return float(record['credit'])
    return 1.0 if record.get('state') == 'met' else 0.0


def _counted(record):
    """The share of a requirement's credit the headline counts now (reserve.record_factor), from the record's stamps."""
    from fractions import Fraction
    from .reserve import record_factor
    try:
        return float(record_factor(record))
    except Exception:   # an unstamped or older record: nothing held
        return 1.0


def _sentence(text):
    text = re.sub(r'\s+', ' ', str(text or '')).strip()
    return text[0].upper() + text[1:] if text else ''


SHORT_QUOTE = 6   # words: a shorter quotation ("The firewall is upgraded to") tells a reader nothing


_STOP_END = re.compile(r'\b(to|of|the|a|an|and|or|for|with|in|on|from|by|at|as|that|which|is|are|was|were|has|have|'
                       r'its|their|our|this|these|between|into|under|than|such|including|other|various|several|both|each|'
                       r'all|any|some|more|e\.g)$')   # lower case: "Dr. Banushri.A" ends a name, not a sentence
_TOKEN_CODE = re.compile(r'^(?:[\d.,:/%()-]+|[A-Z]|[A-Z0-9]*\d[A-Z0-9]*|[-–—:|])$')
_METRIC_HEADING = re.compile(r'\b(?:year-?wise|during the last (?:five|5) years)\b|'
                             r'^(?:(?:Average |Total )?(?:percentage|number) of|Details of)\b', re.I)   # NAAC metric titles


def unreadable(text):
    """Why a quotation can't be printed for a reader to make sense of, or '' when it can (audit, 26 Nov). The record's
    quotations are exact text from the college's documents, which is the point of them, but extraction leaves some
    that are only shards: a sentence cut off mid-clause ("The firewall is upgraded to"), a heading ("LIST OF DOCUMENTS
    UPLOADED"), a table's header row or a row whose cells came out empty or shifted ("Cycle Info: B | Accreditation:
    2.58 | | Grade: | CGPA:"), course codes and credit columns, or the extractor's own note on a table ("[Table 1 on
    page 37 -- columns: ...]"). A filled table row ("Name of the Collaborative Skill Partners: ImaginXP") is kept."""
    t = re.sub(r'\s+', ' ', str(text or '')).strip()
    words = t.split()
    if len(words) < SHORT_QUOTE:
        return 'too short'
    if t.startswith('[') or '-- columns:' in t:
        return 'extraction note'
    letters = [c for c in t if c.isalpha()]
    if not letters:
        return 'no words'
    cells = [c.strip() for c in t.strip('|').split('|')] if '|' in t else []
    if len(cells) >= 2:
        empty = sum(1 for c in cells if not c or re.fullmatch(r'[^:]*:\s*[-–]?', c) or re.fullmatch(r'[-–]+(?::\s*[-–]+)?', c))
        mirrored = sum(1 for c in cells if ':' in c and c.split(':', 1)[0].strip() == c.split(':', 1)[1].strip())
        # A row with a whole sentence in it reads as that sentence ("Dr.M.Ramprabha: | Two Days Workshop on ...").
        if (empty * 3 >= len(cells) or mirrored) and max(len(c.split()) for c in cells) < 12:
            return 'table row with empty or shifted cells'
    tokens = [w for w in re.split(r'[\s|]+', t) if w]
    if tokens and sum(1 for w in tokens if _TOKEN_CODE.match(w)) * 2 > len(tokens):
        return 'mostly codes and numbers'
    caps = sum(c.isupper() for c in letters) / len(letters)
    if caps > 0.7 and len(words) <= 8 and not cells:
        return 'heading'
    if not cells and re.match(r'[a-z]', t):
        return 'starts mid-sentence'
    if not cells and not re.search(r'[.!?)\u201d"]$', t):
        if t.count('(') > t.count(')'):
            return 'cut off mid-sentence'
        if _STOP_END.search(t.rstrip(',;:')) or re.search(r',\s*\w+$', t) or t.endswith((':', ',', ';')):
            return 'cut off mid-sentence'
        if _METRIC_HEADING.search(t) and not re.search(r'\d', t):
            return 'heading'
    return ''


def evidence_in(cites, pages, limit=3):
    """Where a practice's evidence is, for the detailed report's "Evidence found in" line (26 Nov: the report cites the
    document and page instead of printing the quotation): each document once, its pages together, in the order the
    citations come; at most `limit` documents. Unknown pages are left out."""
    by_doc = {}
    for c in cites or []:
        label = pages.get(str(c.get('source_id')))
        if not label:
            continue
        doc, _, page = label.rpartition(', page ')
        doc = doc or label
        got = by_doc.setdefault(doc, [])
        if page and page not in got:
            got.append(page)
    out = []
    for doc, got in list(by_doc.items())[:limit]:
        nums = sorted(got, key=lambda p: (not p.isdigit(), int(p) if p.isdigit() else 0, p))
        out.append(doc if not nums else f"{doc}, page {nums[0]}" if len(nums) == 1 else
                   f"{doc}, pages {', '.join(nums[:-1])} and {nums[-1]}")
    return out


_RESULT_WORDS = re.compile(r'^(?:this (?:requirement|practice) is |it is )?(?:shown in full|partly shown|not yet shown|'
                           r'not shown|partly evidenced|not evidenced|evidenced|partly in place|in place|'
                           r'not found)\s*[,.;:]?\s*'
                           r'(?:(?:as|because|since|so)\b\s*)?', re.I)


def _why(text):
    """The written explanation of a partly credited practice, without its opening result words ("Partly shown, as
    annual assessments exist, but ..." reads "Annual assessments exist, but ..."): the report's badge already says
    it. Empty when nothing is left."""
    t = _RESULT_WORDS.sub('', re.sub(r'\s+', ' ', str(text or '')).strip()).strip()
    return t[:1].upper() + t[1:] if len(t.split()) >= 4 else ''


#: The record kinds as a reader sees them (1 Dec 2026): the depth spec's phrases are the assessors' shorthand
#: ("AQAR outcome section", "access-control SOP"), also used by the follow-up questions, so the report spells them out
#: here and says "responsible" for "owner". Run 4's detailed report printed "AQAR" in a "Records" cell.
READER_RECORDS = {
    'AICTE-approved programme in AI and ML':
        'programme in AI and machine learning approved by the All India Council for Technical Education (AICTE)',
    'AQAR or NAAC self-study report narrative': 'Annual Quality Assurance Report or Self-Study Report narrative',
    'AQAR outcome section': 'outcome section of the Annual Quality Assurance Report',
    'administrative staff training list in the AQAR':
        'administrative staff training list in the Annual Quality Assurance Report',
    'NPTEL or ATAL FDP course page': 'course page of an online faculty development programme (such as NPTEL or ATAL)',
    'course exit survey or CO-PO attainment review': 'course exit survey or review of course and programme outcomes',
    'marked assessments or CO attainment sheet': 'marked assessments or course outcome attainment sheet',
    'course outcomes (COs) in the syllabus': 'course outcomes in the syllabus',
    'ERP module list': 'module list of the enterprise resource planning (ERP) system',
    'ERP or portal module description': 'module description of the enterprise resource planning (ERP) system or portal',
    'FDP or workshop brochure with session topics':
        'faculty development programme or workshop brochure with session topics',
    'lab or HPC facility description': 'description of a laboratory or high-performance computing facility',
    'seed fund or IPR cell policy': 'seed fund or intellectual property cell policy',
    'IQAC agenda item on regulatory updates': 'Internal Quality Assurance Cell (IQAC) agenda item on regulatory updates',
    'IQAC annual review': 'annual review by the Internal Quality Assurance Cell (IQAC)',
    'IQAC composition or order assigning the review':
        'Internal Quality Assurance Cell (IQAC) composition, or an order assigning the review',
    'IQAC or governing-body minutes': 'Internal Quality Assurance Cell (IQAC) or governing body minutes',
    'IQAC review framework with indicators': 'Internal Quality Assurance Cell (IQAC) review framework with indicators',
    'LMS activity records': 'learning management system activity records',
    'LMS or platform usage report': 'learning management system or platform usage report',
    'SOP for introducing a tool or service': 'standard operating procedure for introducing a tool or service',
    'SOP naming a human review step for an AI use':
        'standard operating procedure naming a human review step for an AI use',
    'access-control SOP': 'access-control procedure',
    'backup and recovery SOP': 'backup and recovery procedure',
    'custodian named in an order or SOP': 'the person named, in an office order or a written procedure, to keep the '
                                          'records',
    # Results-11 (walkthrough audit, 4 Dec 2026): "control" and "custodian" are consultants' words.
    'follow-up review of a revised control': 'follow-up review of a revised rule',
    'register with custodians': 'register naming who keeps each dataset or system',
    'service owner named in an order or SOP':
        'officer responsible for the service, named in an order or standard operating procedure',
    'inventory with owner column': 'inventory naming who is responsible for each item',
    'action register with owners': 'action register naming who is responsible for each action',
}


def _records_that_show(cid):
    """The kinds of record that would show a practice (the depth spec's "for example" list, also used in the
    follow-up questions), as one phrase: "a continuity or recovery exercise record"."""
    from .depth import spec
    try:
        forms = spec()['indicators'][cid.rsplit('.', 1)[0]]['conditions'][cid]['evidence_forms']
    except (KeyError, ValueError):
        return ''
    forms = [READER_RECORDS.get(f.strip(), f.strip()) for f in forms if f and f.strip()]
    if not forms:
        return ''
    text = forms[0] if len(forms) == 1 else f"{', '.join(forms[:-1])} or {forms[-1]}"
    return text[:1].upper() + text[1:]


STATUS_WORDS = {k: glossary.status(k).lower() for k in ('shown', 'partly', 'missing')}   # glossary_v1.json


def topic_line(rows):
    """A topic's plain line when its verdict is not written (explanations-0.6): the practices by status, in the
    rubric's order, named by their short labels. "Computing access is in place; usage records and fixing access
    problems are partly in place; recovery test is not found." """
    groups = {k: [r['label_short'] for r in rows if r['status'] == k] for k in ('shown', 'partly', 'missing')}
    low = lambda xs: [x[:1].lower() + x[1:] if not x[:2].isupper() else x for x in xs]
    join = lambda xs: xs[0] if len(xs) == 1 else f"{', '.join(xs[:-1])} and {xs[-1]}"
    parts = []
    for key in ('shown', 'partly'):
        if groups[key]:
            names = low(groups[key])
            parts.append(f"{join(names)} {'is' if len(names) == 1 else 'are'} {STATUS_WORDS[key]}")
    if groups['missing']:
        if not parts:
            return 'None of these requirements is found in the documents reviewed.'
        parts.append(f"{join(low(groups['missing']))} {'is' if len(groups['missing']) == 1 else 'are'} "
                     f"{STATUS_WORDS['missing']}")
    text = '; '.join(parts)
    return text[:1].upper() + text[1:] + '.'


def _readable_cite(cite, cites):
    """The citation a report prints: the chosen one, or, when its quotation can't be read on its own (unreadable),
    the most readable other quotation of the same requirement; with none, the source alone (its quotation blank)."""
    if cite is None or not unreadable(cite.get('quote')):
        return cite
    readable = [c for c in cites if c.get('quote') and not unreadable(c.get('quote'))]
    better = max(readable, key=lambda c: (quote_quality(c.get('quote'), 1), len(str(c.get('quote')))), default=None)
    return better or {**cite, 'quote': ''}


def _quote(text, limit=190):
    text = re.sub(r'\s+', ' ', str(text or '')).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    return cut[:cut.rfind(' ')] + '…'


def _first_sentences(text, count=2, limit=340):
    """The opening of an explanation, for the leadership report: at most two sentences, cut at a word."""
    text = re.sub(r'\s+', ' ', str(text or '')).strip()
    parts = re.split(r'(?<=[.!?])\s+(?=[A-Z"\u201c])', text)
    return _quote(' '.join(parts[:count]), limit)


STAGE_STEP = {0: 'Set up', 1: 'Put in use', 2: 'Measure the results'}
_SENTENCE_VERB = re.compile(r'\b(is|are|was|were|has|have|had|provides?|conducts?|offers?|organi[sz]ed|established|'
                            r'approved|completed|trained|includes?|uses?|maintains?|supports?|introduced|adopted|'
                            r'enables?|covers?|focus(es|ing)?|participated|delivered|implemented|created|set up)\b', re.I)


_AI_WORDS = re.compile(r'\b(AI|artificial intelligence|machine learning|deep learning|generative|neural)\b', re.I)


def doc_label(filename):
    """A document's name as a reader sees it, the same everywhere (explanations._readable): no extension, single
    spaces, and a file uploaded under a group named with it ("criteria 3 - b (13).pdf" is "Criteria 3 (b)")."""
    from .explanations import _readable
    return _readable(str(filename or ''))[0]


def display_quote(text, limit=190):
    """The part of a quotation a card shows: whole sentences up to the limit, else cut at a word."""
    t = re.sub(r'\s+', ' ', str(text or '')).strip()
    if len(t) <= limit:
        return t
    out = ''
    for sentence in re.split(r'(?<=[.!?])\s+', t):
        if len(out) + len(sentence) + 1 > limit:
            break
        out = f'{out} {sentence}'.strip()
    return out if len(out) >= 40 else _quote(t, limit)


def quote_quality(text, credit):
    """How well a quotation shows a strength to a reader: 0 for headings, titles and table rows; higher for a full
    sentence from a practice shown in full. Matches workspace/plain.ts on the screens."""
    t = display_quote(text)
    letters = [c for c in t if c.isalpha()]
    if len(t) < 40 or not letters or t.startswith('[') or t.count('|') >= 1 or re.match(r'^(S\.?\s?No|Sl\.?\s?No)', t, re.I):
        return 0.0
    if sum(c.isupper() for c in letters) / len(letters) > 0.5 or re.match(r'^[A-Z0-9]*\d[A-Z0-9]*\s*:', t):
        return 0.0
    score = 1.0 + (1.0 if credit >= 1 else 0.0)
    if _AI_WORDS.search(t):
        score += 1.0
    if _SENTENCE_VERB.search(t):
        score += 1.5
    if 60 <= len(t) <= 230:
        score += 0.5
    if not t.endswith('…'):
        score += 0.5
    return score


def _best_cite(cites, credit):
    """The citation to print for a requirement: the most readable one, else the first with a quotation."""
    scored = [(quote_quality(c.get('quote'), credit), i, c) for i, c in enumerate(cites) if c.get('quote')]
    if not scored:
        return None
    best = max(scored, key=lambda x: (x[0], -x[1]))
    return best[2]


def whole(value):
    """A score as the reports and the screens print it: rounded half up (62.5 prints 63, as the website's
    Math.round does; Python's round() would print 62)."""
    return int(math.floor(float(value or 0) + 0.5))


def _doc_names(payload):
    names = set()
    for d in payload.get('source_manifest') or []:
        name = re.sub(r'\s+', ' ', re.sub(r'\.[A-Za-z0-9]{2,4}$', '', str(d.get('filename') or ''))).strip()
        if len(name) >= 8:
            names.add(name)
    return sorted(names, key=len, reverse=True)


def _plain(explanation):
    """A requirement's text on the plain fallback: flagged since explanations-0.3, and recognisable in older stored
    text by its form ("Your <document>, page N records: \"...\".")."""
    return bool(explanation.get('fallback')) or bool(
        re.match(r'^Your .+, page \d+ records: "', str(explanation.get('found') or '')))


def _no_prefix(text):
    """The reports print "Next" in front of a practice's next step: an older stored fallback began "Next step:"."""
    t = re.sub(r'^\s*Next step:\s*', '', text or '')
    return t[:1].upper() + t[1:]


def clean_text(text, names):
    """Model-written explanation text, made easier to read: NAAC criterion file codes ("criteria 1 - 1.4.1") become
    plain words, and a document named again in the same passage becomes "the same document"."""
    t = re.sub(r'\s+', ' ', str(text or '')).strip()
    if not t:
        return ''
    code = r'[Cc]riteria\s+\d+\s*-\s*(?:[0-9]+(?:\.[0-9]+)*[a-z]?|[a-z])\b'
    # "Document criteria 1 - 1.4.2 notes ..." (the model naming one file): one file, so "A NAAC criterion file notes".
    t = re.sub(r'\b([Dd])ocument\s+' + code, lambda m: ('A' if m.group(1) == 'D' else 'a') + ' NAAC criterion file', t)
    t = re.sub(r'\b' + code, 'the NAAC criterion files', t)
    t = re.sub(r'(the NAAC criterion files)(,? (?:and|or) the NAAC criterion files)+', r'\1', t)
    for name in names:
        pattern = re.compile(r'(\b[Tt]he\s+)?' + re.escape(name))
        seen = [0]

        def swap(m):
            seen[0] += 1
            if seen[0] == 1:
                return m.group(0)
            start = m.start() == 0 or t[max(0, m.start() - 2):m.start()].strip() in {'.', ''}
            return ('The' if (m.group(1) or '').startswith('T') or start else 'the') + ' same document'
        t = pattern.sub(swap, t)
    return t


def _join(names):
    names = [n[0].lower() + n[1:] for n in names]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def choose_actions(result, records, areas, focus=None, total_weight=None, start_here=3):
    """What to do next: one step in every area (build brief, part B). In each key indicator the candidate is its
    first unfinished stage (at most two practices), worth the overall points they would add when shown in full. An
    area's step is its candidate at the earliest stage (the basics first), then worth the most points; on a tie, the
    key indicator with more already in place (more to build on), then rubric order. Steps run weakest area first; the first `start_here` are "Where to start". The code's
    choice, never the model's: next_steps.py writes text only for the steps chosen here."""
    if total_weight is None:
        total_weight = sum(float(i.get('weight_units') or 0) for i in result['indicators'])
    scores = {i['code']: float(i.get('score') or 0)
              for i in ((result.get('documented') or {}).get('indicators') or [])}
    best = {}
    for order, indicator in enumerate(result['indicators']):
        conditions = indicator['conditions']
        if not conditions:
            continue
        open_ = [(c, _credit(records.get(c['id']))) for c in conditions]
        open_ = [(c, cr) for c, cr in open_ if cr < 1]
        if not open_:
            continue
        first = min(_level_of(c['id']) for c, _ in open_)
        chosen = sorted([(c, cr) for c, cr in open_ if _level_of(c['id']) == first], key=lambda x: x[1])[:2]
        weight = (float(indicator.get('weight_units') or 0) / total_weight) if total_weight else 1 / max(1, len(result['indicators']))
        points = sum((1 - cr) / len(conditions) * 100 * weight for _, cr in chosen)
        area = indicator.get('pillar') or indicator['code'].rsplit('.', 1)[0]
        candidate = {'title': AREA_TITLES.get(indicator['code'], indicator.get('name', '')), 'code': indicator['code'],
                     'area_code': area, 'area': PILLARS.get(area, area), 'points': points,
                     'step': STAGE_STEP.get(first, 'Show'),
                     'conditions': [{'id': c['id'], 'text': c['text']} for c, _ in chosen]}
        # The basics first (Siddharth, 26 Nov: "finishing the basics in every area"), then the most points, then
        # the key indicator with more already in place, then rubric order.
        rank = (-first, round(points, 6), scores.get(indicator['code'], 0.0), -order)
        if area not in best or rank > best[area][0]:
            best[area] = (rank, candidate)
    area_score = {a['code']: a['score'] for a in areas}
    picked = sorted((c for _, c in best.values()), key=lambda a: (area_score.get(a['area_code'], 0.0), a['area_code']))
    for n, action in enumerate(picked):
        action['start_here'] = n < start_here
    return picked


@lru_cache(maxsize=1)
def _label_pack():
    from pathlib import Path
    import json
    return json.loads(Path(__file__).with_name('practice_labels_v1.json').read_text())


def _labels():
    return _label_pack()['conditions']


def practice_label(condition_id, text=''):
    """(label, looked_for) for a practice: the short label and the sentence that stands on its own, else the rubric's
    sentence."""
    # A requirement whose sentence changed in a later standard takes the label for its own text (alternatives.py).
    from .alternatives import choose_label
    row = choose_label(_label_pack(), condition_id, text) or {}
    return row.get('label') or _sentence(text), row.get('looked_for') or _sentence(text)


#: The reader never needs the kind's code. "Name" read as confusing (Vijay, 30 Nov 2026): "Confirm" for a step that
#: documents who is responsible for something that exists, "Establish" for one that starts from nothing.
KIND_LABELS = {'extend': 'Extend', 'name': 'Confirm', 'start': 'Establish'}
#: A card's strengths are titled "The closest things you have" below this area score: what there is barely counts.
CLOSEST_BELOW = 10
#: How many cards share a leadership report page, after page 1 (the v5 mock: two, in larger type).
CARDS_PER_PAGE = 2
NOTHING_YET = 'Nothing yet in the documents submitted'


def basics_score(result, records):
    """The overall score if the basics (the first two practices of every topic, the set-up stage) were shown in full,
    everything else as credited: "Finishing the basics in every area would bring you to about N" (Siddharth, 26 Nov).
    From the credits the documents show, before anything is held for the follow-up answers."""
    total = sum(float(i.get('weight_units') or 0) for i in result['indicators'])
    if not total:
        return 0.0
    score = 0.0
    for indicator in result['indicators']:
        conditions = indicator['conditions']
        if not conditions:
            continue
        credits = [1.0 if _level_of(c['id']) == 0 else _credit(records.get(c['id'])) for c in conditions]
        score += float(indicator.get('weight_units') or 0) / total * 100 * sum(credits) / len(conditions)
    return score


def _and(lines):
    """Two "done when" lines as one, ending in a full stop: "a policy is in force, and it sets a limit on its use."
    """
    parts = [l.strip().rstrip('.') for l in lines if l and l.strip()]
    return (', and '.join(parts) + '.') if parts else ''


def _unless_same(line, other):
    """line, or '' when it says the same as other (four in five of its words of four letters or more are in other)."""
    words = lambda t: set(re.findall(r'[a-z]{4,}', (t or '').lower()))
    mine, theirs = words(line), words(other)
    return '' if mine and len(mine & theirs) >= 0.8 * len(mine) else line


def instruction(standards):
    """A plain task's title from its practices' standards (practice_labels_v1.json "looked_for", sentences that
    stand alone): "Make sure an approved policy addresses the use of AI." Never the
    short labels, which are table headings and can read as fragments in a title ("Put in place who the resources serve",
    2 Dec 2026). Shared by the reports' plain checklist and the transformation plan's plain tasks."""
    parts = [s.strip().rstrip('.') for s in standards if s and s.strip()]
    lower = lambda s: s if s[1:2].isupper() else s[:1].lower() + s[1:]   # "AI ..." keeps its capitals
    return ('Make sure ' + ', and '.join(lower(s) for s in parts) + '.') if parts else ''


_LEADING_ARTICLE = re.compile(r'^(The|A|An)\s+(?=\S)')


def follows(phrase):
    """A noun phrase that follows "This builds on" mid-sentence: a leading article in lower case ("The IQAC's online
    appraisal system" -> "the IQAC's ..."), names and abbreviations untouched (3 Dec 2026, Harsha: "This builds on The
    list ...")."""
    phrase = (phrase or '').strip().rstrip('.')
    return _LEADING_ARTICLE.sub(lambda m: m.group(1).lower() + ' ', phrase)


def with_the(office):
    """An office as a sentence's subject: "the IT Manager", "the Internal Quality Assurance Cell (IQAC)", "the office
    responsible for ...". Every lead is an office, body or role (never a person: next_steps.PERSON), so each takes "the"."""
    office = (office or '').strip()
    if not office or re.match(r'(?i)the\s', office):
        return office[:1].lower() + office[1:] if office[:4] == 'The ' else office
    return 'the ' + office


def first_time_scale(practice_ids):
    from .transformation_plan import first_time_scale as first
    return first(practice_ids)


def step_view(action):
    """A step as the reports print it: the title, its kind, what it builds on, who leads it and when it is done."""
    owner = action.get('owner') or {}
    # The office as named; lead_suggested says it is a generic role (3 Dec 2026: screens print "Suggested lead", the
    # reports "Where no office is designated, ... should lead it"). Never a bracket glued to the name.
    lead = owner.get('name') or ''
    standards = [practice_label(r['id'], r.get('text') or '')[1]
                 for r in sorted(action.get('requirements') or [], key=lambda r: r['id'])]
    written = bool(action.get('generated'))
    title = action.get('action') if written else (instruction(standards) or action.get('title', ''))
    if written and action.get('kind') == 'start':
        builds = NOTHING_YET
    else:
        builds = action.get('builds_on') or ''
    lines = [r['done_when'] for r in sorted((r for r in action.get('requirements') or [] if r.get('done_when')),
                                            key=lambda r: r['id'])]
    # A plain title is made from the practices' standards, which are also the "done when" lines (3 Dec 2026): the
    # screens and the pillar pages then print the title alone rather than the same words twice ('done_when' is empty).
    return {'title': title, 'kind': KIND_LABELS.get(action.get('kind') or '', ''), 'builds_on': follows(builds),
            'lead': lead, 'lead_suggested': bool(lead and owner.get('suggested')), 'lead_the': with_the(lead),
            # One line per practice, in rubric order: the screens print each as its own "Done when" row.
            'done_when': lines if written else [],
            # In rubric order (F1 before F2), whatever order the step was chosen in. Every line stands alone
            # (done-when-3, 2 Dec 2026), so none is swapped for another sentence here.
            'done_when_text': _and(lines),
            'start': action.get('kind') == 'start', 'written': written, 'first_step': action.get('first_step') or '',
            'have': action.get('have') or [], 'related': action.get('related') or [],
            # Plan-6 (4 Dec 2026): the shortest time scale whose plan takes this step in, so a step beyond the chosen
            # one can say when it comes.
            'time_scale': first_time_scale([r['id'] for r in action.get('requirements') or [] if r.get('id')])}


def card_view(area, step, word):
    """An area's card: the model's verdict, strengths and gaps (explanations-0.4) where written and checked, else a
    plain fallback from the record (the reports are then a draft: publication.readiness). A weak area's strengths
    become "The closest things you have": the starting points its step was checked against."""
    exp = area.get('explanation') or {}
    # A card built from the results (explanations.evidence_card, 1 Dec 2026) prints like a written one.
    written = bool(exp.get('verdict')) and (not exp.get('fallback') or bool(exp.get('from_evidence')))
    strengths = [{'text': x['text'], 'source': short_source(x.get('source'))} for x in exp.get('strengths') or []] \
        if written else []
    if not written or not strengths:
        # A card that is not written yet names what the area has, as the gaps beside it name what it lacks, rather
        # than printing a raw quotation (Siddharth, 1 Dec 2026). It is a draft either way (publication.readiness).
        strengths = area.get('evidenced') or ([{'text': f"\u201c{area['quote']['text']}\u201d",
                                                 'source': area['quote']['source']}] if area.get('quote') else [])
    gaps = [g['text'] for g in exp.get('gaps') or []] if written else \
        [practice_label(m['id'], m.get('text') or '')[0] for m in (area.get('missing') or [])[:3]]
    title = glossary.label('strengths')
    if area['score'] < CLOSEST_BELOW:
        title = glossary.label('strengths_weak')
        if step and step['written'] and not step['start']:
            near = [{'text': x['text'], 'source': short_source(', '.join(x.get('sources') or []))}
                    for x in (step['have'] or []) + (step['related'] or [])][:3]
            strengths = near or strengths
    headline = exp.get('headline') or ''
    # Since explanations-0.7 the headline is the pillar's conclusion and must begin "The <institution word>": it leads
    # the card. Older text has a short fact there, for page 1 only.
    lead = headline if written and headline.lower().startswith(f'the {word}') else ''
    return {'written': written, 'verdict': exp.get('verdict') or area.get('summary_short') or '',
            'headline': headline, 'lead': lead, 'strengths_title': title, 'strengths': strengths[:3],
            'gaps': gaps[:3]}


def level(score):
    """The level of a score as printed: from the whole number the reader sees (39.6 prints "40", so Established), so a
    number and its level never disagree; the points to the next level are counted from it too."""
    printed = whole(score)
    band = tier_for(printed)
    to_next = max(1, whole(band['points_to_next'])) if band['next'] else 0
    return {'name': band['current'], 'stars': band['stars'], 'meaning': band['meaning'],
            'next': band['next'], 'next_stars': band['stars'] + 1 if band['next'] else None,
            'points_to_next': to_next}


#: How close (in points, on the unrounded score) a Stage 1 result must be to a tier boundary for the rating to carry
#: the boundary sentence (walkthrough decision Q1, 4 Dec 2026). The tier follows the printed score, while the held
#: points and any lowering can still move a Stage 1 score, so a result this close may settle on either side.
BOUNDARY_MARGIN = 2.0


def near_boundary(score, final):
    """{'lower': tier name, 'upper': tier name, 'boundary': n} when a Stage 1 score is within BOUNDARY_MARGIN of a
    tier boundary, else None. The site and the reports print it beside the rating as "On the line between {lower} and
    {upper}. The final result, after the follow-up questions, settles it." (how-the-score-works note, section 4)."""
    if final:
        return None
    rows = levels_table()
    value = float(score or 0)
    for below, above in zip(rows, rows[1:]):
        if abs(value - above['from']) < BOUNDARY_MARGIN:
            return {'lower': below['name'], 'upper': above['name'], 'boundary': above['from']}
    return None


def follow_up_effect(held_whole, institution=None):
    """The one sentence on what follow-up answers can do to a Stage 1 score (Global-3, walkthrough audit 4 Dec): the
    held points rounded as every score is printed ("about 5", never 4.78), and what else answers can do. Served to
    the site, the questionnaire notice and the reports so they cannot drift (how-the-score-works note, section 1).
    institution: the reports' name for the college ("the University"); the reports are written in the third person
    (Siddharth, 30 Nov and 4 Dec 2026), so they get the same sentence with the institution in place of "you"."""
    if institution:
        tail = (f'The score goes down only where a document {institution} sends shows less than was credited. '
                '"Not yet in place" never lowers it.')
        if held_whole > 0:
            held = 'About 1 point is' if held_whole == 1 else f'About {held_whole} points are'
            them = 'it' if held_whole == 1 else 'them'
            return (f'{held} held at Stage 1 for {institution}\u2019s follow-up answers to confirm. Answers with a '
                    f'document can earn {them} back, and a document for something the assessment did not find can add '
                    f'more. {tail}')
        return f'Answers with a document can add to the score. {tail}'
    tail = ('The score goes down only where a document you send shows less than was credited. '
            '"Not yet in place" never lowers it.')
    if held_whole > 0:
        held = 'About 1 point is' if held_whole == 1 else f'About {held_whole} points are'
        them = 'it' if held_whole == 1 else 'them'
        return (f'{held} held at Stage 1 for your follow-up answers to confirm. Answers with a document can earn {them} '
                f'back, and a document for something we did not find can add more. {tail}')
    return f'Answers with a document can add to the score. {tail}'


def levels_table():
    rows = tiers()
    out = []
    for i, (name, start) in enumerate(rows):
        end = rows[i + 1][1] - 1 if i + 1 < len(rows) else None
        out.append({'name': name, 'stars': i + 1, 'from': int(start), 'to': int(end) if end is not None else None,
                    'meaning': LEVEL_MEANINGS.get(name, '')})
    return out


def _spell_out_view(executive, other_steps, pillars):
    """Abbreviations spelled out on first use (grounding.spell_out, 1 Dec 2026), as the house style asks: the summary
    pages as one piece, then each pillar's block (conclusion, verdict, strengths, gaps, step) as one piece. Done here,
    on what the reports print, so it holds for written and evidence-built text alike."""
    from .grounding import spell_out

    def run(slots):
        # slots: (holder, key) pairs, read in the order the page prints them
        slots = [(h, k) for h, k in slots if h is not None and isinstance(h.get(k), str) and h.get(k)]
        for (holder, key), text in zip(slots, spell_out([h[k] for h, k in slots])):
            holder[key] = text

    page = []
    if executive:
        page.append((executive, 'governing'))
        page += [(f, 'text') for f in executive.get('finding_refs') or []]
        for p in executive.get('priorities') or []:
            page += [(p, 'title'), (p, 'text'), (p.get('step'), 'title'), (p.get('step'), 'lead')]
        executive['findings'] = [f['text'] for f in executive.get('finding_refs') or []] or executive['findings']
    page += [(o.get('step'), 'title') for o in other_steps]
    run(page)
    for area in pillars:
        card, step = area.get('card') or {}, area.get('step')
        block = [(card, 'lead'), (card, 'verdict')]
        block += [(x, 'text') for x in card.get('strengths') or [] if isinstance(x, dict)]
        gaps = card.get('gaps') or []
        holders = [{'text': g} for g in gaps]
        block += [(h, 'text') for h in holders]
        block += [(step, 'title'), (step, 'builds_on'), (step, 'lead')]
        run(block)
        if gaps:
            card['gaps'] = [h['text'] for h in holders]


def executive_view(summary, actions, overall, basics):
    """Page 1's argument from the executive summary (executive.py), or None when the run has none (page 1 then prints
    the code-built lines). Each priority carries the step that starts it, as the reports print steps."""
    if not summary:
        return None
    names = glossary.pillars()
    by_key = {a['key']: a for a in actions}
    priorities = []
    for p in summary.get('priorities') or []:
        action = by_key.get(p.get('step_id') or '')
        # title: since executive-2 (3 Dec 2026); a summary written before it has its sentence alone.
        priorities.append({'title': p.get('title') or '', 'text': p['text'],
                           'pillars': [names.get(c, c) for c in p['pillar_codes']],
                           'step': action.get('view') if action else None,
                           'area': action['area'] if action else names.get(p['pillar_codes'][0], ''),
                           'area_code': (action or {}).get('area_code') or p['pillar_codes'][0]})
    start = next((t['from'] for t in levels_table() if t['name'] == overall.get('next')), None)
    numbers = glossary.pillar_numbers()

    def refs(codes):
        nums = sorted({numbers[c] for c in codes or [] if c in numbers})
        if not nums:
            return ''
        return ('Area ' if len(nums) == 1 else 'Areas ') + (', '.join(map(str, nums[:-1])) + ' and '
                                                                 if len(nums) > 1 else '') + str(nums[-1])
    return {'governing': summary['governing_sentence'], 'findings': [f['text'] for f in summary['key_findings']],
            'finding_refs': [{'text': f['text'], 'pillars': refs(f.get('pillar_codes'))}
                             for f in summary['key_findings']],
            'priorities': priorities, 'next_tier': overall.get('next'), 'next_from': start,
            'steps': [p for p in priorities if p['step']],
            'basics_whole': whole(basics)}


def build(payload, sentences=None):
    """The view the new reports print. payload: the report payload with explanations attached. sentences: whole
    sentences for cut-off quotations (quote_context.sentences), printed in their place; none for a payload alone."""
    from .quote_context import record_whole
    assessment = payload['assessment']
    result = assessment['result']
    stage = payload.get('assessment_stage') or {}
    final = stage.get('stage') == 'final'
    score = next((float(result[k]) for k in ('score', 'exact_score', 'lower') if result.get(k) is not None), 0.0)
    records = {r['condition_id']: record_whole(r, sentences) for r in assessment['records']}
    from .explanations import document_names
    named = document_names(payload.get('source_manifest'))   # the naming rule, with clashes resolved per run
    pages = {str(p['page_id']): f"{named.get(str(d.get('document_id')), doc_label(d['filename']))}, page {p.get('number', '?')}"
             for d in payload.get('source_manifest') or [] for p in d.get('pages', [])}
    plan = (payload.get('deterministic_plan') or {}).get('priority_plan') or {}
    foundation = (payload.get('deterministic_plan') or {}).get('foundation_plan') or {}
    from . import next_steps
    not_started = frozenset(payload.get('not_started') or ())
    checklist = next_steps.checklist(result, records, not_started)
    gains = {}
    for action in plan.get('actions') or []:
        area = action.get('pillar') or action['indicator'].rsplit('.', 1)[0]
        gains[area] = gains.get(area, 0) + float(action.get('score_gain') or 0)
    documented = result.get('documented') or {}
    indicator_scores = {i['code']: i for i in documented.get('indicators') or []}

    pillars = documented.get('pillars')
    if not pillars:   # a run from before the single score: each area's share of credited requirements
        pillars = []
        for code in dict.fromkeys(i.get('pillar') or i['code'].rsplit('.', 1)[0] for i in result['indicators']):
            ids = [c['id'] for i in result['indicators'] if (i.get('pillar') or i['code'].rsplit('.', 1)[0]) == code
                   for c in i['conditions']]
            pillars.append({'code': code, 'score': round(100 * sum(_credit(records.get(c)) for c in ids) / len(ids), 2)
                            if ids else 0.0})
    total_weight = sum(float(i.get('weight_units') or 0) for i in result['indicators'])
    names = _doc_names(payload)
    areas, used_quotes = [], set()
    for pillar in pillars:
        code = pillar['code']
        indicators = [i for i in result['indicators'] if i.get('pillar') == code or i['code'].startswith(code + '.')]
        credit = counted = 0.0
        in_place = partly = 0
        candidates = []
        subareas = []
        for indicator in indicators:
            rows = []
            for condition in indicator['conditions']:
                record = records.get(condition['id'])
                cr = _credit(record)
                credit += cr
                counted += cr * (_counted(record) if record else 1.0)
                status = 'shown' if cr >= 1 else 'partly' if cr > 0 else 'missing'
                if status == 'shown':
                    in_place += 1
                elif status == 'partly':
                    partly += 1
                cites = (record or {}).get('citations') or [c for p in (record or {}).get('parts') or []
                                                            for c in p.get('citations') or []]
                cite = _readable_cite(_best_cite(cites, cr), cites)
                if cr >= 0.5:
                    for c in cites:
                        q = quote_quality(c.get('quote'), cr)
                        if q > 0 and not unreadable(c.get('quote')):
                            candidates.append((q, -_level_of(condition['id']), c))
                explanation = (record or {}).get('explanation') or {}
                label, looked_for = practice_label(condition['id'], condition['text'])
                rows.append({'id': condition['id'], 'label_short': label, 'looked_for': looked_for,
                             'text': _sentence(condition['text']), 'status': status,
                             'label': next_steps.label(condition['id'], cr, not_started),
                             # Printed alone ("Next: Done when ..."); every line stands alone (done-when-3). Left
                             # out where it would only repeat the "We looked for" line above it.
                             'done_when': _unless_same(next_steps.done_when(condition), looked_for) if cr < 1 else '',
                             'stage': STAGE_WORDS.get(condition['id'].rsplit('.', 1)[-1][:1], ''),
                             'quote': _quote(cite['quote'], 260) if cite and cr > 0 else '',
                             # The detailed report cites the documents instead of quoting them (Harsha, 26 Nov).
                             'evidence_in': evidence_in([cite] + [c for c in cites if c is not cite], pages)
                             if cite and cr > 0 else [],
                             'why': _why(explanation.get('text')) if status == 'partly' and not _plain(explanation)
                             else '',
                             'records': _records_that_show(condition['id']) if status == 'missing' else '',
                             'source': pages.get(str(cite.get('source_id')), '') if cite and cr > 0 else '',
                             # A requirement still on the plain fallback has no written finding (its fallback only
                             # restated the quotation): the quotation below says it, with its document and page.
                             'found': '' if _plain(explanation) else clean_text(explanation.get('found'), names),
                             'next_step': _no_prefix(clean_text(explanation.get('next_step'), names)),
                             'follow_up': explanation.get('follow_up') or ''})
            iscore = indicator_scores.get(indicator['code'], {}).get('score')
            exp = indicator.get('explanation') or indicator_scores.get(indicator['code'], {}).get('explanation') or {}
            subareas.append({'code': indicator['code'], 'name': AREA_TITLES.get(indicator['code'], indicator.get('name', '')),
                             'definition': TOPIC_DEFINITIONS.get(indicator['code'], ''),
                             'score': iscore, 'stars': level(iscore or 0)['stars'], 'requirements': rows,
                             'level_index': min(4, whole(iscore) // 20), 'nothing': not iscore,
                             'marks': [r['status'] for r in rows],
                             'verdict': clean_text(exp.get('verdict'), names) if exp.get('verdict') and
                             not exp.get('fallback') else '',
                             'line': topic_line(rows),
                             'summary': clean_text(' '.join(x for x in (exp.get('found'), exp.get('text')) if x), names)})
        # What the area has, by practice name with its document: the card's strengths when no written card passed its
        # checks (1 Dec 2026, in place of a raw quotation).
        evidenced = [{'text': r['label_short'], 'source': short_source(r['source'])} for s in subareas
                     for r in s['requirements'] if r['status'] == 'shown' and r['label_short']]
        evidenced += [{'text': r['label_short'], 'source': short_source(r['source'])} for s in subareas
                      for r in s['requirements'] if r['status'] == 'partly' and r['label_short']]
        quote = None
        for _, _, c in sorted(candidates, key=lambda x: (-x[0], -x[1])):
            if c['quote'] not in used_quotes:
                used_quotes.add(c['quote'])
                quote = {'text': display_quote(c['quote']), 'source': pages.get(str(c.get('source_id')), 'your documents')}
                break
        # Overall points still to gain here if all of it were shown: each key indicator's weight times what it lacks.
        room = sum(float(i.get('weight_units') or 0) / total_weight * (100 - float(indicator_scores.get(i['code'], {}).get('score') or 0))
                   for i in indicators) if total_weight else 0.0
        ratio = credit / counted if counted else 1.0
        shown = min(100.0, pillar['score'] * ratio)
        exp = pillar.get('explanation') or {}
        areas.append({'code': code, 'name': PILLARS.get(code, code), 'definition': AREA_DEFINITIONS.get(code, ''),
                      'explanation': exp, 'score': pillar['score'], 'shown': shown,
                      'held': max(0.0, shown - pillar['score']), 'level': level(pillar['score']),
                      'requirements': sum(len(i['conditions']) for i in indicators), 'in_place': in_place,
                      'partly': partly, 'quote': quote, 'evidenced': evidenced,
                      # Requirements not yet done, foundations first: the code's label and the plain "done when" line.
                      'missing': checklist.get(code, []),
                      'summary_short': _first_sentences(clean_text(exp.get('found') or exp.get('text') or '', names)),
                      'summary': clean_text(' '.join(x for x in (exp.get('found'), exp.get('text')) if x), names),
                      'points_available': round(gains.get(code, 0.0), 1), 'room': room, 'subareas': subareas})

    by_score = sorted(areas, key=lambda a: -a['score'])
    strengths = [a for a in by_score if a['score'] > 0][:3]
    focus = [a for a in sorted(areas, key=lambda a: (a['score'], -a['points_available'])) if a not in strengths][:3]
    overall = level(score)
    chosen = choose_actions(result, records, areas, focus, total_weight)
    actions = next_steps.finish(chosen, records, pages, payload.get('next_steps'), not_started)
    to_next, gathered = [], 0.0
    for action in actions:
        if len(to_next) >= 5 or (overall['next'] and gathered >= overall['points_to_next']):
            break
        to_next.append(action)
        gathered += action['points']
    reserve = result.get('depth_reserve') or {}
    held_points = float(reserve.get('still_held_points') or 0)
    # The redesigned reports (v5 mocks, 26 Nov): cards strongest first, two to a page after page 1; one step per area.
    from .explanations import institution_word
    word = institution_word(payload.get('profile'))
    by_area_step = {a['area_code']: step_view(a) for a in actions}
    ordered = sorted(areas, key=lambda a: -a['score'])
    for n, area in enumerate(ordered):
        area['step'] = by_area_step.get(area['code'])
        area['card'] = card_view(area, area['step'], word)
        area['card_page'] = 2 + n // CARDS_PER_PAGE
        area['level_index'] = min(4, whole(area['score']) // 20)
        area['confirmed'] = area['score']
        area['to_confirm'] = area['held'] if area['held'] >= 0.5 else 0.0
    # The v6 reports (mock v6, 1 Dec 2026): the pillars numbered 1 to 9 in the rubric's order on every page, each
    # dimension numbered within its pillar, evidenced practices apart from those not evidenced.
    numbers = glossary.pillar_numbers()
    for area in areas:
        area['number'] = numbers.get(area['code'], 0)
        area['not_evidenced'] = max(0, area['requirements'] - area['in_place'] - area['partly'])
        area['tier_index'] = min(4, whole(area['score']) // 20)
        area['strip'] = ['e'] * area['in_place'] + ['p'] * area['partly'] + ['n'] * area['not_evidenced']
        area['tier_marks'] = [i <= area['tier_index'] for i in range(5)]
        for n, topic in enumerate(area['subareas'], 1):
            topic['number'] = f"{area['number']}.{n}"
            # Detailed-2 (4 Dec 2026): the eight half-weight indicators say so beside their score in Exhibit 1.
            topic['half'] = indicator_weights().get(topic['code'], 1.0) < 1
            topic['evidenced'] = [r for r in topic['requirements'] if r['status'] in ('shown', 'partly')]
            topic['not_evidenced'] = [r for r in topic['requirements'] if r['status'] not in ('shown', 'partly')]
            topic['partly_count'] = sum(1 for r in topic['requirements'] if r['status'] == 'partly')
            topic['shown_count'] = len(topic['evidenced']) - topic['partly_count']
            for r in topic['requirements']:
                # One document named once with its pages together (Global-10): the sources as one merged line.
                r['evidence_short'] = [short_source('; '.join(r['evidence_in']))] if r['evidence_in'] else []
    in_order = sorted(areas, key=lambda a: a['number'])
    page_of = {a['code']: a['card_page'] for a in ordered}
    score_of = {a['code']: a['score'] for a in areas}
    for action in actions:
        action['view'] = by_area_step[action['area_code']]
        action['card_page'] = page_of.get(action['area_code'])
        action['area_score'] = score_of.get(action['area_code'], 0.0)
    basics = basics_score(result, records)
    executive = executive_view(result.get('executive_summary'), actions, overall, basics)
    if executive:
        for p in executive['priorities']:
            p['number'] = numbers.get(p['area_code'], 0)
            p['pillar_name'] = PILLARS.get(p['area_code'], p['area'])
    first = {p['area_code'] for p in (executive or {}).get('priorities') or [] if p['step']}
    other_steps = [{'number': a['number'], 'name': a['name'], 'step': a['step'], 'code': a['code']}
                   for a in in_order if a.get('step') and a['code'] not in first]
    summary_lines = []
    if ordered:
        # Nothing is "strong" at 0: then only the weakest line, which names the plainest gap.
        picks = [('Strongest', ordered[0])] if ordered[0]['score'] > 0 else []
        picks += [('Also strong', ordered[1])] if len(ordered) > 2 and ordered[1]['score'] > 0 else []
        picks += [('Weakest', ordered[-1])]
        # Without an executive summary: a short fact per line. Since explanations-0.7 the headline is the pillar's
        # whole conclusion (it leads the card instead); too long for this column, so the line names the pillar only.
        summary_lines = [{'label': l, 'area': a['name'],
                          'fact': a['card']['headline'] if len(a['card']['headline']) <= 90 else ''} for l, a in picks]
    shown_whole = whole(min(100.0, score + held_points))
    if strengths:
        summary = f"Your documents show the most in {strengths[0]['name']}"
        summary += f", followed by {strengths[1]['name']}." if len(strengths) > 1 else '.'
        if focus:
            summary += f" Focus next on {focus[0]['name']}" + (f", then {focus[1]['name']}." if len(focus) > 1 else '.')
    else:
        summary = 'Your documents show little AI-specific practice so far. The areas below show where to start.'
    routes = [{'name': r['name'], 'duration': r.get('indicative_duration', '')} for r in foundation.get('routes') or []]
    _spell_out_view(executive, other_steps, in_order)
    return {'institution': (payload.get('scope') or {}).get('institution', {}).get('assessed_name')
            or payload['profile'].get('name', ''),
            'final': final, 'stage_label': 'Final result' if final else 'Stage 1 result: from your documents',
            'score': score, 'score_whole': whole(score), 'level': overall, 'levels': levels_table(),
            'held_points': held_points, 'held_whole': whole(held_points),
            'follow_up_effect': None if final else follow_up_effect(whole(held_points)),
            # The same sentence in the reports' third person (4 Dec 2026): "the University", not "you".
            'follow_up_effect_report': None if final else follow_up_effect(
                whole(held_points), 'the ' + (word.capitalize() if word in ('university', 'college') else word)),
            'near_boundary': near_boundary(score, final),
            'held_share_text': ('a quarter' if abs(float(reserve.get('share') or 0) - 0.25) < 1e-9
                                else f"{float(reserve.get('share') or 0) * 100:g}%"),
            'shown_score': min(100.0, score + held_points),
            'areas': sorted(areas, key=lambda a: -a['score']), 'strengths': strengths, 'focus': focus,
            'actions': actions, 'raw_actions': chosen, 'actions_points': sum(a['points'] for a in actions),
            'next_steps_written': any(a['generated'] for a in actions), 'to_next': to_next,
            'where_points': sorted(areas, key=lambda a: -a['room'])[:3],
            'started': [a for a in sorted(areas, key=lambda a: -a['score']) if a['score'] > 0 or a['partly']],
            'not_started': [a for a in areas if not (a['score'] > 0 or a['partly'])], 'to_next_points': gathered, 'summary': summary,
            'routes': routes, 'requirements': sum(a['requirements'] for a in areas),
            'cards': ordered, 'card_pages': [ordered[i:i + CARDS_PER_PAGE] for i in range(0, len(ordered), CARDS_PER_PAGE)],
            'summary_lines': summary_lines, 'start_here': [a for a in actions if a.get('start_here')],
            'basics': {'score': basics, 'whole': whole(basics), 'level': level(basics)['name'],
                       'reaches_next': bool(overall['next']) and level(basics)['stars'] > overall['stars']},
            'institution_word': word, 'stage1': not final, 'executive': executive,
            # The v6 layout (1 Dec 2026).
            'pillars': in_order, 'other_steps': other_steps, 'tier_spread': tier_spread_title(areas),
            'actions_in_order': sorted(actions, key=lambda a: numbers.get(a['area_code'], 0)),
            'pillar_numbers': {a['code']: a['number'] for a in areas},
            'standard_version': _version_number(result.get('methodology')),
            'tier_marks': [i <= min(4, whole(score) // 20) for i in range(5)],
            'priority_count_word': NUMBER_WORDS[len(first)].lower(),
            # The priorities title's opening, by how many priorities the summary gave (up to three).
            'priorities_lead': _priorities_lead(len((executive or {}).get('priorities') or [])),
            'dims_note': dimensions_note(in_order),
            # How the score works (4 Dec 2026): the box, each pillar's share of the overall score and the half-weight
            # pairs, for the reports' approach note; the two-sentence form for the notes on page 1 and 2.
            'score_box': SCORE_BOX, 'score_short': SCORE_SHORT, 'score_short_stage1': SCORE_SHORT_STAGE1,
            'pillar_shares': pillar_shares(in_order), 'half_pairs': half_pairs(in_order),
            # "the University" in the reports' fixed text (mock v6); "the institution" stays lower case.
            'word_title': word.capitalize() if word in ('university', 'college') else word,
            'title': (executive or {}).get('governing') or (
                f"{(payload.get('scope') or {}).get('institution', {}).get('assessed_name') or payload['profile'].get('name', '')}"
                f" is rated {overall['name']}, at {whole(score)} out of 100."),
            'confirmed_whole': whole(score), 'shown_whole': shown_whole,
            'to_next_if_confirmed': max(0, levels_table()[min(4, overall['stars'])]['from'] - shown_whole)
            if overall['next'] else 0,
            'pages': sum(len(d.get('pages') or []) for d in payload.get('source_manifest') or []),
            'level_index': min(4, whole(score) // 20),
            # The bracket under the overall bar: from the score to the next level, or across what is to be confirmed.
            'next_note_width': (100 * overall['points_to_next'] / max(1.0, 100 - score)) if overall['next'] else 0,
            'held_note_width': 100 * min(held_points, 100 - score) / max(1.0, 100 - score),
            'in_place': sum(a['in_place'] for a in areas), 'partly': sum(a['partly'] for a in areas),
            'documents': len(payload.get('source_manifest') or []),
            'reference_period': payload.get('reference_period') or ''}


def for_screens(view):
    """What the website's Overview, Readiness areas and practices screens print: the same pieces as the reports
    (build brief: one set of pieces, so the reports and the website can't drift apart), trimmed to what they show."""
    def step(s):
        return None if not s else {k: s.get(k) for k in ('title', 'kind', 'builds_on', 'lead', 'lead_suggested', 'lead_the',
                                                        'done_when', 'done_when_text', 'start', 'written', 'first_step',
                                                        'time_scale')}
    cards = []
    # The v6 layout (1 Dec 2026): the pillars in rubric order, numbered 1 to 9, as in the reports.
    for a in view.get('pillars') or view['cards']:
        cards.append({
            'code': a['code'], 'number': a.get('number', 0), 'in_place': a['in_place'], 'partly': a['partly'],
            'not_evidenced': a.get('not_evidenced', 0), 'requirements': a['requirements'],
            'name': a['name'], 'definition': a['definition'], 'score': a['score'],
            'level': a['level']['name'], 'level_index': a['level_index'], 'to_confirm': a['to_confirm'],
            'card': a['card'], 'step': step(a.get('step')),
            # A topic's one-line definition and its verdict (or plain line), for the website's topic rows and
            # drawer (merged website design, 27 Nov), as the detailed report prints them.
            'topics': [{'code': t['code'], 'number': t.get('number', ''), 'name': t['name'], 'score': t['score'],
                        'marks': t['marks'],
                        'definition': t.get('definition', ''), 'verdict': t.get('verdict', ''), 'line': t.get('line', ''),
                        # The website cites documents as the detailed report does (26 Nov); the passage itself stays
                        # one click away (quote), for a college that wants to check a finding.
                        'practices': [{k: r.get(k) for k in ('id', 'label_short', 'looked_for', 'status', 'label',
                                                             'found', 'why', 'evidence_in', 'records', 'quote',
                                                             'source', 'next_step', 'done_when', 'follow_up')}
                                      for r in t['requirements']]}
                       for t in a['subareas']]})
    return {
        'stage1': view['stage1'], 'level': view['level'], 'levels': view['levels'], 'level_index': view['level_index'],
        'score': view['score'], 'confirmed_whole': view['confirmed_whole'], 'shown_whole': view['shown_whole'],
        'held_whole': view['held_whole'], 'held_points': view['held_points'],
        'follow_up_effect': view.get('follow_up_effect'), 'near_boundary': view.get('near_boundary'),
        'to_next_if_confirmed': view['to_next_if_confirmed'], 'summary_lines': view['summary_lines'],
        'basics': view['basics'], 'documents': view['documents'], 'pages': view.get('pages', 0),
        'requirements': view['requirements'],
        'institution_word': view['institution_word'], 'cards': cards,
        'title': view.get('title', ''), 'tier_spread': view.get('tier_spread', ''),
        'word_title': view.get('word_title', view['institution_word']),
        'priorities_lead': view.get('priorities_lead', ''),
        'standard_version': view.get('standard_version', ''),
        'executive': None if not view.get('executive') else {
            **{k: view['executive'][k] for k in ('governing', 'findings', 'next_tier', 'next_from', 'basics_whole')},
            'finding_refs': view['executive'].get('finding_refs') or [],
            'priorities': [{'title': p.get('title') or '', 'text': p['text'], 'pillars': p['pillars'],
                            'area': p['area'], 'area_code': p['area_code'],
                            'number': p.get('number', 0), 'step': step(p['step'])}
                           for p in view['executive']['priorities']]},
        'start_here': [{'area': a['area'], 'area_code': a['area_code'], **step(a['view'])} for a in view['start_here']],
        'steps': [{'area': a['area'], 'area_code': a['area_code'], 'area_score': a['area_score'],
                   'number': view.get('pillar_numbers', {}).get(a['area_code'], 0), **step(a['view'])}
                  for a in view.get('actions_in_order') or view['actions']],
    }
