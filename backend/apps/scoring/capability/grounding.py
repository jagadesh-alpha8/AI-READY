"""Whether written text stays within the evidence it rests on, as far as code can tell (1 Dec 2026).

Two checks, shared by the writers' checks (explanations.py) and the audit (capability_text_audit):

- names_not_in(text, support): capitalised words inside a sentence (an office, system, document, programme or partner)
  that appear nowhere in the support. An abbreviation and its full name count as the same thing, both when the support
  itself pairs them ("Internal Quality Assurance Cell (IQAC)") and for the common bodies of Indian higher education
  (KNOWN), because the house style spells abbreviations out and a check that missed that would reject correct text.
- strong_words(text, support): words that claim more than a partly evidenced practice can carry ("established",
  "systematic"), unless the support itself uses them.

Neither judges meaning: a sentence can pass both and still say more than its evidence. That is the verifier's job.
"""
import re

#: Abbreviations a college's documents use without spelling them out, with their full names.
KNOWN = {
    'IQAC': 'Internal Quality Assurance Cell', 'NAAC': 'National Assessment and Accreditation Council',
    'AICTE': 'All India Council for Technical Education', 'UGC': 'University Grants Commission',
    'NBA': 'National Board of Accreditation', 'NIRF': 'National Institutional Ranking Framework',
    'BOS': 'Board of Studies', 'BoS': 'Board of Studies', 'NEP': 'National Education Policy',
    'MoU': 'Memorandum of Understanding', 'MOU': 'Memorandum of Understanding',
    'ERP': 'Enterprise Resource Planning', 'LMS': 'Learning Management System',
    'ICT': 'Information and Communication Technology', 'HOD': 'Head of Department', 'HoD': 'Head of Department',
    'IPR': 'Intellectual Property Rights', 'FDP': 'Faculty Development Programme', 'OBE': 'Outcome Based Education',
    'SSR': 'Self-Study Report', 'AQAR': 'Annual Quality Assurance Report',
    'IIQA': 'Institutional Information for Quality Assessment', 'CSE': 'Computer Science and Engineering',
    'DVV': 'Data Validation and Verification', 'HEI': 'higher education institution',
    'ML': 'Machine Learning', 'NPTEL': 'National Programme on Technology Enhanced Learning',
    'MOOC': 'Massive Open Online Course', 'SOP': 'Standard Operating Procedure', 'IT': 'Information Technology',
    'R&D': 'Research and Development', 'SPoC': 'Single Point of Contact', 'IIC': "Institution's Innovation Council",
}

#: Capitalised words that name nothing in particular.
COMMON = {'The', 'This', 'These', 'That', 'Those', 'It', 'Its', 'A', 'An', 'AI', 'In', 'On', 'Of', 'For', 'And',
          'But', 'No', 'Not', 'Each', 'Every', 'All', 'One', 'Two', 'Three', 'Some', 'Where', 'When', 'With', 'As',
          'At', 'By', 'To', 'From', 'I', 'Pillar', 'Pillars', 'Area', 'Areas', 'January', 'February', 'March', 'April', 'May', 'June',
          'July', 'August', 'September', 'October', 'November', 'December', 'Indian', 'India', 'English'}

STRONG = re.compile(r'\b(?:established|systematic(?:ally)?|consistent(?:ly)?|comprehensive|robust|routinely|'
                    r'embedded|mature|institution-wide)\b', re.I)   # "fully" and the like: explanations.OVERCLAIM

_PAIR = re.compile(r"((?:[A-Z][\w'&.-]*\s+(?:(?:of|and|for|the|in|on|&)\s+)*){1,8}[A-Z][\w'&.-]*)\s*\(([A-Za-z&]{2,8})\)")


def _norm(text):
    return re.sub(r'\s+', ' ', re.sub(r'[‘’]', "'", str(text or ''))).lower()


def extended(support):
    """The support with each abbreviation's full name added beside it, and each full name's abbreviation."""
    text = str(support or '')
    low = _norm(text)
    extra = []
    for full, short in _PAIR.findall(text):
        extra += [full, short]
    for short, full in KNOWN.items():
        if re.search(rf'(?<![A-Za-z]){re.escape(short)}(?![A-Za-z])', text, re.I) or full.lower() in low:
            extra += [short, full]
    return low + ' ' + _norm(' '.join(extra))


_JOINS = {'of', 'and', 'for', 'the', 'in', 'on', '&'}


