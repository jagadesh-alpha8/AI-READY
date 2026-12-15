"""Check a run's written report text against the evidence it rests on (1 Dec 2026): every sentence a model wrote,
beside the quotations or passages it was given, with automatic flags for what most often goes beyond them.

    python manage.py capability_text_audit RUN_ID --out audit.html

It reads what is stored for the run (the newest explanations and next steps for its completed assessment) and the
run's own record; it makes no model call and changes nothing. The page lists, pillar by pillar:

- the card (headline, verdict, strengths with the quotation each cites, gaps with the practices each names);
- every practice with written text: its result, what was written, and the quotations it cites (or, if it cites
  none, all of that practice's quotations);
- the recommended next step: each field, with the passages its "have" and "related" items cite and the passage that
  names the office leading it;
- the executive summary.

Flags (a reader's prompts, not verdicts):
- NAME: a capitalised word that appears in none of the text it rests on (an office, system or document the evidence
  may not show);
- NUMBER: a number that appears in none of it;
- STRONG: a word that claims more than "partly evidenced" can carry (established, regular, systematic, every…),
  written for a practice that is only partly evidenced or not evidenced;
- NO SUPPORT: a finding or strength whose cited quotations are missing.

A summary at the top counts the flags; --json writes them too, for comparing runs.
"""
import html
import json
import re
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.scoring.models import CapabilityRun

NUMBER = re.compile(r'\b\d[\d,.]*\b')


def _norm(text):
    return re.sub(r'\s+', ' ', re.sub(r'[‘’]', "'", str(text or '').lower())).strip()


def flags(text, support, *, partly=False, allowed=''):
    """The flags for one piece of written text against the text it rests on (the writers' own checks,
    capability/grounding.py, so the audit and the checks agree on what counts as a name)."""
    from apps.scoring.capability.grounding import names_not_in, strong_words
    out = [f'NAME "{n}"' for n in names_not_in(text, support, allowed=allowed)]
    base = _norm(support + ' ' + allowed)
    for number in NUMBER.findall(text or ''):
        if number.rstrip('.,') not in base:
            out.append(f'NUMBER {number.rstrip(".,")}')
    if partly:
        out += [f'STRONG "{w}"' for w in strong_words(text, support)]
    return sorted(set(out), key=out.index)


