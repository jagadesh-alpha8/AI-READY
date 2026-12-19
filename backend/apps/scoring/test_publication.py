"""The published result and the draft gate (capability/publication.py), on the product's own flow: staff publishing
(CAPABILITY_AUTO_PUBLISH off, as flow.SETTINGS has it) and results publishing themselves (on, the default)."""
from unittest.mock import patch

from django.test import override_settings
from rest_framework.test import APIClient, APITestCase

from . import test_next_steps as steps_tests
from . import test_product_flow as flow
from .models import DepthQuestion, CapabilityExecution, CapabilityExplanation, CapabilityPublication, CapabilityRun, SecondLayerJob


@override_settings(**flow.SETTINGS)
class PublicationTests(APITestCase):
    publication_rules = True   # the real rule: publication_fixtures leaves it in place
    setUp_flow = flow.ProductFlowTests.setUp
    for _name in [n for n in dir(flow.ProductFlowTests) if n.startswith('reply_') or n in (
            'model', 'service', 'assess', 'post', 'run_queued', 'document')]:
        locals()[_name] = getattr(flow.ProductFlowTests, _name)
    del _name
    reply_next_step = steps_tests.NextStepsFlowTests.reply_next_step

    def setUp(self):
        self.setUp_flow()
        from apps.accounts.models import User
        self.staff = User.objects.create_user(username='consultant', email='consultant@example.com',
                                              role=User.Role.CONSULTANT)
        self.staff_client = APIClient()
        self.staff_client.force_authenticate(self.staff)

    # ------------------------------------------------------------------ helpers

    def publish(self, run, client=None, expect=200):
        response = (client or self.staff_client).post(f'{self.base}/publication',
                                                      {'run_id': str(run.pk) if run else None}, format='json')
        self.assertEqual(response.status_code, expect, getattr(response, 'data', None))
        return response

    def report(self, run, client=None, audience='summary', file='html'):
        return (client or self.client).get(f'{self.base}/{run.pk}/report', {'audience': audience, 'file': file})

    def readiness(self, run, client=None):
        return (client or self.staff_client).get(f'{self.base}/{run.pk}/report-readiness')

    def write_text(self, run, final=False):
        options = {'final': True} if final else {}
        for operation in ('explain', 'next_steps'):
            self.post(f'{self.base}/{run.pk}/second-layer/jobs', {'operation': operation, 'options': options},
                      key=f'{operation}-{final}', expect=202)
            self.run_queued()

    # ------------------------------------------------------------------ the published result

    def test_sprint_table_reads_the_shown_result_without_publishing(self):
        url = f'{self.base}/sprint-result'
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertIsNone(self.staff_client.get(url).data['stage'])
        run = self.assess()
        row = self.staff_client.get(url).data
        self.assertEqual(row['stage'], 'provisional')
        self.assertFalse(row['published'])
        self.assertFalse(row['ready'])
        self.assertEqual(row['follow_up']['questions'], 0)
        detail = self.staff_client.get(f'{self.base}/{run.pk}').data['assessment']['result']
        self.assertIsNotNone(row['result'])
        self.assertEqual(row['result'], {k: detail.get(k) for k in row['result']})
        self.publish(run)
        self.assertEqual(self.staff_client.get(url).data, {**row, 'published': True})
        self.assertEqual(self.client.get(url).status_code, 403)
        self.publish(None)
        self.assertFalse(self.staff_client.get(url).data['published'])

    def test_dashboard_assessment_columns_match_the_sprint_result(self):
        """The dashboard's batched assessment block (apps/dashboard/assessment.py) says what sprint-result says, at
        every step: nothing yet, a run in progress, a completed Stage 1 result with follow-up questions, published,
        withdrawn. Staff only; a college login gets null, and legacy CRI never stands in for the score."""
        url = f'{self.base}/sprint-result'

        def dash(client=None):
            rows = (client or self.staff_client).get('/api/v1/dashboard/').data['sprints']
            return next(r for r in rows if r['id'] == str(self.sprint.pk))['assessment']

        def check():
            a, r = dash(), self.staff_client.get(url).data
            self.assertEqual(a['stage'], r['stage'])
            if r['stage'] is None:
                self.assertEqual(a['run_status'], r.get('status'))
                self.assertIsNone(a['score'])
                self.assertIsNone(a['report_ready'])
                return a
            self.assertEqual(a['report_ready'], r['ready'])
            self.assertEqual(a['publication'] == 'published', r['published'])
            self.assertEqual({k: a['follow_up'][k] for k in ('answered', 'questions', 'closed')},
                             {k: r['follow_up'][k] for k in ('answered', 'questions', 'closed')})
            res = r['result']
            headline = res['score'] if res.get('score') is not None else res['exact_score']
            self.assertEqual(a['score'], None if headline is None else float(headline))
            return a

        a = check()
        self.assertEqual((a['stage'], a['run_status'], a['publication']), (None, None, 'not_published'))
        self.assertIsNone(dash(self.client))   # a college login: no assessment block

        self.sprint.overall_cri = 52.05   # a legacy CRI is kept, and never read as the AI-READY Score
        self.sprint.save(update_fields=['overall_cri'])
        pending = CapabilityRun.objects.create(sprint=self.sprint, inputs={}, inputs_hash='x' * 64)
        CapabilityExecution.objects.create(run=pending, sprint=self.sprint, idempotency_key='pending',
                                           request_hash='y' * 64, status='running')
        a = check()
        self.assertEqual((a['stage'], a['run_status'], a['score']), (None, 'running', None))
        CapabilityExecution.objects.filter(run=pending).update(status='failed')

        run = self.assess()
        a = check()
        self.assertEqual(a['stage'], 'provisional')
        self.assertEqual(a['follow_up'], {'answered': 0, 'questions': 0, 'percent': None, 'closed': False})
        self.assertNotEqual(a['score'], 52.05)

        common = {'run_ref': str(run.pk), 'kind': DepthQuestion.Kind.DEPTH, 'indicator_code': 'X1', 'text': 'q',
                  'spec_version': 't'}
        lead = DepthQuestion.objects.create(rank=1, status=DepthQuestion.Status.ANSWERED, **common)
        DepthQuestion.objects.create(rank=2, status=DepthQuestion.Status.OPEN, **common)
        DepthQuestion.objects.create(rank=3, status=DepthQuestion.Status.OPEN, **common)
        DepthQuestion.objects.create(rank=4, status=DepthQuestion.Status.LINKED, linked_to=lead, **common)
        a = check()
        self.assertEqual(a['follow_up'], {'answered': 1, 'questions': 3, 'percent': 33, 'closed': False})

        self.publish(run)
        self.assertEqual(check()['publication'], 'published')
        self.publish(None)
        self.assertEqual(check()['publication'], 'withdrawn')

    def test_a_college_sees_only_what_staff_publish(self):
        run = self.assess()
        listed = self.client.get(self.base).data
        self.assertIsNone(listed['published'])
        # Completed but not published: the coordinator can't read its score, its evidence or its reports.
        for url in ('', '/evidence', '/report', '/report-readiness', '/recommendations'):
            self.assertEqual(self.client.get(f'{self.base}/{run.pk}{url}').status_code, 403, url)
        # Staff read it, and the coordinator can't publish.
        self.assertEqual(self.staff_client.get(f'{self.base}/{run.pk}').status_code, 200)
        self.publish(run, client=self.client, expect=403)
        self.assertEqual(self.client.get(f'{self.base}/publication').status_code, 403)

        first = self.publish(run).data
        self.assertTrue(first['changed'])
        self.assertEqual(first['published']['run_id'], str(run.pk))
        self.assertEqual(first['published']['stage'], 'provisional')
        self.assertFalse(self.publish(run).data['changed'])   # the same run again changes nothing
        self.assertEqual(CapabilityPublication.objects.count(), 1)

        self.assertEqual(self.client.get(f'{self.base}/{run.pk}').status_code, 200)
        self.assertEqual(self.client.get(self.base).data['published']['run_id'], str(run.pk))
        # The full detail and the model traces stay with staff (audit, 26 Nov): a college gets the screens' detail.
        staff_full = self.staff_client.get(f'{self.base}/{run.pk}', {'traces': 1}).data
        college_full = self.client.get(f'{self.base}/{run.pk}', {'traces': 1}).data
        self.assertIn('traces', staff_full['assessment'])
        self.assertNotIn('traces', college_full['assessment'])
        self.assertEqual(college_full['version'], self.client.get(f'{self.base}/{run.pk}').data['version'])

        # Withdrawn: the coordinator is refused again; the history keeps both choices, newest first.
        withdrawn = self.publish(None).data
        self.assertIsNone(withdrawn['published'])
        self.assertEqual([h['withdrawn'] for h in withdrawn['history']], [True, False])
        self.assertEqual(self.client.get(f'{self.base}/{run.pk}').status_code, 403)
        self.assertFalse(self.publish(None).data['changed'])

        row = CapabilityPublication.objects.first()
        with self.assertRaises(ValueError):
            row.save()
        with self.assertRaises(ValueError):
            row.delete()

    def test_a_college_gets_no_staff_notes_costs_or_unpublished_runs(self):
        """Workflow audit, 17 Dec 2026, finding 1: the shared run list and detail answer a college login with the
        published result only, without staff's note, who published it, costs or the run's internal details."""
        hidden_run = ('requests_reserved', 'reserved_cost_usd', 'heartbeat_at', 'rubric_version', 'current_rubric_version',
                      'current_assessment_protocol', 'assessment_protocol_current', 'refines_run_id')
        run = self.assess()
        # Completed but not published: not listed for the college; staff see it.
        self.assertEqual(self.client.get(self.base).data['results'], [])
        self.assertEqual([r['id'] for r in self.staff_client.get(self.base).data['results']], [str(run.pk)])
        response = self.staff_client.post(f'{self.base}/publication', {'run_id': str(run.pk), 'note': 'Internal: check C3'},
                                          format='json')
        self.assertEqual(response.status_code, 200, response.data)

        college = self.client.get(self.base).data
        self.assertEqual(college['published'], {'run_id': str(run.pk), 'stage': 'provisional', 'provisional_run_id': None,
                                                'published_at': college['published']['published_at']})
        self.assertEqual([r['id'] for r in college['results']], [str(run.pk)])
        for item in college['results']:
            for key in hidden_run:
                self.assertNotIn(key, item)
        detail = self.client.get(f'{self.base}/{run.pk}').data
        for key in hidden_run:
            self.assertNotIn(key, detail)

        # Staff keep everything, the history included.
        staff = self.staff_client.get(self.base).data
        self.assertEqual(staff['published']['note'], 'Internal: check C3')
        self.assertIn('published_by', staff['published'])
        self.assertIn('reserved_cost_usd', staff['results'][0])
        self.assertIn('reserved_cost_usd', self.staff_client.get(f'{self.base}/{run.pk}').data)
        self.assertEqual(self.staff_client.get(f'{self.base}/publication').data['history'][0]['note'], 'Internal: check C3')

        # The background jobs: progress for the college, their cost and the budget for staff only.
        self.write_text(run)
        jobs_url = f'{self.base}/{run.pk}/second-layer/jobs'
        college_jobs = self.client.get(jobs_url).data
        self.assertIsNone(college_jobs['budget'])
        self.assertTrue(college_jobs['results'])
        for job in college_jobs['results']:
            self.assertNotIn('usd_reserved', job)
            self.assertNotIn('requests_reserved', job)
        one = college_jobs['results'][0]['id']
        self.assertNotIn('usd_reserved', self.client.get(f'{jobs_url}/{one}').data)
        staff_jobs = self.staff_client.get(jobs_url).data
        self.assertIn('usd_reserved', staff_jobs['results'][0])
        self.assertIn('usd_reserved', self.staff_client.get(f'{jobs_url}/{one}').data)

    def test_runs_and_background_jobs_are_started_and_stopped_by_staff(self):
        """Workflow audit, 17 Dec 2026, finding 2: an IQAC coordinator can manage the sprint, but starting or
        cancelling an assessment run or a background job is InGage's. The college answers and finishes."""
        start = {'population': 'All faculty and students', 'reference_period': '2024-25'}
        refused = self.client.post(self.base, start, format='json', HTTP_IDEMPOTENCY_KEY='college-run')
        self.assertEqual(refused.status_code, 403)
        self.assertFalse(CapabilityExecution.objects.exists())

        run = self.assess()   # staff start it (the operator)
        jobs = f'{self.base}/{run.pk}/second-layer/jobs'
        # Unpublished: the college reads no jobs of it, and starts none.
        self.assertEqual(self.client.get(jobs).status_code, 403)
        self.assertEqual(self.staff_client.get(jobs).status_code, 200)
        self.publish(run)
        self.assertEqual(self.client.get(jobs).status_code, 200)

        for operation, options in (('questions', {}), ('checks', {}), ('depth', {}), ('explain', {}),
                                   ('next_steps', {}), ('plan', {}), ('rejudge', {}),
                                   ('rejudge', {'close': True, 'publish': False, 'replace': True})):
            response = self.client.post(jobs, {'operation': operation, 'options': options}, format='json',
                                        HTTP_IDEMPOTENCY_KEY=f'college-{operation}-{len(options)}')
            self.assertEqual(response.status_code, 403, (operation, options))
        self.assertFalse(SecondLayerJob.objects.exists())

        # Finishing is the college's: it gets past the role check (the stage's own rules then decide).
        finish = self.client.post(jobs, {'operation': 'rejudge', 'options': {'close': True}}, format='json',
                                  HTTP_IDEMPOTENCY_KEY='college-finish')
        self.assertNotEqual(finish.status_code, 403, getattr(finish, 'data', None))

        # Stopping a job or a run is staff's too (the college's finishing job is the one waiting).
        job_id = finish.data['id'] if finish.status_code == 202 else self.post(
            jobs, {'operation': 'explain'}, key='staff-explain', expect=202).data['id']
        self.assertEqual(self.client.post(f'{jobs}/{job_id}/cancel').status_code, 403)
        self.assertEqual(SecondLayerJob.objects.get(pk=job_id).status, 'queued')
        self.assertEqual(self.staff_client.post(f'{jobs}/{job_id}/cancel').status_code, 200)
        self.assertEqual(self.client.post(f'{self.base}/{run.pk}/cancel').status_code, 403)

    def test_a_run_in_progress_shows_a_college_no_judgments(self):
        from unittest import mock
        from .capability import views
        run = self.assess()
        self.publish(run)
        light = views.RunView.light

        def going(view, execution, run_view):   # the detail of a run still assessing: judgments so far
            return {**light(view, execution, run_view), 'partial_decisions': [{'condition_id': 'AIQIF-C1.1.F1', 'credit': 1}]}
        with mock.patch.object(views.RunView, 'light', going):
            self.assertTrue(self.staff_client.get(f'{self.base}/{run.pk}').data['partial_decisions'])
            self.assertEqual(self.client.get(f'{self.base}/{run.pk}').data['partial_decisions'], [])

    def test_only_a_completed_run_of_this_assessment_can_be_published(self):
        from .capability.storage import create_run
        pending = create_run(institution_id=self.institution.pk, sprint_id=self.sprint.pk)
        CapabilityExecution.objects.create(run=pending, sprint=self.sprint, idempotency_key='pending',
                                           request_hash='pending', status='running')
        self.publish(pending, expect=400)
        # A run that has not completed carries no score: the coordinator still sees it in progress.
        self.assertEqual(self.client.get(f'{self.base}/{pending.pk}').status_code, 200)
        from apps.sprints.models import Sprint
        other = Sprint.objects.create(institution=self.institution)
        elsewhere = create_run(institution_id=self.institution.pk, sprint_id=other.pk)
        CapabilityExecution.objects.create(run=elsewhere, sprint=other, idempotency_key='x', request_hash='x',
                                           status='completed')
        self.publish(elsewhere, expect=400)
        self.assertFalse(CapabilityPublication.objects.exists())

    def test_a_final_result_is_published_by_staff_and_brings_its_stage_one(self):
        provisional = self.assess()
        self.publish(provisional)
        jobs_url = f'{self.base}/{provisional.pk}/second-layer/jobs'
        self.post(jobs_url, {'operation': 'rejudge', 'options': {'close': True}}, key='close', expect=202)
        final = CapabilityRun.objects.get(pk=self.run_queued()[0].final_run_id)
        # Never published by itself: the college still sees its Stage 1 result.
        self.assertEqual(self.client.get(self.base).data['published']['run_id'], str(provisional.pk))
        self.assertEqual(self.client.get(f'{self.base}/{final.pk}').status_code, 403)
        published = self.publish(final).data['published']
        self.assertEqual((published['stage'], published['provisional_run_id']), ('final', str(provisional.pk)))
        self.assertEqual(self.client.get(f'{self.base}/{final.pk}').status_code, 200)
        # Its Stage 1 run stays readable: the Reports page offers both, and the questions belong to it.
        self.assertEqual(self.client.get(f'{self.base}/{provisional.pk}').status_code, 200)

    # ------------------------------------------------------------------ the draft gate

    def test_reports_wait_for_their_text_and_staff_see_the_draft(self):
        run = self.assess()
        self.publish(run)
        state = self.readiness(run).data
        self.assertFalse(state['ready'])
        self.assertIn('The score explanations have not been written.', state['reasons'])
        self.assertIn('The next steps have not been written.', state['reasons'])
        # The coordinator reads the same state, and can't download either report yet.
        self.assertEqual(self.readiness(run, client=self.client).data['reasons'], state['reasons'])
        for audience in ('summary', 'detailed'):
            for file in ('html', 'pdf'):
                refused = self.report(run, audience=audience, file=file)
                self.assertEqual((refused.status_code, refused.data['detail'].code), (409, 'report_draft'))
        # The technical appendix and the JSON are InGage's, ready or not.
        for audience, file in (('leadership', 'html'), ('evidence', 'pdf'), ('summary', 'json')):
            self.assertEqual(self.report(run, audience=audience, file=file).status_code, 403, (audience, file))
        # Staff get the draft, marked on every page.
        html = self.report(run, client=self.staff_client)
        self.assertEqual((html.status_code, html['X-Report-Draft']), (200, '1'))
        self.assertIn('DRAFT', html.content.decode())
        pdf = self.report(run, client=self.staff_client, file='pdf')
        self.assertEqual((pdf.status_code, pdf['X-Report-Draft']), (200, '1'))
        self.assertEqual(self.report(run, client=self.staff_client, audience='evidence').status_code, 200)

        self.write_text(run)
        state = self.readiness(run).data
        self.assertTrue(state['ready'], state)
        self.assertEqual(state['next_steps']['written_steps'], state['next_steps']['steps'])
        for audience in ('summary', 'detailed'):
            ready = self.report(run, audience=audience)
            self.assertEqual(ready.status_code, 200, audience)
            self.assertNotIn('X-Report-Draft', ready)
            self.assertNotIn('DRAFT', ready.content.decode())
        self.assertEqual(self.report(run, file='pdf').status_code, 200)

        # An area's text on plain wording makes it a draft again (the newest stored explanations count).
        row = CapabilityExplanation.objects.filter(run=run).order_by('-created_at').first()
        payload = dict(row.payload)
        area = next(iter(payload['areas']))
        payload['areas'] = {**payload['areas'], area: {**payload['areas'][area], 'fallback': True}}
        payload['requirements'] = {k: {**v, 'fallback': True} for k, v in list(payload['requirements'].items())[:2]}
        payload['requirements'].update({k: v for k, v in row.payload['requirements'].items()
                                        if k not in payload['requirements']})
        CapabilityExplanation.objects.create(run=run, event_id=row.event_id, version=row.version, payload=payload)
        state = self.readiness(run).data
        self.assertFalse(state['ready'])
        self.assertEqual(state['explanations']['areas_on_plain_wording'], [area])
        self.assertEqual(state['explanations']['others_on_plain_wording'], 2)
        self.assertEqual(self.report(run).status_code, 409)

    def test_text_written_by_an_earlier_version_is_written_again(self):
        run = self.assess()
        self.write_text(run)
        row = CapabilityExplanation.objects.filter(run=run).order_by('-created_at').first()
        CapabilityExplanation.objects.create(run=run, event_id=row.event_id, version='explanations-0.2',
                                             payload={**row.payload, 'version': 'explanations-0.2'})
        state = self.readiness(run).data
        self.assertFalse(state['ready'])
        self.assertIn('earlier version (explanations-0.2)', state['reasons'][0])

    def make_older(self, run):
        """A result from before 17 Dec 2026 (publication.LEGACY_TEXT_BEFORE)."""
        from datetime import datetime, timezone
        CapabilityExecution.objects.filter(run=run).update(created_at=datetime(2026, 11, 20, tzinfo=timezone.utc))

    def test_an_older_result_keeps_its_earlier_text_for_downloads_only(self):
        run = self.assess()
        self.make_older(run)
        self.write_text(run)
        row = CapabilityExplanation.objects.filter(run=run).order_by('-created_at').first()
        CapabilityExplanation.objects.create(run=run, event_id=row.event_id, version='explanations-0.2',
                                             payload={**row.payload, 'version': 'explanations-0.2'})
        state = self.readiness(run).data
        self.assertTrue(state['ready'], state)
        self.assertTrue(state['legacy'])
        self.assertTrue(any('before 17 Dec 2026' in w for w in state['warnings']))
        # Automatic publishing still uses the full check: it does not publish the older text by itself.
        from .capability.publication import publish_if_ready, readiness, strictly_ready
        self.assertFalse(strictly_ready(readiness(CapabilityExecution.objects.get(run=run))))
        with override_settings(CAPABILITY_AUTO_PUBLISH=True):
            self.assertIsNone(publish_if_ready(run.pk))
        self.assertFalse(CapabilityPublication.objects.filter(run=run).exists())
        # Published by staff, the college opens and downloads it, without the draft mark.
        self.publish(run)
        ready = self.report(run)
        self.assertEqual(ready.status_code, 200)
        self.assertNotIn('X-Report-Draft', ready)
        self.assertEqual(self.report(run, file='pdf').status_code, 200)

    def test_an_older_result_without_its_text_still_waits(self):
        run = self.assess()
        self.make_older(run)
        self.publish(run)
        state = self.readiness(run).data
        self.assertFalse(state['ready'])
        self.assertIn('The score explanations have not been written.', state['reasons'])
        self.assertEqual(self.report(run).status_code, 409)


