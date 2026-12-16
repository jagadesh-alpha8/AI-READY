/**
 * Report readiness and publication are two separate states (components/ReportStates.tsx); this is the one line that
 * explains a combination a reader may misread. `ready` null: still checking.
 */
export function reportStatesNote(ready: boolean | null, published: boolean): string {
  if (ready === null) return '';
  if (ready && !published) return 'The reports are ready, but the college sees them only once this result is published.';
  if (!ready && published) return 'The college sees this result but cannot download its reports until they are ready.';
  if (!ready && !published) return 'Neither ready nor published: the college sees nothing of this result yet.';
  return 'The college can open and download these reports.';
}
