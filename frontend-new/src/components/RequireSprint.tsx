import type { ReactNode } from 'react';
import { useSprint } from '../context/SprintContext';
import { useAccess } from '../hooks/useAccess';
import type { Sprint } from '../types/api';
import { Empty, ErrorState, Loading, PageLink } from './ui';

/** Renders `children(sprint)` once an audit sprint is selected; otherwise the right loading / error / empty state. */
export function RequireSprint({ children }: { children: (sprint: Sprint) => ReactNode }) {
  const { sprint, loading, error, reload } = useSprint();
  const { canSee } = useAccess();
  if (loading && !sprint) return <Loading />;
  if (error && !sprint) return <ErrorState error={error} onRetry={() => void reload()} />;
  if (!sprint) {
    // Onboarding is InGage staff's (Manage › New institution): a college is told who sets the assessment up.
    if (!canSee('onboarding')) {
      return <Empty title="Your assessment is not set up yet">InGage sets up your institution's assessment with you; this screen opens once it is.</Empty>;
    }
    return (
      <Empty title="No audit sprint yet" action={<PageLink to="onboarding" className="primary-action">Start onboarding</PageLink>}>
        This screen works on an audit sprint. Create the institution and its first sprint in onboarding.
      </Empty>
    );
  }
  return <>{children(sprint)}</>;
}
