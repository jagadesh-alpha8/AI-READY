import { useState } from 'react';
import { FactDetailDialog } from '../components/FactDetail';
import { RequireSprint } from '../components/RequireSprint';
import { ActionDialog, Empty, ErrorState, Loading, Notice, PageHeading, PageLink, Pager, Pill, Stat, Table, type DialogField } from '../components/ui';
import { useAccess } from '../hooks/useAccess';
import { useResource } from '../hooks/useResource';
import { confirmFact, correctFact, getSprintFactFacets, listSprintFactsPage, rejectFact, requestFactEvidence } from '../services/facts';
import { listEvidenceAssignees } from '../services/evidenceRequests';
import type { EvidenceAssignee } from '../types/workflow';
import type { Fact, FactFacets, Page, Sprint } from '../types/api';
import { dateTime, pct, valueText } from '../utils/format';
import { factDecidedBy, isHighRisk, REVIEW_FILTERS, type ReviewFilter } from '../utils/review';

const PAGE_SIZE = 20;

/** What each decision tells the reviewer once it is saved. */
const DONE_TEXT: Record<Decision, string> = {
  approve: 'fact confirmed. It is now marked Confirmed; scores use it the next time the assessment runs.',
  edit: 'correction saved. The fact now has the corrected value; the earlier value is kept in its history.',
  reject: 'fact rejected.',
  insufficient: 'evidence requested. The person you chose has been notified.',
};


type Decision = 'approve' | 'reject' | 'edit' | 'insufficient';

type Assignees = { value: string; label: string }[];
const DIALOGS: Record<Decision, { title: string; confirm: string; danger?: boolean; fields: (f: Fact, people: Assignees) => DialogField[] }> = {
  // Section C (16 Dec 2026): "Confirm fact" accepts the current value as it is (POST /facts/{id}/confirm, unchanged).
  approve: { title: 'Confirm fact', confirm: 'Confirm fact', fields: () => [{ name: 'reason', label: 'Why is this value correct?', type: 'textarea', required: true, initial: 'Matches the source document.' }] },
  reject: { title: 'Reject evidence', confirm: 'Reject', danger: true, fields: () => [{ name: 'reason', label: 'Why is it rejected?', type: 'textarea', required: true }] },
  edit: { title: 'Edit: correct the value', confirm: 'Save correction', fields: (f) => [
    { name: 'value', label: 'Correct value', required: true, initial: valueText(f.value) },
    { name: 'reason', label: 'Reason (the previous value is kept in history)', type: 'textarea', required: true },
  ] },
  // Section B (16 Dec 2026): a request names who provides the evidence and by when; that person is notified.
  insufficient: { title: 'Mark evidence insufficient', confirm: 'Request evidence', fields: (_f, people) => [
    { name: 'evidence_needed', label: 'What evidence is needed?', type: 'textarea', required: true },
    { name: 'reason', label: 'Why is it needed?', type: 'textarea', required: true },
    { name: 'assigned_to', label: 'Who should provide it?', type: 'select', required: true, options: people },
    { name: 'due_date', label: 'Due date', type: 'date', required: true },
  ] },
};

/** Reviewers approve, reject, edit or mark evidence insufficient; each decision is kept with reviewer, time and reason. */
export function EvidenceReview() {
  return <RequireSprint>{(sprint) => <ReviewBody sprint={sprint} />}</RequireSprint>;
}

