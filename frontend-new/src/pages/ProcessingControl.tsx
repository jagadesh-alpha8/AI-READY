import { RequireSprint } from '../components/RequireSprint';
import { Empty, ErrorState, KeyValues, Loading, Notice, PageHeading, Panel, Pill, Stat, Table } from '../components/ui';
import { useAccess } from '../hooks/useAccess';
import { usePolling, useResource } from '../hooks/useResource';
import { useRunner } from '../hooks/useRunner';
import { listExtractionJobs } from '../services/documents';
import { buildVectorIndex, getVectorIndexStatus } from '../services/evidenceSearch';
import { getProcessingSummary, getSprintAIUsage } from '../services/sprints';
import type { ExtractionJob, Page, ProcessingSummary, Sprint } from '../types/api';
import type { SprintAIUsage, VectorIndexRow } from '../types/workflow';
import { statusOf } from '../utils/errors';
import { dateTime, humanize, num, rows } from '../utils/format';


const ACTIVE_JOB = new Set(['pending', 'running', 'retrying']);

export function ProcessingControl() {
  return <RequireSprint>{(sprint) => <Body sprint={sprint} />}</RequireSprint>;
}

function Body({ sprint }: { sprint: Sprint }) {
  const { can } = useAccess();
  const summary = useResource<ProcessingSummary>(() => getProcessingSummary(sprint.id), `ps:${sprint.id}`);
  const jobs = useResource<ExtractionJob[]>(() => listExtractionJobs(sprint.id), `jobs:${sprint.id}`);
  const index = useResource<VectorIndexRow[] | Page<VectorIndexRow>>(() => getVectorIndexStatus(sprint.id), `vi:${sprint.id}`);
  const usage = useResource<SprintAIUsage>(() => getSprintAIUsage(sprint.id), `usage:${sprint.id}`, can('ai.usage'));
  const { busy, msg, setMsg, run } = useRunner();

  // Live while documents are processing: the summary and the jobs are re-read every few seconds in place (what is
  // on screen stays there, no page reload), and polling stops once no job is waiting or running.
  const processing = (jobs.data || []).some((j) => ACTIVE_JOB.has(j.status));
  usePolling(() => { void summary.refetch(); void jobs.refetch(); }, processing);

  const indexRows = rows(index.data);
  const indexOff = statusOf(index.error) === 503;

  return (
    <>
      {/* Import from Google Drive moved to Documents, beside the manual upload (17 Dec 2026). */}
      <PageHeading page="processing" />
      {msg && <Notice tone={msg.tone} onClose={() => setMsg(null)}>{msg.text}</Notice>}

      <Panel title="Processing summary" sub={summary.data?.description} actions={summary.data && <Pill status={summary.data.complete ? 'active' : 'pending'} label={summary.data.complete ? 'Complete' : 'In progress'} />}>
        {summary.loading && !summary.data ? <Loading /> : summary.error ? <ErrorState error={summary.error} onRetry={() => void summary.refetch()} /> : (
          <div className="stat-grid">
            {Object.entries(summary.data!.counts).map(([k, v]) => <Stat key={k} label={humanize(k)} value={v} />)}
          </div>
        )}
      </Panel>

      <Panel title="Extraction jobs" sub={processing ? 'One job per document · updates every few seconds while processing' : 'One job per document'}>
        {jobs.loading && !jobs.data ? <Loading /> : jobs.error ? <ErrorState error={jobs.error} /> :
          !jobs.data?.length ? <p className="muted">No extraction jobs yet. Start processing from Upload & processing.</p> : (
            <Table columns={['Document', 'Step', 'Progress', 'Status']}>
              {jobs.data.map((j) => (
                <tr key={j.id}>
                  <td>{j.document_filename}{j.error_message && <small className="cell-sub">{j.error_message}</small>}</td>
                  <td>{j.current_step_label || '—'}</td>
                  <td>{j.progress_percentage}%</td>
                  <td><Pill status={j.status} /></td>
                </tr>
              ))}
            </Table>
          )}
      </Panel>

      <Panel title="Evidence search index" sub="Which processed documents the AI advisor and evidence search can read"
        actions={can('sprint.manage') && !indexOff && (
          <div className="row-actions">
            <button className="secondary-button" disabled={!!busy} onClick={() => void run('index', async () => { await buildVectorIndex(sprint.id); await index.refetch(); }, 'Indexing queued for processed documents.')}>Index new documents</button>
            <button className="secondary-button" disabled={!!busy} onClick={() => void run('reindex', async () => { await buildVectorIndex(sprint.id, true); await index.refetch(); }, 'Re-indexing every processed document.')}>Re-index all</button>
          </div>
        )}>
        {index.loading && !index.data ? <Loading /> : indexOff ? <p className="muted">Evidence search is not configured on this deployment.</p> :
          index.error ? <ErrorState error={index.error} onRetry={() => void index.refetch()} /> :
            !indexRows.length ? <p className="muted">Nothing indexed yet.</p> : (
              <Table columns={['Document', 'Chunks', 'Vectors', 'Indexed', 'Status']}>
                {indexRows.map((r) => (
                  <tr key={r.document}>
                    <td>{r.document_name || r.document}{r.error_message && <small className="cell-sub">{r.error_message}</small>}</td>
                    <td>{r.chunk_count ?? '—'}</td>
                    <td>{r.vector_count ?? '—'}</td>
                    <td>{dateTime(r.indexed_at)}</td>
                    <td><Pill status={r.status} /></td>
                  </tr>
                ))}
              </Table>
            )}
      </Panel>

      {can('ai.usage') && (
        <Panel title="AI usage for this sprint" sub="Tokens and cost recorded for every model call">
          {usage.loading && !usage.data ? <Loading /> : usage.error ? <ErrorState error={usage.error} /> : !usage.data ? <Empty title="No usage" /> : (
            <>
              <div className="stat-grid">
                <Stat label="Model calls" value={num(usage.data.calls)} note={`${usage.data.unpriced_calls} unpriced`} />
                <Stat label="Tokens" value={num(usage.data.total_tokens)} note={`${num(usage.data.input_tokens)} in · ${num(usage.data.output_tokens)} out`} />
                <Stat label="Cost (USD)" value={usage.data.cost_usd} note={`${usage.data.documents} documents`} />
                <Stat label="Period" value={dateTime(usage.data.last_call)} note={`from ${dateTime(usage.data.first_call)}`} />
              </div>
              <Table columns={['Stage', 'Calls', 'Tokens', 'Cost (USD)']}>
                {usage.data.by_stage.map((s) => <tr key={s.stage}><td>{humanize(s.stage)}</td><td>{num(s.calls)}</td><td>{num(s.total_tokens)}</td><td>{s.cost_usd}</td></tr>)}
              </Table>
              <Table columns={['Model', 'Calls', 'Tokens', 'Cost (USD)']}>
                {usage.data.by_model.map((s) => <tr key={s.model}><td>{s.model}</td><td>{num(s.calls)}</td><td>{num(s.total_tokens)}</td><td>{s.cost_usd}</td></tr>)}
              </Table>
              {usage.data.notes.length > 0 && <ul className="plain-list muted">{usage.data.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
              <KeyValues data={{ top_documents: usage.data.top_documents.map((d) => `${d.filename} (${d.cost_usd})`) }} />
            </>
          )}
        </Panel>
      )}

    </>
  );
}
