"""Which model should write the report text: write one run's text with several models (and efforts) side by side,
without saving anything, and compare (house style draft, section 6; 1 Dec 2026).

    python manage.py capability_writing_trial RUN_ID --out-dir writing-trial \\
        --setting claude-haiku-5-5:low --setting claude-haiku-5-5:medium --setting claude-sonnet-5-5:low

For each setting (MODEL or MODEL:EFFORT) the command writes the run's next steps and then its explanations (the rows,
the nine pillar cards and the executive summary, which picks from that setting's own steps), exactly as the jobs do,
with the scoring key and host. Nothing is stored for the run and nothing is published: the run's reports do not
change. It writes, in --out-dir:

- `<n>-<model>-<effort>.json`: everything that setting wrote, with its checks;
- `summary.json`: per setting, the calls, tokens and cost, the fallbacks and check errors, and the style counts;
- `compare.html`: the texts side by side, pillar by pillar, under the letters A, B, C… in a shuffled order, so a
  reader can judge them without knowing the model; `key.json` says which letter is which.

--max-cost (USD, default 12) caps the whole trial: once it is spent, every further call fails, which leaves the rest
of that setting on plain wording, and later settings are skipped. Calls are not metered against the run's
second-layer budget. Costs come from the price table (apps/extraction/pricing.py) and the tokens each response reports.
"""
import html
import json
import random
import re
import threading
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from django.core.management.base import BaseCommand, CommandError

from apps.scoring.models import CapabilityRun


class TrialBudgetSpent(Exception):
    pass


class Ledger:
    """Tokens and cost across the trial, with the cap checked before every request."""

    def __init__(self, cap):
        self.cap = Decimal(str(cap))
        self.spent = Decimal('0')
        self.lock = threading.Lock()

    def wrap(self, service, model):
        from apps.extraction.pricing import cost_usd
        usage = {'requests': 0, 'input_tokens': 0, 'output_tokens': 0, 'cache_read_tokens': 0, 'cache_write_tokens': 0,
                 'cost_usd': Decimal('0')}

        def counted(sender, read):
            def send(**kwargs):
                with self.lock:
                    if self.spent >= self.cap:
                        raise TrialBudgetSpent(f'the trial cap of ${self.cap} is spent')
                response = sender(**kwargs)
                tokens = read(getattr(response, 'usage', None))
                cost = cost_usd(model, **tokens) or Decimal('0')
                with self.lock:
                    usage['requests'] += 1
                    for key, value in tokens.items():
                        usage[key] += value
                    usage['cost_usd'] += cost
                    self.spent += cost
                return response
            return send

        from apps.extraction.services.anthropic_client import AnthropicExtractionService
        client = service._client
        if isinstance(service, AnthropicExtractionService):
            def read(u):
                return {'input_tokens': getattr(u, 'input_tokens', 0) or 0,
                        'output_tokens': getattr(u, 'output_tokens', 0) or 0,
                        'cache_read_tokens': getattr(u, 'cache_read_input_tokens', 0) or 0,
                        'cache_write_tokens': getattr(u, 'cache_creation_input_tokens', 0) or 0}
            service._client = SimpleNamespace(messages=SimpleNamespace(create=counted(client.messages.create, read)))
        else:   # OpenAI-compatible
            def read(u):
                cached = getattr(getattr(u, 'prompt_tokens_details', None), 'cached_tokens', 0) or 0
                return {'input_tokens': max(0, (getattr(u, 'prompt_tokens', 0) or 0) - cached),
                        'output_tokens': getattr(u, 'completion_tokens', 0) or 0,
                        'cache_read_tokens': cached, 'cache_write_tokens': 0}
            service._client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
                create=counted(client.chat.completions.create, read))))
        return usage


def parse_setting(value):
    from apps.scoring.capability.model_choice import EFFORTS
    model, _, effort = value.partition(':')
    model, effort = model.strip(), (effort.strip() or None)
    if not model:
        raise CommandError(f'--setting {value!r}: give MODEL or MODEL:EFFORT.')
    if effort is not None and effort not in EFFORTS:
        raise CommandError(f'--setting {value!r}: effort must be one of {", ".join(EFFORTS)}.')
    return model, effort


