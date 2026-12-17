import { useState } from 'react';
import { Link } from 'react-router-dom';
import { pathOf } from '../navigation';
import { RequireSprint } from '../components/RequireSprint';
import { ActionDialog, Empty, ErrorState, KeyValues, Loading, Notice, PageHeading, Pager, Panel, Pill, Stat, Table, Tabs } from '../components/ui';
import { useAccess } from '../hooks/useAccess';
import { useResource } from '../hooks/useResource';
import { useRunner } from '../hooks/useRunner';
import {
  bulkConfirmFacts, decideCorrection, getShadowReport, getVerificationSummary, listSprintCorrections,
  listSprintFactsPage, reverifySprint,
} from '../services/facts';
import type { Fact, Page, Sprint } from '../types/api';
import type { CorrectionProposal, VerificationSummary } from '../types/workflow';
import { dateTime, humanize, tidyText, valueText } from '../utils/format';
import { bulkBlock, isHighRisk } from '../utils/review';

// Guided review moved to Assessment › Facts to settle (16 Dec 2026): the same questions, answers and decisions,
// with Defer, Cannot establish and the held-back questions there.
const TABS = [
  { key: 'summary', label: 'Verification' },
  { key: 'corrections', label: 'Proposed corrections' },
  { key: 'bulk', label: 'Bulk confirm' },
] as const;
type Tab = (typeof TABS)[number]['key'];

export function Verification() {
  return <RequireSprint>{(sprint) => <Body sprint={sprint} />}</RequireSprint>;
}

function Body({ sprint }: { sprint: Sprint }) {
  const [tab, setTab] = useState<Tab>('summary');
  return (
    <>
      <PageHeading page="verification" />
      <Notice tone="info">Guided review is now <Link to={`${pathOf('questionnaire')}?tab=facts`}>Facts to settle</Link>, under Assessment: the same questions and answers, with Defer, Cannot establish and the held-back questions.</Notice>
      <Tabs tabs={TABS} value={tab} onChange={setTab} label="Verification views" />
      {tab === 'summary' && <Summary sprint={sprint} />}
      {tab === 'corrections' && <Corrections sprint={sprint} />}
      {tab === 'bulk' && <BulkConfirm sprint={sprint} />}
    </>
  );
}

// --- verification summary, shadow report, re-verify ---------------------------------------------------------

function Summary({ sprint }: { sprint: Sprint }) {
  const { can, staff } = useAccess();
  const summary = useResource<VerificationSummary>(() => getVerificationSummary(sprint.id), `vs:${sprint.id}`);
  const [shadow, setShadow] = useState<Record<string, unknown> | null>(null);
  const { busy, msg, setMsg, run } = useRunner();
  const s = summary.data;
  return (
    <>
      {msg && <Notice tone={msg.tone} onClose={() => setMsg(null)}>{msg.text}</Notice>}
      {summary.loading && !s ? <Loading /> : summary.error ? <ErrorState error={summary.error} onRetry={() => void summary.refetch()} /> : s && (
        <>
          <div className="stat-grid">
            <Stat label="Facts" value={s.workload.facts} note={`${s.workload.verified_once} verified at least once`} />
            <Stat label="Confirmed by the rules" value={s.workload.auto_verified} note={s.mode === 'enforce' ? 'Enforce mode: confirmed automatically' : 'Shadow mode: recorded only'} />
            <Stat label="Sent to people" value={s.workload.sent_to_review} note="Facts the rules could not settle" />
            <Stat label="Reviewer overrides" value={s.workload.reviewer_overrides} note={`Policy ${s.policy_version}`} />
          </div>
          <Panel title="Outcomes" actions={(
            <div className="row-actions">
              {can('sprint.manage') && <button className="secondary-button" disabled={!!busy} onClick={() => void run('reverify', async () => {
                const res = await reverifySprint(sprint.id); await summary.refetch();
                return res.data;
              }, (r) => { const d = r as { checked: number; mode: string }; return `${d.checked} facts verified again (${d.mode} mode).`; })}>Verify again</button>}
              {staff && <button className="secondary-button" disabled={!!busy} onClick={() => void run('shadow', async () => { setShadow((await getShadowReport(sprint.id)).data); })}>Shadow report</button>}
            </div>
          )}>
            <KeyValues data={s.workload.outcomes} />
          </Panel>
          <Table columns={['Group', 'Facts', 'High risk']}>
            {s.groups.map((g) => <tr key={g.code}><td>{g.label}</td><td>{g.count}</td><td>{g.high_risk}</td></tr>)}
          </Table>
          {shadow && <Panel title="Shadow report" sub="What the policy would do compared with what reviewers did"><KeyValues data={shadow} /></Panel>}
        </>
      )}
    </>
  );
}