class Command(BaseCommand):
    help = "Check a run's written report text against the quotations and passages it rests on (no model calls)."

    def add_arguments(self, parser):
        parser.add_argument('run_id')
        parser.add_argument('--out', required=True, help='The HTML page to write.')
        parser.add_argument('--json', help='Also write the flags as JSON.')

    def handle(self, *args, **options):
        from apps.scoring.capability import explanations as ex, next_steps as ns
        from apps.scoring.capability.glossary import dimensions, pillar_numbers, pillars
        run = CapabilityRun.objects.filter(pk=options['run_id']).first()
        if run is None:
            raise CommandError('Run not found.')
        written = ex.latest(run)
        if not written:
            raise CommandError('This run has no stored explanations.')
        target = ex.build_target(run)
        steps_target = ns.build_target(run)
        steps = target['next_steps'] or {}
        institution = ' '.join([run.inputs.get('profile', {}).get('name', ''),
                                ' '.join(target['names'].values()), ' '.join(pillars().values()),
                                ' '.join(dimensions().values())])
        numbers = pillar_numbers()
        found = []   # (where, flag)
        sections = []

        def note(where, items):
            found.extend((where, f) for f in items)
            return ''.join(f'<span class="f">{html.escape(f)}</span>' for f in items)

        def esc(text):
            return html.escape(str(text or ''))

        action_of = {ns.action_key(a): a for a in steps_target['actions']}
        for code in sorted(pillars(), key=lambda c: numbers[c]):
            payload = ex.area_input(code, target)
            reqs = {r['condition_id']: r for i in payload['indicators'] for r in i['requirements']}
            every_quote = ' '.join(q['text'] for r in reqs.values() for q in r['quotations'])
            quote_by_id = {q['id']: q for r in reqs.values() for q in r['quotations']}
            area = (written.get('areas') or {}).get(code) or {}
            parts = [f'<h2>{numbers[code]}. {esc(pillars()[code])}</h2>']
            if area.get('fallback') or not area.get('verdict'):
                parts.append('<p class="m">Card on plain wording (not model-written).</p>')
            else:
                partly = any(r['result'] != ex.EVIDENCED for r in reqs.values())
                head = area.get('headline', '') + ' ' + area.get('verdict', '')
                parts.append(f'<div class="card"><p class="hl">{esc(area.get("headline"))}</p><p>{esc(area.get("verdict"))}</p>'
                             f'{note(f"{code} card", flags(head, every_quote, partly=partly, allowed=institution))}')
                for n, s in enumerate(area.get('strengths') or [], 1):
                    quote = quote_by_id.get(s.get('quote_id')) or {}
                    req = reqs.get(s.get('condition_id')) or {}
                    support = quote.get('text', '')
                    fl = flags(s.get('text'), support, partly=req.get('result') != ex.EVIDENCED, allowed=institution)
                    if not support:
                        fl.append('NO SUPPORT')
                    parts.append(f'<div class="row"><b>Strength {n}</b> ({esc(req.get("result"))}): {esc(s.get("text"))}'
                                 f'<q>{esc(support)}</q><small>{esc(quote.get("document"))}</small>'
                                 f'{note(f"{code} strength {n}", fl)}</div>')
                for n, g in enumerate(area.get('gaps') or [], 1):
                    named = ', '.join(f'{c} ({(reqs.get(c) or {}).get("result")})' for c in g.get('condition_ids') or [])
                    parts.append(f'<div class="row"><b>Gap {n}</b>: {esc(g.get("text"))}<small>{esc(named)}</small></div>')
                parts.append('</div>')
            for cid, req in reqs.items():
                row = (written.get('requirements') or {}).get(cid) or {}
                if cid in (written.get('fallbacks') or []) or not (row.get('found') or row.get('text')):
                    continue
                cited = [quote_by_id[q] for q in row.get('quote_ids') or [] if q in quote_by_id] or req['quotations']
                support = ' '.join(q['text'] for q in cited)
                partly = req['result'] != ex.EVIDENCED
                fl = flags(row.get('found', ''), support, partly=partly, allowed=institution) + \
                    [f'(text) {f}' for f in flags(row.get('text', ''), support + ' ' + ' '.join(p['asks'] for p in req['parts']),
                                                    partly=partly, allowed=institution)]
                if row.get('found') and not support:
                    fl.append('NO SUPPORT')
                parts.append(f'<div class="row"><b>{esc(cid)}</b> {esc(req["label"])} <i>({esc(req["result"])})</i>'
                             f'<p>Found: {esc(row.get("found"))}</p><p>Text: {esc(row.get("text"))}</p>'
                             f'<p>Recommended: {esc(row.get("next_step"))}</p>'
                             + ''.join(f'<q>{esc(q["text"])}</q><small>{esc(q["document"])}</small>' for q in cited)
                             + note(cid, fl) + '</div>')
            checked = (written.get('verification') or {}).get(code) or []
            doubts = [r for r in checked if r['label'] in ('overstated', 'unsupported')]
            if checked:
                parts.append(f'<div class="row"><b>Verifier</b> ({esc(written.get("verification_mode"))}): '
                             f'{len(checked)} items read, {len(doubts)} overstated or unsupported.'
                             + ''.join(f'<p><span class="f">{esc(r["label"])}</span> {esc(r["id"])}: {esc(r["problem"])}'
                                       f'{" Correction: " + esc(r["correction"]) if r["correction"] else ""}'
                                       f'{" (applied)" if r.get("applied") else ""}</p>' for r in doubts) + '</div>')
                found.extend((f'{code} {r["id"]}', f'VERIFIER {r["label"]}') for r in doubts)
            for key in [k for k in steps.get('chosen') or [] if k.startswith(code + '.')]:
                s = (steps.get('actions') or {}).get(key)
                if not s:
                    parts.append(f'<p class="m">Step {esc(key)}: on the plain checklist.</p>')
                    continue
                given = ns.packet(action_of[key], steps_target) if key in action_of else {'passages': []}
                by_where = {}
                for p in given['passages']:
                    by_where.setdefault(p['where'], []).append(p)
                every = ' '.join(p['text'] + ' ' + p['where'] for p in given['passages'])
                asks = ' '.join(' '.join([r.get('label') or '', r.get('standard') or '', r.get('requirement') or '',
                                          r.get('what_it_asks') or '', r.get('done_when') or ''])
                                for r in given.get('requirements') or [])
                out = [f'<div class="step"><b>Step {esc(key)}</b> ({esc(s.get("kind"))})']
                for field in ('action', 'builds_on', 'not_found', 'first_step'):
                    claim = field in ('builds_on', 'not_found')
                    fl = flags(s.get(field), every if claim else every + ' ' + asks, allowed=institution)
                    out.append(f'<p>{field}: {esc(s.get(field))}{note(f"{key} {field}", fl)}</p>')
                for kind in ('have', 'related'):
                    for n, item in enumerate(s.get(kind) or [], 1):
                        cited = [p for w in item.get('sources') or [] for p in by_where.get(w, [])]
                        support = ' '.join(p['text'] for p in cited)
                        fl = flags(item.get('text'), support, allowed=institution) + ([] if cited else ['NO SUPPORT'])
                        out.append(f'<div class="row">{kind} {n}: {esc(item.get("text"))}'
                                   + ''.join(f'<q>{esc(p["text"][:600])}</q><small>{esc(p["where"])}</small>' for p in cited)
                                   + note(f'{key} {kind} {n}', fl) + '</div>')
                owner = s.get('owner') or {}
                out.append(f'<p>Lead: {esc(owner.get("name"))} {"(suggested role)" if owner.get("suggested") else esc(owner.get("source"))}</p></div>')
                parts.append(''.join(out))
            sections.append(''.join(parts))
        executive = written.get('executive') or {}
        every_quote = ' '.join(q['text'] for code in pillars() for i in ex.area_input(code, target)['indicators']
                               for r in i['requirements'] for q in r['quotations'])
        top = ['<h2>Executive summary</h2>']
        if executive:
            for label, text in [('Governing sentence', executive.get('governing_sentence'))] + \
                    [(f'Finding {n}', f.get('text') if isinstance(f, dict) else f)
                     for n, f in enumerate(executive.get('key_findings') or [], 1)] + \
                    [(f'Priority {n}', p.get('text')) for n, p in enumerate(executive.get('priorities') or [], 1)]:
                top.append(f'<div class="row"><b>{label}</b>: {esc(text)}'
                           f'{note(label, flags(text, every_quote, allowed=institution + " Bronze Silver Gold Platinum Diamond Developing Emerging Established Advanced Leading"))}</div>')
            for r in (written.get('verification') or {}).get('executive') or []:
                if r['label'] in ('overstated', 'unsupported'):
                    top.append(f'<p><span class="f">{esc(r["label"])}</span> {esc(r["id"])}: {esc(r["problem"])}'
                               f'{" Correction: " + esc(r["correction"]) if r["correction"] else ""}</p>')
                    found.append((r['id'], f'VERIFIER {r["label"]}'))
        else:
            top.append('<p class="m">Not written.</p>')
        counts = {}
        for _, f in found:
            kind = f.replace('(text) ', '').split(' ')[0]
            counts[kind] = counts.get(kind, 0) + 1
        summary = (f'<p>Run {esc(run.pk)}; explanations {esc(written.get("version"))}, next steps '
                   f'{esc(steps.get("version"))}. Flags: {esc(", ".join(f"{k} {v}" for k, v in counts.items()) or "none")}.</p>')
        style = ('body{font:14px/1.5 Arial,sans-serif;margin:28px;max-width:1200px;color:#18241d}h2{border-top:1px solid #ccc;'
                 'padding-top:14px;margin-top:28px}.row,.step{border-bottom:1px solid #eee;padding:8px 0}q{display:block;'
                 'margin:4px 0 0 16px;color:#3f4b44;font-style:italic}q:before,q:after{content:""}small{display:block;'
                 'margin-left:16px;color:#7b857f}.f{display:inline-block;background:#f9e4e2;color:#a83c37;padding:1px 6px;'
                 'margin:4px 6px 0 0;border-radius:3px;font-size:12px}.m{color:#7b857f}.hl{font-weight:600}p{margin:4px 0}')
        page = (f'<!doctype html><html><head><meta charset="utf-8"><title>Text audit</title><style>{style}</style>'
                f'</head><body><h1>Written text against its evidence</h1>{summary}{"".join(top)}{"".join(sections)}</body></html>')
        Path(options['out']).write_text(page)
        if options['json']:
            Path(options['json']).write_text(json.dumps([{'where': w, 'flag': f} for w, f in found], indent=1))
        self.stdout.write(f'{len(found)} flags ({", ".join(f"{k} {v}" for k, v in counts.items()) or "none"}). '
                          f'Wrote {options["out"]}.')