@override_settings(**{**flow.SETTINGS, 'CAPABILITY_AUTO_PUBLISH': True})
class AutomaticPublicationTests(APITestCase):
    """Siddharth, 26 Nov: the report should come out by itself after the sprint. A completed result has its text
    written by jobs that start on their own, one after the other, and publishes itself once its reports pass the
    draft gate; a final result then replaces the Stage 1 one, never the other way round; a staff withdrawal stops it."""
    publication_rules = True
    setUp_flow = flow.ProductFlowTests.setUp
    for _name in [n for n in dir(flow.ProductFlowTests) if n.startswith('reply_') or n in (
            'model', 'service', 'assess', 'post', 'run_queued', 'document')]:
        locals()[_name] = getattr(flow.ProductFlowTests, _name)
    del _name
    reply_next_step = steps_tests.NextStepsFlowTests.reply_next_step
    setUp = PublicationTests.setUp
    publish = PublicationTests.publish
    readiness = PublicationTests.readiness

    def assess_and_queue(self):
        with patch(f'{flow.JOBS}.dispatch', side_effect=lambda job_id, task_id: self.queued.append(job_id)), \
                self.captureOnCommitCallbacks(execute=True):
            return self.assess()

    def shown(self, staff=False):
        """The current publication as the college reads it, or as staff do (who published it is staff's only)."""
        return (self.staff_client if staff else self.client).get(self.base).data['published']

    def test_a_result_publishes_itself_once_its_reports_are_written(self):
        provisional = self.assess_and_queue()
        self.assertIsNone(self.shown())   # nothing yet: the text is being written
        self.assertEqual([SecondLayerJob.objects.get(pk=j).operation for j in self.queued], ['next_steps'])
        # Once the Stage 1 result is published, its follow-up questions are planned without a staff step.
        self.assertEqual([j.operation for j in self.run_queued()], ['next_steps', 'explain', 'questions'])
        self.assertTrue(DepthQuestion.objects.filter(run_ref=str(provisional.pk)).exists())
        shown = self.shown(staff=True)
        self.assertNotIn('published_by', self.shown())
        self.assertEqual((shown['run_id'], shown['stage'], shown['published_by']), (str(provisional.pk), 'provisional', None))
        self.assertTrue(self.readiness(provisional).data['ready'])
        self.assertEqual(self.client.get(f'{self.base}/{provisional.pk}/report', {'audience': 'summary'}).status_code, 200)

        # Closing the follow-up stage: the final result's text is written, then it replaces the Stage 1 result.
        self.post(f'{self.base}/{provisional.pk}/second-layer/jobs', {'operation': 'rejudge', 'options': {'close': True}},
                  key='close', expect=202)
        done = self.run_queued()
        self.assertEqual([j.operation for j in done], ['rejudge', 'next_steps', 'explain'])
        self.assertTrue(all(j.options.get('final') for j in done[1:]))
        final = CapabilityRun.objects.get(pk=done[0].final_run_id)
        shown = self.shown()
        self.assertEqual((shown['run_id'], shown['stage']), (str(final.pk), 'final'))
        self.assertTrue(self.readiness(final).data['ready'])
        # A Stage 1 result never takes the place of a final one.
        from .capability.publication import publish_if_ready
        self.assertIsNone(publish_if_ready(provisional.pk))
        self.assertEqual(self.shown()['run_id'], str(final.pk))

    def test_the_follow_up_stage_runs_itself_for_the_college(self):
        provisional = self.assess_and_queue()
        self.run_queued()   # text written, Stage 1 published, questions planned
        base = f'{self.base}/{provisional.pk}'
        question = DepthQuestion.objects.filter(run_ref=str(provisional.pk), kind='depth', status='open').first()
        self.post(f'{base}/questions/{question.pk}/responses',
                  {'answer': '85 of 120 faculty completed the programme.', 'document_ids': [self.document(flow.ATTACHMENT)]},
                  expect=201)
        # The answer is checked, and then judged for depth with no staff step, so closing never waits on one.
        self.assertEqual([j.operation for j in self.run_queued()], ['checks', 'depth'])
        from .capability.publication import keep_going
        self.assertIsNone(keep_going(provisional))   # judged since the latest answer: nothing more to do
        close = self.client.post(f'{base}/second-layer/jobs', {'operation': 'rejudge', 'options': {'close': True}},
                                 format='json', HTTP_IDEMPOTENCY_KEY='close')
        self.assertEqual(close.status_code, 202, close.data)

    def test_a_college_answers_only_on_a_result_it_can_see(self):
        with override_settings(CAPABILITY_AUTO_PUBLISH=False):
            run = self.assess()
        base = f'{self.base}/{run.pk}'
        for url in ('/questions', '/additional-evidence'):
            self.assertEqual(self.client.get(f'{base}{url}').status_code, 403, url)
            self.assertNotEqual(self.staff_client.get(f'{base}{url}').status_code, 403, url)
        self.publish(run)
        self.assertEqual(self.client.get(f'{base}/questions').status_code, 200)

    def test_a_staff_withdrawal_stops_it(self):
        provisional = self.assess_and_queue()
        self.run_queued()
        self.assertEqual(self.shown()['run_id'], str(provisional.pk))
        self.publish(None)   # staff withdraw
        from .capability.publication import keep_going, publish_if_ready
        self.assertIsNone(publish_if_ready(provisional.pk))
        self.assertIsNone(keep_going(provisional))
        self.assertIsNone(self.shown())
        self.publish(provisional)   # staff choose again
        self.assertEqual(self.shown(staff=True)['published_by'], self.staff.get_full_name() or self.staff.email)

    def test_text_that_fails_its_checks_stops_the_chain(self):
        with override_settings(CAPABILITY_AUTO_PUBLISH=False):
            provisional = self.assess_and_queue()
        # The explanations were written but an area is on plain wording: no next job, nothing published.
        from .capability import explanations
        CapabilityExplanation.objects.create(
            run=provisional, event_id=provisional.events.get(state='completed').pk, version=explanations.VERSION,
            payload={'version': explanations.VERSION, 'areas': {'AIQIF-C1': {'fallback': True}}, 'indicators': {},
                     'requirements': {}, 'fallbacks': ['AIQIF-C1']})
        from .capability.publication import keep_going
        with patch(f'{flow.JOBS}.dispatch', side_effect=lambda job_id, task_id: self.queued.append(job_id)), \
                self.captureOnCommitCallbacks(execute=True):
            job = keep_going(provisional)
        self.assertIsNotNone(job)   # the next steps are still missing: that job starts
        self.assertEqual(job.operation, 'next_steps')
        self.run_queued()
        self.assertFalse(self.readiness(provisional).data['ready'])
        self.assertIsNone(self.shown())
        self.assertIsNone(keep_going(provisional))   # written at the current versions, still not ready: staff decide

    @override_settings(CAPABILITY_AUTO_PUBLISH=False)
    def test_switched_off_staff_publish(self):
        self.assess_and_queue()
        self.assertEqual(self.queued, [])
        self.assertIsNone(self.shown())
