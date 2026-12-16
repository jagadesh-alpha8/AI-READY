import { Pill } from './ui';

/**
 * Two separate states of one result, side by side, for InGage staff (16 Dec 2026):
 * - its reports: ready, or still being prepared (GET .../report-readiness, the source of truth for report availability);
 * - its publication: published to the college, or internal (the run list's `published`).
 * A report can be ready while its result is still internal, and a result can be published while its reports are
 * still being prepared. The stored sprint status ("Report ready") is not used here.
 */
export function ReportStates({ ready, published, checking = false, publicationOnly = false, writing = false }: {
  ready: boolean | null; published: boolean; checking?: boolean;
  /** A job is writing the reports' text now (readiness.preparation.running): only then "being prepared". */
  writing?: boolean;
  /** Readiness not asked for (an older run on Run and publish) or not known: show the publication alone. */
  publicationOnly?: boolean;
}) {
  return (
    <div className="pill-stack report-states" aria-label="Report and publication state">
      {publicationOnly ? null : checking || ready === null ? <Pill tone="neutral" label="Checking the reports…" />
        : ready ? <Pill tone="good" label="Reports ready" /> : writing ? <Pill tone="warn" label="Reports being prepared" /> : <Pill tone="bad" label="Reports not ready" />}
      {published ? <Pill tone="good" label="Published to college" /> : <Pill tone="neutral" label="Not published: internal" />}
    </div>
  );
}
