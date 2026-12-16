import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { Empty } from '../components/ui';
import { useAccess } from '../hooks/useAccess';
import type { useCapability } from '../hooks/useCapability';
import { pathOf } from '../navigation';

/**
 * A result screen with nothing to show. When a result exists but InGage has not published it yet
 * (capability/publication.py), the college is told it is being prepared, never asked to run the assessment again.
 */
export function NoResult({ cap, children, action }: {
  cap: Pick<ReturnType<typeof useCapability>, 'shown'>; children: ReactNode; action?: ReactNode;
}) {
  const { canSee } = useAccess();
  if (cap.shown.preparing) {
    return (
      <Empty title="Your result is being prepared">
        It appears here as soon as its reports are written.
      </Empty>
    );
  }
  return (
    // Run and publish is InGage staff's: a college is not sent to a page it cannot open.
    <Empty title="No result yet" action={action ?? (canSee('assessment') && <Link className="btn primary" to={pathOf('assessment')}>Go to the assessment</Link>)}>
      {children}
    </Empty>
  );
}