// --- proposed corrections: a different reviewer decides ----------------------------------------------------

function Corrections({ sprint }: { sprint: Sprint }) {
  const { can, user } = useAccess();
  const [status, setStatus] = useState('pending');
  const list = useResource<CorrectionProposal[]>(() => listSprintCorrections(sprint.id, status), `corr:${sprint.id}:${status}`);
  const [deciding, setDeciding] = useState<{ p: CorrectionProposal; decision: 'approve' | 'reject' | 'withdraw' } | null>(null);
  const [done, setDone] = useState('');
  return (
    <>
      {done && <Notice tone="success" onClose={() => setDone('')}>{done}</Notice>}
      <div className="filter-bar">
        <label className="field inline"><span>Status</span>
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            {['pending', 'approved', 'rejected', 'withdrawn', 'stale'].map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
          </select>
        </label>
      </div>
      {list.loading ? <Loading /> : list.error ? <ErrorState error={list.error} onRetry={() => void list.refetch()} /> :
        !list.data?.length ? <Empty title="No corrections here">Corrections are proposed from the full-fact view in Facts to check (Propose correction).</Empty> : (
          <Table columns={['Field', 'Before → proposed', 'Source', 'Proposed by', 'Status', '']}>
            {list.data.map((p) => {
              const mine = p.submitted_by_name === user?.name;
              return (
                <tr key={p.id}>
                  <td><strong>{p.field_name}</strong><small className="cell-sub clamp-2">{tidyText(p.reason)}</small></td>
                  <td>{valueText(p.value_before)} → <b>{valueText(p.proposed_value)}</b>{p.verification?.outcome && <small className="cell-sub">Check: {humanize(p.verification.outcome)}</small>}</td>
                  <td>{p.source_document_name || '—'}{p.source_page && `, p. ${p.source_page}`}</td>
                  <td>{p.submitted_by_name}<small className="cell-sub">{dateTime(p.created_at)}</small></td>
                  <td><Pill status={p.status} /></td>
                  <td>{p.status === 'pending' && (
                    <div className="row-actions nowrap">
                      {can('facts.review') && !mine && <>
                        <button className="primary-action small" onClick={() => setDeciding({ p, decision: 'approve' })}>Approve</button>
                        <button className="secondary-button" onClick={() => setDeciding({ p, decision: 'reject' })}>Reject</button>
                      </>}
                      {mine && <button className="secondary-button" onClick={() => setDeciding({ p, decision: 'withdraw' })}>Withdraw</button>}
                    </div>
                  )}</td>
                </tr>
              );
            })}
          </Table>
        )}
      {deciding && (
        <ActionDialog title={`${humanize(deciding.decision)} correction`} confirmLabel={humanize(deciding.decision)}
          description={<p>{deciding.p.field_name}: {valueText(deciding.p.value_before)} → <b>{valueText(deciding.p.proposed_value)}</b></p>}
          fields={[{ name: 'reason', label: 'Reason', type: 'textarea', required: deciding.decision !== 'approve' }]}
          onSubmit={async (v) => { await decideCorrection(deciding.p.id, deciding.decision, v.reason); setDone(`Correction ${deciding.decision === 'withdraw' ? 'withdrawn' : `${deciding.decision}d`}.`); void list.refetch(); }}
          onClose={() => setDeciding(null)} />
      )}
    </>
  );
}

// --- bulk confirm: facts the rules verified exactly ---------------------------------------------------------

const BULK_PAGE = 100;

function BulkConfirm({ sprint }: { sprint: Sprint }) {
  const { can } = useAccess();
  // Every page of the list, not only the first 100 rows (workflow audit, 17 Dec 2026, finding 9).
  const [page, setPage] = useState(1);
  const facts = useResource<Page<Fact>>(() => listSprintFactsPage(sprint.id, { status: 'extracted', verification_status: 'verified', page, page_size: BULK_PAGE }), `bulk:${sprint.id}:${page}`);
  // The selection is kept across pages; the names, for the skipped list after confirming.
  const [selected, setSelected] = useState<Map<string, string>>(new Map());
  const [confirming, setConfirming] = useState(false);
  const [msg, setMsg] = useState('');
  // What the last bulk confirmation skipped, with each fact's name and the server's reason.
  const [skipped, setSkipped] = useState<{ name: string; reason: string }[]>([]);
  const list = facts.data?.results || [];
  // Known ineligible rows (high risk, no source quote, low confidence) cannot be selected or counted.
  const eligible = list.filter((f) => !bulkBlock(f));
  const blocked = list.length - eligible.length;
  const allOnPage = eligible.length > 0 && eligible.every((f) => selected.has(f.id));
  const toggle = (f: Fact) => setSelected((s) => { const n = new Map(s); if (n.has(f.id)) n.delete(f.id); else n.set(f.id, f.field_name); return n; });
  const togglePage = () => setSelected((s) => {
    const n = new Map(s);
    for (const f of eligible) { if (allOnPage) n.delete(f.id); else n.set(f.id, f.field_name); }
    return n;
  });
  return (
    <>
      {msg && <Notice tone={skipped.length ? 'warn' : 'success'} onClose={() => { setMsg(''); setSkipped([]); }}>{msg}
        {skipped.length > 0 && <ul className="plain-list">{skipped.map((x, i) => <li key={i}><b>{x.name}</b>: {x.reason}</li>)}</ul>}
      </Notice>}
      <p className="muted">Facts still waiting for review whose value the rules found exactly in the source (Verified is the system check).
        Confirming them records your review decision on each, with its own history; scores are calculated when the assessment runs.
        High-risk facts, facts without a source quote and low-confidence facts cannot be selected here: open them in Facts to check and decide each one.
        The server checks every fact again and may still skip one (for example an open evidence request or a conflict); the reasons are listed after you confirm.</p>
      {facts.loading && !facts.data ? <Loading /> : facts.error ? <ErrorState error={facts.error} onRetry={() => void facts.refetch()} /> :
        !list.length ? <Empty title="Nothing to bulk confirm">No unreviewed facts are verified exactly.</Empty> : (
          <>
            {can('facts.review') && (eligible.length > 0 || selected.size > 0) && (
              <div className="button-row">
                <button className="secondary-button" disabled={!eligible.length} onClick={togglePage}>
                  {allOnPage ? 'Clear this page' : `Select the ${eligible.length} eligible on this page`}
                </button>
                {selected.size > 0 && <button className="text-btn" onClick={() => setSelected(new Map())}>Clear all</button>}
                <button className="primary-action" disabled={!selected.size} onClick={() => setConfirming(true)}>Confirm {selected.size} selected</button>
              </div>
            )}
            {blocked > 0 && (eligible.length
              ? <p className="muted">{blocked} fact{blocked === 1 ? '' : 's'} on this page need{blocked === 1 ? 's' : ''} an individual review and cannot be selected.</p>
              : <Notice tone="info">{blocked === 1 ? 'The fact' : `All ${blocked} facts`} on this page need{blocked === 1 ? 's' : ''} an individual review, so none can be confirmed in bulk. <Link to={pathOf('review')}>Open Facts to check</Link></Notice>)}
            <Table columns={['', 'Fact', 'Value', 'Source', 'System check']}>
              {list.map((f) => {
                const why = bulkBlock(f);
                return (
                  <tr key={f.id} className={why ? 'row-muted' : undefined}>
                    <td><input type="checkbox" aria-label={`Select ${f.field_name}`} checked={selected.has(f.id)} onChange={() => toggle(f)}
                      disabled={!can('facts.review') || !!why} title={why || undefined} /></td>
                    <td><strong>{f.field_name}</strong><small className="cell-sub">{f.pillar_label}</small></td>
                    <td>{valueText(f.value)}</td>
                    <td>{f.source_document_filename || '—'}{f.source_page && `, p. ${f.source_page}`}</td>
                    <td><div className="pill-stack"><Pill status="active" label={f.verification?.status_label || 'Verified'} />
                      {isHighRisk(f) && <Pill tone="bad" label="High risk" />}</div>
                      {why && <small className="cell-sub">{why}</small>}</td>
                  </tr>
                );
              })}
            </Table>
            <Pager page={page} count={facts.data?.count ?? list.length} pageSize={BULK_PAGE} onPage={setPage} />
          </>
        )}
      {confirming && (
        <ActionDialog title={`Confirm ${selected.size} facts?`} confirmLabel="Confirm facts"
          description="Each selected fact is marked Confirmed with this comment, unless the server skips it."
          fields={[{ name: 'comment', label: 'Comment (kept on every fact)', type: 'textarea', required: true, initial: 'Verified exactly against the source.' }]}
          onSubmit={async (v) => {
            const res = await bulkConfirmFacts(sprint.id, Array.from(selected.keys()), v.comment, true);
            setSkipped(res.data.skipped.map((x) => ({ name: selected.get(x.id) || 'A fact', reason: x.reason })));
            setMsg(`${res.data.confirmed_count} ${res.data.confirmed_count === 1 ? 'fact' : 'facts'} confirmed, ${res.data.skipped_count} skipped${res.data.skipped_count ? ':' : '.'}`);
            setSelected(new Map());
            void facts.refetch();
          }}
          onClose={() => setConfirming(false)} />
      )}
    </>
  );
}
