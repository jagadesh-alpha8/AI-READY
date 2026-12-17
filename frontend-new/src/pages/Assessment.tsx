import { Link } from 'react-router-dom';
import { RequireSprint } from '../components/RequireSprint';
import { ErrorState, Notice, PageHeading, PageLink } from '../components/ui';
import { CapabilityRunControl } from '../components/Capability';
import { DEMO_MODE } from '../config/env';
import { RunHistory } from '../components/RunHistory';
import { PublishPanel } from '../workspace/PublishPanel';
import { useAccess } from '../hooks/useAccess';
import { useCapability } from '../hooks/useCapability';
import { useResource } from '../hooks/useResource';
import { getReviewStatus } from '../services/capability';
import { pathOf } from '../navigation';
import type { Sprint } from '../types/api';

export function Assessment() {
  return <RequireSprint>{(sprint) => <AssessmentBody sprint={sprint} />}</RequireSprint>;
}

/**
 * Assessment › Run and publish: the capability assessment (start a run, its runs, publication). The legacy audit CRI
 * (POST /sprints/{id}/score, its area bars and controls) is no longer shown here (16 Dec 2026): it confused people next
 * to the current result. The backend and its data are unchanged. Staff get the same "What the college sees" panel as
 * the demo page (workspace/AssessmentPage.tsx), to write report text, publish and withdraw (17 Dec 2026).
 */
function AssessmentBody({ sprint }: { sprint: Sprint }) {
  const cap = useCapability(sprint.id);
  const { staff } = useAccess();
  const reviewStatus = useResource(() => getReviewStatus(sprint.id), `review-status:${sprint.id}`);

  return (
    <>
      <PageHeading page="assessment" />
      {!!reviewStatus.data?.review_questions_awaiting && (
        <Notice tone="info">
          {/* Counted from the documents as they are now, for the next run; the published result does not depend on it. */}
          {reviewStatus.data.review_questions_awaiting} review question{reviewStatus.data.review_questions_awaiting === 1 ? '' : 's'} on the current documents {reviewStatus.data.review_questions_awaiting === 1 ? 'is' : 'are'} waiting.
          {' '}{cap.run.data ? 'They affect only the next assessment run, not the result already shown. ' : ''}Answer them before you start a run:{' '}
          <Link className="link-button" to={`${pathOf('questionnaire')}?tab=facts`}>Facts to settle</Link>.
        </Notice>
      )}
      <CapabilityRunControl sprintId={sprint.id} cap={cap} />
      {!!cap.error && <ErrorState error={cap.error} onRetry={() => void cap.runs.refetch()} title="Could not load the capability assessment" />}
      {DEMO_MODE && cap.run.data?.assessment && (
        <Notice tone="info">
          The result, area by area, is on <PageLink to="cri" className="link-button">Results</PageLink>. The follow-up
          questions are on the <PageLink to="questionnaire" className="link-button">Questionnaire</PageLink>.
        </Notice>
      )}
      {staff && <PublishPanel sprintId={sprint.id} cap={cap} />}
      {!DEMO_MODE && <RunHistory sprint={sprint} />}
    </>
  );
}
