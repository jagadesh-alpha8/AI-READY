"""Write, or look at, the transformation plan for a completed run (capability/transformation_plan.py).

    python manage.py capability_transformation_plan RUN_ID                     # write it and print it; stores nothing
    python manage.py capability_transformation_plan RUN_ID --save              # write it and store it for the screens
    python manage.py capability_transformation_plan --export run.json --out plan.json   # from a report's JSON export
    python manage.py capability_transformation_plan --export run.json --packets          # what each pillar is given
    python manage.py capability_transformation_plan RUN_ID --pace Gradual --text         # one time scale, as text

Model calls go through the scoring-model switch (CAPABILITY_AI_*) on the writing model, at the writing effort, as the
'plan' job does: one request per pillar, up to two more only to fix the first (at most --max-calls). The export form
is for trying the wording on a real run away from its database (Siddharth, 2 Dec 2026: "see if it's useful").
With --save the plan is stored as the job would store it, so every time scale on "Choose a pace" reads it.
"""
import json

from django.core.management.base import BaseCommand, CommandError

from apps.scoring.models import CapabilityRun, CapabilityTransformationPlan


class Command(BaseCommand):
    help = 'Write or inspect the transformation plan for a completed run.'

    def add_arguments(self, parser):
        parser.add_argument('run_id', nargs='?')
        parser.add_argument('--export', help='A report JSON export (file=json) instead of a run in this database.')
        parser.add_argument('--save', action='store_true', help='Store the plan for the run (not with --export).')
        parser.add_argument('--packets', action='store_true', help='Print what each pillar is given; no model call.')
        parser.add_argument('--out', help='Write the JSON here instead of printing it.')
        parser.add_argument('--concurrency', type=int, default=3,
                            help='pillars written side by side (default 3; run 4 took 34 minutes one at a time)')
        parser.add_argument('--max-calls', type=int, default=None)
        parser.add_argument('--pace', choices=['Immediate', 'Progressive', 'Gradual'],
                            help='With --text: the time scale to print.')
        parser.add_argument('--text', action='store_true', help='Print the plan as plain text, pillar by pillar.')

    def handle(self, *args, **options):
        from apps.scoring.capability import transformation_plan as tp
        if bool(options['run_id']) == bool(options['export']):
            raise CommandError('Give a RUN_ID or --export, not both.')
        if options['export']:
            if options['save']:
                raise CommandError('--save stores for a run in this database; it does not apply to --export.')
            with open(options['export']) as handle:
                target = tp.target_from_export(json.load(handle))
            run = None
        else:
            run = CapabilityRun.objects.filter(pk=options['run_id']).first()
            if run is None:
                raise CommandError('No such run.')
            try:
                target = tp.build_target(run)
            except ValueError as exc:
                raise CommandError(str(exc))

        if options['packets']:
            out = []
            for pillar in target['selection']:
                if not pillar['practices']:
                    continue
                pinned = tp.step_task(pillar)
                ids = set(pinned['practice_ids']) if pinned else set()
                given, _ = tp.pillar_packet(pillar, target, [p for p in pillar['practices'] if p['id'] not in ids])
                out.append(given)
            return self.emit(json.dumps(out, indent=2, ensure_ascii=False), options)

        from apps.extraction.exceptions import ProviderQuotaExhausted
        from apps.scoring.capability.depth import default_model
        from apps.scoring.capability.request_recovery import recoverable_failure
        # As the job does: a failed request leaves its pillar's tasks on their plain form instead of ending the
        # command (2 Dec 2026, run 4: one truncated reply stopped the whole plan); an empty account still stops it.
        written = tp.write(target, default_model(writing=True), max_calls=options['max_calls'] or tp.MAX_CALLS,
                           concurrency=options['concurrency'],
                           skip_error=lambda exc: recoverable_failure(exc) and not isinstance(exc, ProviderQuotaExhausted))
        tasks = sum(len(p['tasks']) for p in written['pillars'].values())
        self.stdout.write(f"{written['calls']} calls; {tasks} tasks; {len(written['fallbacks'])} practices on their "
                          'plain form.')
        for code, errors in written['errors'].items():
            self.stdout.write(f'  {code}: {len(errors)} problems left after the retries, e.g. {errors[0]}')
        if options['save'] and run is not None:
            CapabilityTransformationPlan.objects.create(run=run, event_id=target['event_id'],
                                                        version=written['version'],
                                                        model=getattr(default_model(writing=True), 'model_name', ''),
                                                        payload=written)
            self.stdout.write('Stored: every time scale on "Choose a pace" now reads this plan.')
        if options['text']:
            return self.emit(self.as_text(written, target, options['pace'] or 'Gradual'), options)
        return self.emit(json.dumps(written, indent=2, ensure_ascii=False), options)

    def as_text(self, written, target, pace):
        """The plan for one time scale as a reader would go through it: for reading the wording, not for the screens."""
        from apps.scoring.capability import transformation_plan as tp
        name, label, _, phases = tp.pace(pace)
        window = {s: (a, b) for s, a, b in phases}
        practices = {p['id']: p for pillar in target['selection'] for p in pillar['practices']}
        lines = [f'{label} plan']
        for pillar in target['selection']:
            body = written['pillars'].get(pillar['code']) or {}
            tasks = [t for t in body.get('tasks') or [] if t['stage'] in window]
            lines += ['', f"Pillar {pillar['number']}: {pillar['name']}"]
            for stage in window:
                if (body.get('aims') or {}).get(stage):
                    lines.append(f"  {tp.PHASE_NAMES[stage]}: {body['aims'][stage]}")
            for t in tasks:
                a, b = window[t['stage']]
                owner = t['owner']['name'] + (' (suggested)' if t['owner'].get('suggested') else '')
                mark = '' if t['written'] else ' [plain]'
                kind = {'check_first': ' [check first]'}.get(t.get('kind') or '', '')
                lines.append(f"  - Months {a}-{b}: {t['action']}{mark}{kind}")
                if t['how']:
                    lines.append(f"      Brief: {t['how']}")
                if t.get('scope'):
                    lines.append(f"      Suggested scope, to confirm: {t['scope']}")
                lines.append(f"      Builds on: {t['builds_on'] or '-'}. Led by: {owner}.")
                if t.get('steps'):
                    lines.append('      Suggested implementation' + (' (may need spending approval)' if t.get('spending') else '') + ':')
                    for n, step in enumerate(t['steps'], 1):
                        lines.append(f'        {n}. {tp.step_text(step)}')
                        if isinstance(step, dict) and step.get('submit'):
                            lines.append(f"           To submit: {step['submit']}")
                for cid in t['practice_ids']:
                    if cid in practices:
                        lines.append(f"      * {practices[cid]['label']}: complete when {practices[cid]['done_when']}")
        return '\n'.join(lines)

    def emit(self, text, options):
        if options['out']:
            with open(options['out'], 'w') as handle:
                handle.write(text)
            self.stdout.write(f"Written to {options['out']}.")
        else:
            self.stdout.write(text)