class Command(BaseCommand):
    help = 'Write one run\'s report text with several models side by side, without saving, and compare.'

    def add_arguments(self, parser):
        parser.add_argument('run_id')
        parser.add_argument('--setting', action='append', dest='trial_settings', default=[],
                            help='MODEL or MODEL:EFFORT; give it once per setting (default: the writing model).')
        parser.add_argument('--out-dir', required=True)
        parser.add_argument('--max-cost', type=float, default=12.0, help='USD for the whole trial (default 12).')
        parser.add_argument('--concurrency', type=int, default=3, help='Pillars written side by side (default 3).')
        parser.add_argument('--seed', type=int, default=None, help='Fixes the letters\' order (default: random).')
        parser.add_argument('--no-verify', action='store_true',
                            help='Skip the verifier (verify.py), which reads each setting\'s text beside its evidence '
                                 'with CAPABILITY_TEXT_VERIFY_MODEL and reports how often it goes beyond it.')

    def handle(self, *args, **options):
        from apps.scoring.capability import model_choice
        if not model_choice.switched_on():
            raise CommandError('CAPABILITY_AI_API_KEY is not set: the trial writes with the scoring key and host.')
        run = CapabilityRun.objects.filter(pk=options['run_id']).first()
        if run is None:
            raise CommandError('Run not found.')
        settings_ = [parse_setting(s) for s in options['trial_settings']] or [(model_choice.writing_model(), None)]
        out_dir = Path(options['out_dir'])
        out_dir.mkdir(parents=True, exist_ok=True)
        ledger = Ledger(options['max_cost'])
        results = []
        for n, (model, effort) in enumerate(settings_, 1):
            name = f'{n}-{model}-{effort or "default"}'
            if ledger.spent >= ledger.cap:
                self.stdout.write(f'{name}: skipped, the trial cap of ${ledger.cap} is spent.')
                continue
            self.stdout.write(f'{name}: writing…')
            result = self.write(run, model, effort, ledger, options['concurrency'], not options['no_verify'])
            result['name'] = name
            (out_dir / f'{name}.json').write_text(json.dumps(result, indent=2, ensure_ascii=False, default=str))
            results.append(result)
            s = result['summary']
            self.stdout.write(f"  {s['requests']} requests, ${s['cost_usd']}; pillar cards on plain wording "
                              f"{s['cards_plain']} of 9; steps on the plain checklist {s['steps_plain']} of "
                              f"{s['steps']}; executive summary {'written' if s['executive'] else 'NOT written'}.")
        if not results:
            raise CommandError('Nothing was written.')
        (out_dir / 'summary.json').write_text(json.dumps(
            [{'setting': r['name'], **r['summary']} for r in results], indent=2, default=str))
        letters = list(range(len(results)))
        random.Random(options['seed']).shuffle(letters)
        key = {chr(65 + i): results[j]['name'] for i, j in enumerate(letters)}
        (out_dir / 'key.json').write_text(json.dumps(key, indent=2))
        (out_dir / 'compare.html').write_text(compare_html(run, [(chr(65 + i), results[j]) for i, j in enumerate(letters)]))
        self.stdout.write(f'Trial cost ${ledger.spent.quantize(Decimal("0.0001"))}. Wrote {out_dir}/summary.json, '
                          f'compare.html and key.json (which letter is which setting).')

    def write(self, run, model, effort, ledger, concurrency, verify=True):
        from django.conf import settings
        from apps.scoring.capability import explanations, model_choice, next_steps
        service = model_choice.scoring_service(model=model)
        if hasattr(service, 'json_output'):
            service.json_output = True
        if hasattr(service, 'effort'):
            service.effort = effort
        usage = ledger.wrap(service, model)

        def call(system_prompt, user_content, response_schema, schema_name):
            return service.extract_structured_data(system_prompt=system_prompt, user_content=user_content,
                                                   response_schema=response_schema, schema_name=schema_name)
        call.model_name = model
        steps_target = next_steps.build_target(run)
        steps = next_steps.write(steps_target, call, max_calls=40)
        target = explanations.build_target(run)
        target['next_steps'] = steps   # the summary picks from this setting's own steps
        checker, checked = None, None
        if verify and settings.CAPABILITY_TEXT_VERIFY_MODEL:
            # The same reader for every setting, so their counts compare: how often each writer goes beyond its
            # evidence, as well as how often it falls back.
            reader = model_choice.scoring_service(model=settings.CAPABILITY_TEXT_VERIFY_MODEL)
            if hasattr(reader, 'json_output'):
                reader.json_output = True
            checked = ledger.wrap(reader, settings.CAPABILITY_TEXT_VERIFY_MODEL)

            def checker(system_prompt, user_content, response_schema, schema_name):
                return reader.extract_structured_data(system_prompt=system_prompt, user_content=user_content,
                                                      response_schema=response_schema, schema_name=schema_name)
        written = explanations.explain(target, call, max_calls=60, concurrency=max(1, concurrency), verifier=checker)
        cards_plain = sorted(a for a, v in written['areas'].items() if (v or {}).get('fallback'))
        summary = {
            'model': model, 'effort': effort or 'model default', 'requests': usage['requests'],
            'input_tokens': usage['input_tokens'], 'output_tokens': usage['output_tokens'],
            'cache_read_tokens': usage['cache_read_tokens'], 'cost_usd': str(usage['cost_usd'].quantize(Decimal('0.0001'))),
            'cards_plain': len(cards_plain), 'cards_plain_which': cards_plain,
            'rows_plain': len(written['fallbacks']), 'executive': bool(written.get('executive')),
            'steps': len(steps['chosen']), 'steps_plain': len(steps['fallbacks']),
            'check_errors': sum(len(e) for e in written['errors'].values()) + sum(len(e) for e in steps['errors'].values()),
            'style': written.get('style') or {},
            # The verifier's labels over this setting's text (report mode: nothing changed), and what reading cost.
            'verifier': written.get('verification_counts') or {},
            'verifier_cost_usd': str(checked['cost_usd'].quantize(Decimal('0.0001'))) if checked else '0',
        }
        return {'summary': summary, 'next_steps': steps, 'explanations': written}