function ReviewBody({ sprint }: { sprint: Sprint }) {
  const { can } = useAccess();
  const [page, setPage] = useState(1);
  const [status, setReviewFilter] = useState<ReviewFilter>('extracted');
  const setStatus = (next: ReviewFilter) => { setReviewFilter(next); setPage(1); };
  const facets = useResource<FactFacets>(() => getSprintFactFacets(sprint.id), sprint.id);
  const queue = useResource<Page<Fact>>(() => listSprintFactsPage(sprint.id, { status, page, page_size: PAGE_SIZE, ordering: 'confidence_score' }), `${sprint.id}:${status}:${page}`);
  const [action, setAction] = useState<{ fact: Fact; decision: Decision } | null>(null);
  // The college's active IQAC Coordinators (the server checks the choice again).
  const assignees = useResource<EvidenceAssignee[]>(() => listEvidenceAssignees(sprint.id), `assignees:${sprint.id}`, can('facts.review'));
  const people = (assignees.data || []).map((a) => ({ value: a.id, label: `${a.name} · ${a.email}` }));
  const [viewing, setViewing] = useState<Fact | null>(null);
  const [done, setDone] = useState('');

  const decide = async (fact: Fact, decision: Decision, v: Record<string, string>) => {
    if (decision === 'approve') await confirmFact(fact.id, v.reason);
    else if (decision === 'reject') await rejectFact(fact.id, v.reason);
    else if (decision === 'edit') await correctFact(fact.id, v.value, v.reason);
    else {
      if (v.due_date && v.due_date < new Date().toISOString().slice(0, 10)) throw new Error('The due date cannot be in the past.');
      await requestFactEvidence(fact.id, v.evidence_needed, v.reason, v.assigned_to, v.due_date, true);
    }
    setDone(`${fact.field_name}: ${DONE_TEXT[decision]}`);
    void queue.refetch();
    void facets.refetch();
  };

  /** Approve / Edit / Insufficient / Reject on one row; the same buttons appear in the full-fact view. */
  const decisionButtons = (f: Fact, before?: () => void) => {
    if (!can('facts.review')) return <span className="muted">View only</span>;
    if (f.can_act === false) return <span className="muted" title={f.act_blocked_reason}>{f.act_blocked_reason || 'Another role decides this'}</span>;
    const open = (decision: Decision) => { before?.(); setAction({ fact: f, decision }); };
    return (
      <div className="row-actions nowrap">
        <button className="primary-action small" onClick={() => open('approve')}>Confirm fact</button>
        <button className="secondary-button" title="Save a corrected value now" onClick={() => open('edit')}>Edit</button>
        <button className="secondary-button" onClick={() => open('insufficient')}>Insufficient</button>
        <button className="secondary-button danger-text" onClick={() => open('reject')}>Reject</button>
      </div>
    );
  };

  const s = facets.data?.status || {};
  return (
    <>
      <PageHeading page="review" actions={<PageLink to="gaps">Conflicts and gaps</PageLink>} />
      {done && <Notice tone="success" onClose={() => setDone('')}>{done}</Notice>}
      <div className="stat-grid">
        <Stat label="To check" value={facets.data ? s.extracted || 0 : '—'} note="Read from your documents, not yet checked" />
        <Stat label="Confirmed" value={facets.data ? s.confirmed || 0 : '—'} note="Checked and correct" />
        <Stat label="Corrected" value={facets.data ? s.corrected || 0 : '—'} note="Changed, with the original kept" />
        <Stat label="Set aside" value={facets.data ? (s.rejected || 0) + (s.evidence_requested || 0) : '—'} note="Rejected, or waiting for a document" />
      </div>
      <details className="ws-technical review-help">
        <summary>What Verified, Confirmed, Edit and Propose correction mean</summary>
        <ul className="plain-list">
          <li><b>Verified</b> is the system check: the verification rules compared the value with its source. It is not a decision.</li>
          <li><b>Confirmed</b> is the fact's review status: a reviewer (or, where the rules allow it, the rules themselves) accepted the value. The full-fact view says which.</li>
          <li><b>Confirm fact</b> records your review decision. It does not change any score now; scores are calculated when the assessment runs.</li>
          <li><b>Edit</b> saves a corrected value straight away, where you are allowed to decide this fact. <b>Propose correction</b> (in the full-fact view, only for a fact already confirmed or corrected) sends a new value to Verification › Proposed corrections, where another reviewer decides. A fact still to check is decided directly: Confirm fact, Edit or Reject.</li>
          <li><b>High risk</b> marks facts the verification rules rated high risk. Check them with extra care; Bulk confirm skips them.</li>
        </ul>
      </details>
      <div className="filter-bar" role="group" aria-label="Show facts by review status">
        {REVIEW_FILTERS.map((x) => (
          <button key={x.key} type="button" className={status === x.key ? 'primary-action small' : 'secondary-button'} aria-pressed={status === x.key}
            onClick={() => setStatus(x.key)}>{x.label}{facets.data && ` (${s[x.key] || 0})`}</button>
        ))}
      </div>
      {queue.loading && !queue.data ? <Loading /> : queue.error ? <ErrorState error={queue.error} onRetry={() => void queue.refetch()} /> :
        !queue.data?.results.length ? (status === 'extracted'
          ? <Empty title="Nothing to check">Every fact read from your documents has been checked.</Empty>
          : <Empty title={`No ${REVIEW_FILTERS.find((x) => x.key === status)!.label.toLowerCase()} facts`}>Facts appear here once they have this review status.</Empty>) : (
          <>
            <Table columns={['Review queue', 'Suggested fact', 'System check', 'Confidence', status === 'extracted' ? 'Decision' : 'Review status']}>
              {queue.data.results.map((f) => (
                <tr key={f.id}>
                  <td className="source-cell">{f.source_document_filename || 'No source'}{f.source_page && `, page ${f.source_page}`}</td>
                  <td>
                    <strong>{f.field_name}</strong>
                    <small className="cell-sub clamp-2" title={valueText(f.value)}>{valueText(f.value)}</small>
                    <button className="link-button" onClick={() => setViewing(f)}>View full fact</button>
                  </td>
                  <td><div className="pill-stack">{f.verification ? <Pill status={f.verification.status} label={f.verification.status_label} /> : 'Not verified yet'}
                    {isHighRisk(f) && <Pill tone="bad" label="High risk" />}</div></td>
                  <td>{pct(f.confidence_score)}</td>
                  <td className="decision-cell">{status === 'extracted' ? decisionButtons(f) : <>
                    <Pill status={f.status} />
                    {f.reviewed_at && <small className="cell-sub">{factDecidedBy(f) ? `By ${factDecidedBy(f)}` : 'Decided'} · {dateTime(f.reviewed_at)}</small>}
                  </>}</td>
                </tr>
              ))}
            </Table>
            <Pager page={page} count={queue.data.count} pageSize={PAGE_SIZE} onPage={setPage} />
          </>
        )}
      {viewing && (
        <FactDetailDialog fact={viewing} onClose={() => setViewing(null)} actions={(f) => decisionButtons(f, () => setViewing(null))} />
      )}
      {action && (
        <ActionDialog
          title={DIALOGS[action.decision].title}
          description={<><b>{action.fact.field_name}</b>: {valueText(action.fact.value)}{action.fact.source_snippet && <blockquote>{action.fact.source_snippet}</blockquote>}
            {isHighRisk(action.fact) && <p className="danger-text">The verification rules rated this fact high risk: check the source with care.</p>}
            {action.decision === 'approve' && <p className="muted">This accepts the value as it is and marks the fact Confirmed. Scores use it the next time the assessment runs.</p>}
            {action.decision === 'edit' && <p className="muted">Edit saves the corrected value now. Once a fact is confirmed or corrected, a later change goes through Propose correction in the full-fact view, where another reviewer decides it.</p>}
            {action.decision === 'insufficient' && assignees.data && !people.length && (
              <p className="danger-text">This college has no active IQAC Coordinator to ask yet. Add one under Institution › People first.</p>
            )}</>}
          fields={DIALOGS[action.decision].fields(action.fact, people)}
          confirmLabel={DIALOGS[action.decision].confirm}
          danger={DIALOGS[action.decision].danger}
          onSubmit={(v) => decide(action.fact, action.decision, v)}
          onClose={() => setAction(null)}
        />
      )}
    </>
  );
}