def initials_match(full, short):
    """Whether short could abbreviate full: its letters run through full's words in order, each word giving its
    first letter and, optionally, the letters straight after it ("NASSCOM": National Association of Software and
    Service COMpanies), every word but the joining words (of, and, for…) giving at least one, and no letters left
    over. A guard against a guessed full name, not proof of one; the checking model reads the claim as well."""
    words = [re.sub(r"['’]s$", '', w).lower() for w in full.split()]
    letters = [c.lower() for c in short if c.isalpha()]
    if not words or not letters or words[0] in _JOINS:
        return False

    def fits(i, w):   # letters[i:] against words[w:]
        if w == len(words):
            return i == len(letters)
        word = re.sub(r'[^a-z&]', '', words[w])
        if word in _JOINS and fits(i, w + 1):
            return True
        # This word gives letters[i:i+k], its first k letters, for some k >= 1.
        k = 0
        while i + k < len(letters) and k < len(word) and word[k] == letters[i + k]:
            k += 1
            if fits(i + k, w + 1):
                return True
        return False
    return fits(0, 0)


def own_expansions(text, support):
    """Full names the writer gave for an abbreviation the documents use only in its short form: "Full Name (ABBR)"
    in the text, the short form in the support, the initials matching (1 Dec 2026, so a well-known body such as
    NASSCOM can be spelled out for the reader). Returns their words, lower case, for the names check."""
    base = ' ' + _norm(support) + ' '
    out = []
    for full, short in _PAIR.findall(str(text or '')):
        if not re.search(rf'(?<![a-z]){re.escape(short.lower())}(?![a-z])', base):
            continue
        words = full.split()
        for start in range(len(words)):   # "The Centre for…": try without the leading words
            candidate = ' '.join(words[start:])
            if initials_match(candidate, short):
                out.append(_norm(candidate))
                break
    return ' '.join(out)


def names_not_in(text, support, allowed=''):
    """Capitalised words in text, other than a sentence's first word, found nowhere in the support or allowed."""
    base = extended(support) + ' ' + _norm(allowed) + ' ' + own_expansions(text, support)
    out = []
    for sentence in re.split(r'(?<=[.!?:;])\s+', str(text or '')):
        words = re.findall(r"\b[A-Z][A-Za-z&'\-]*[A-Za-z]", sentence)
        if words and sentence.lstrip('“"(\'').startswith(words[0]):
            words = words[1:]
        for word in words:
            bare = re.sub(r"['’]s$", '', word)
            if '-' in bare and bare.rsplit('-', 1)[1].islower():
                # "ICT-enabled": the name is the part before the hyphen (run 4's audit, 1 Dec 2026). An "AI-…"
                # compound ("AI-based") is a claim about the thing, so it must be in the evidence as written, with
                # a hyphen or a space.
                stem, tail = bare.rsplit('-', 1)
                if stem == 'AI':
                    if f'ai-{tail}' in base or f'ai {tail}' in base:
                        continue
                    if bare not in out:
                        out.append(bare)
                    continue
                bare = stem
            if bare in COMMON or bare.lower() in base:
                continue
            if bare not in out:
                out.append(bare)
    return out


def strong_words(text, support):
    """Words claiming more than a partly evidenced practice carries, unless the support itself uses them."""
    base = _norm(support)
    return [m.group(0) for m in STRONG.finditer(str(text or '')) if m.group(0).lower() not in base]


# ------------------------------------------------------------------ abbreviations on first use (house style)

#: Short forms a reader of the report knows without their full names.
PLAIN_SHORT = {'AI', 'IT'}

_SHORT = re.compile(r"\b([A-Z][A-Za-z&]*[A-Z])(['’]s)?\b")


def spell_out(texts, pairs=None):
    """The texts of one piece of a report (a pillar's block, the summary pages), read in order, with each known
    abbreviation spelled out where it is first used: "Internal Quality Assurance Cell (IQAC)", the short form after.
    A repair in code (1 Dec 2026), never a reason to reject text: the writers are asked to do this, and slip. An
    abbreviation already introduced, or whose full name came first, is left alone; one the code does not know is
    left as written (and counted by unexpanded())."""
    known = {**KNOWN, **(pairs or {})}
    introduced, out = set(), []
    for text in texts:
        text = str(text or '')
        low = text.lower()
        for short, full in known.items():
            if short in PLAIN_SHORT:
                continue
            if f'{full} ({short})'.lower() in low or (full.lower() in low and short not in introduced
                                                     and low.find(full.lower()) < max(0, low.find(short.lower()))):
                introduced.add(short)

        def expand(match):
            short, tail = match.group(1), match.group(2) or ''
            full = known.get(short)
            if not full or short in PLAIN_SHORT or short in introduced:
                return match.group(0)
            introduced.add(short)
            return f'{full} ({short}){tail}'
        out.append(_SHORT.sub(expand, text))
    return out


def unexpanded(text):
    """Abbreviations in text that neither the code knows nor the text spells out (a style count)."""
    shorts = {m.group(1) for m in _SHORT.finditer(str(text or ''))} - PLAIN_SHORT - set(KNOWN)
    paired = {short for _, short in _PAIR.findall(str(text or ''))}
    return sorted(s for s in shorts - paired if len(s) >= 2 and s.isupper())
