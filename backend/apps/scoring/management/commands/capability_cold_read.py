"""The cold read of a run's written text (capability/cold_read.py, 3 Dec 2026): a model given no framework reads a
sample of what the writers wrote and says, sentence by sentence, whether it understood it and which terms it could
not explain.

    python manage.py capability_cold_read RUN_ID [--sample 40] [--model claude-haiku-5-5] [--out cold-read.json]

One model call. It reads what is stored for the run (the newest explanations, next steps and transformation plan of
its completed assessment) and changes nothing. A measurement, never a gate: compare the counts across prompt versions
and runs.
"""
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.scoring.models import CapabilityRun


class Command(BaseCommand):
    help = "Ask a model with no framework whether it understands a run's written text (one call; stores nothing)."

    def add_arguments(self, parser):
        parser.add_argument('run_id')
        parser.add_argument('--sample', type=int, default=None, help='sentences to read (default 40)')
        parser.add_argument('--model', default='', help='the reading model (default: the writing model)')
        parser.add_argument('--out', default='', help='write the whole result here as JSON')

    def handle(self, *args, **opts):
        from apps.scoring.capability import cold_read, explanations, next_steps, transformation_plan
        from apps.scoring.capability.model_choice import scoring_service, writing_service
        run = CapabilityRun.objects.filter(pk=opts['run_id']).first()
        if run is None:
            raise CommandError('No such run.')
        event_id = (run.events.filter(state='completed', payload__result__isnull=False)
                    .values_list('pk', flat=True).last())
        if event_id is None:
            raise CommandError('The run has no completed assessment.')
        _, steps = next_steps.stored(run.pk, event_id)
        _, plan = transformation_plan.stored(str(run.pk), event_id)
        items = cold_read.written_text(explanations.latest(run), steps, plan)
        if not items:
            raise CommandError('Nothing written is stored for this run yet.')
        chosen = cold_read.sample(items, opts['sample'] or cold_read.SAMPLE)
        service = scoring_service(model=opts['model']) if opts['model'] else writing_service()

        def model(system, content, schema, name):
            return service.extract_structured_data(system_prompt=system, user_content=content,
                                                   response_schema=schema, schema_name=name)
        result = cold_read.read(chosen, model)
        result.update(run_id=str(run.pk), written=len(items))
        c = result['counts']
        self.stdout.write(f"{c['sentences']} of {len(items)} sentences read: {c['clear']} clear, {c['effort']} with "
                          f"effort, {c['unclear']} unclear, {c['not read']} not read; {c['with_terms']} with a term the "
                          'reader could not explain.')
        for term, n in list(result['terms'].items())[:15]:
            self.stdout.write(f'  {n}x  {term}')
        for row in result['read']:
            if row['reading'] != 'clear':
                self.stdout.write(f"- [{row['reading']}] {row['where']}: {row['text']}\n    read as: {row['restated']}")
        if opts['out']:
            Path(opts['out']).write_text(json.dumps(result, ensure_ascii=False, indent=2))
            self.stdout.write(f"Written to {opts['out']}.")