# ------------------------------------------------------------------ the side-by-side page

def _t(value):
    return html.escape(str(value or ''))


def _finding_text(item):
    return item.get('text') if isinstance(item, dict) else item


def compare_html(run, lettered):
    from apps.scoring.capability.glossary import pillar_numbers, pillars
    numbers = pillar_numbers()
    names = {code: f'{numbers[code]}. {name}' for code, name in pillars().items()}
    style = ('body{font:15px/1.5 "DM Sans",Arial,sans-serif;color:#18241d;margin:32px;max-width:1500px}'
             'h1{font-family:Georgia,serif;color:#0c4320;font-weight:400}h2{font-family:Georgia,serif;color:#0c4320;'
             'font-weight:400;border-top:1px solid #c5ccc6;padding-top:18px;margin-top:34px}'
             'table{border-collapse:collapse;width:100%}td,th{vertical-align:top;text-align:left;padding:10px 14px;'
             'border-bottom:1px solid #e3e7e3}th{font-size:12px;letter-spacing:.1em;color:#5b665f;width:'
             f'{100 // max(1, len(lettered))}%}}'
             '.k{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:#5b665f;margin:10px 0 3px}'
             '.plain{color:#a83c37;font-size:13px}ul{margin:4px 0;padding-left:18px}li{margin:3px 0}'
             '.hl{font-family:Georgia,serif;font-size:17px}')
    head = ''.join(f'<th>Writer {letter}</th>' for letter, _ in lettered)

    def row(cells):
        return '<tr>' + ''.join(f'<td>{c}</td>' for c in cells) + '</tr>'

    def executive(result):
        e = result['explanations'].get('executive')
        if not e:
            return '<p class="plain">Not written (the plain page 1 would print).</p>'
        out = f'<p class="hl">{_t(e.get("governing_sentence"))}</p><div class="k">Key findings</div><ol>'
        out += ''.join(f'<li>{_t(_finding_text(f))}</li>' for f in e.get('key_findings') or []) + '</ol>'
        out += '<div class="k">Priorities</div><ol>'
        out += ''.join(f'<li>{_t(p.get("text"))}</li>' for p in e.get('priorities') or []) + '</ol>'
        return out

    def card(result, code):
        a = (result['explanations']['areas'].get(code) or {})
        if a.get('fallback') or not a.get('verdict'):
            errors = result['explanations']['errors'].get(code) or []
            return f'<p class="plain">On plain wording. {_t(errors[0]) if errors else ""}</p>'
        out = f'<p class="hl">{_t(a.get("headline"))}</p><p>{_t(a.get("verdict"))}</p>'
        out += '<div class="k">Strengths</div><ul>' + ''.join(
            f'<li>{_t(s.get("text"))}</li>' for s in a.get('strengths') or []) + '</ul>'
        out += '<div class="k">Gaps</div><ul>' + ''.join(f'<li>{_t(g.get("text"))}</li>' for g in a.get('gaps') or []) + '</ul>'
        return out

    def step(result, code):
        steps = result['next_steps']
        keys = [k for k in steps['chosen'] if k.startswith(f'{code}.') or k.startswith(f'{code}:')]
        out = ''
        for key in keys:
            s = steps['actions'].get(key) or {}
            if key in steps['fallbacks'] or not s:
                errors = steps['errors'].get(key) or []
                out += f'<p class="plain">On the plain checklist. {_t(errors[0]) if errors else ""}</p>'
                continue
            out += (f'<p><b>{_t(s.get("action"))}</b> {_t(s.get("builds_on"))}</p>'
                    f'<p><span class="k">First step</span><br>{_t(s.get("first_step"))}</p>'
                    f'<p><span class="k">Responsible</span><br>{_t((s.get("owner") or {}).get("name"))}</p>')
        return out or '<p class="plain">No step for this pillar.</p>'

    def findings(result, code):
        rows = [(cid, r) for cid, r in sorted(result['explanations']['requirements'].items())
                if cid.startswith(f'{code}.') and (r or {}).get('found')][:4]
        if not rows:
            return '<p class="plain">No written findings.</p>'
        return '<ul>' + ''.join(f'<li>{_t(r.get("found"))}</li>' for _, r in rows) + '</ul>'

    body = [f'<h1>Report text by writer: run {_t(run.pk)}</h1>',
            '<p>The same run written by each setting, under letters in a shuffled order. key.json says which letter is '
            'which. Red text marks where a check failed and the plain wording would print.</p>',
            '<h2>Executive summary</h2><table><tr>' + head + '</tr>' + row([executive(r) for _, r in lettered]) + '</table>']
    for code in sorted(names, key=lambda c: numbers[c]):
        body.append(f'<h2>{_t(names[code])}</h2><table><tr>{head}</tr>')
        body.append(row([f'<div class="k">Pillar card</div>{card(r, code)}' for _, r in lettered]))
        body.append(row([f'<div class="k">Recommended next step</div>{step(r, code)}' for _, r in lettered]))
        body.append(row([f'<div class="k">Practice findings (first four)</div>{findings(r, code)}' for _, r in lettered]))
        body.append('</table>')
    summary = ''.join(row([_t(letter), _t(r['summary']['requests']), '$' + _t(r['summary']['cost_usd']),
                           _t(r['summary']['cards_plain']), _t(r['summary']['rows_plain']),
                           _t(r['summary']['steps_plain']), _t(r['summary']['check_errors']),
                           _t(', '.join(f'{k} {v}' for k, v in (r['summary']['verifier'] or {}).items()) or 'not read'),
                           _t(', '.join(f'{k} {v}' for k, v in (r['summary']['style'] or {}).items()))])
                      for letter, r in lettered)
    body.append('<h2>Checks</h2><table><tr><th>Writer</th><th>Requests</th><th>Cost</th><th>Cards on plain wording</th>'
                '<th>Findings on plain wording</th><th>Steps on the plain checklist</th><th>Check errors</th>'
                '<th>Verifier: supported, overstated, unsupported, judgement</th>'
                f'<th>Style counts</th></tr>{summary}</table>')
    return f'<!doctype html><html><head><meta charset="utf-8"><title>Writer trial</title><style>{style}</style></head>' \
           f'<body>{"".join(body)}</body></html>'
