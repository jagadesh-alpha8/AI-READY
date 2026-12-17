import { useState } from 'react';
import { RequireSprint } from '../components/RequireSprint';
import { Empty, Loading, Notice, PageHeading } from '../components/ui';
import { useAccess } from '../hooks/useAccess';
import { useCapability } from '../hooks/useCapability';
import { useResource } from '../hooks/useResource';
import { downloadCapabilityReport, getReportReadiness, openCapabilityReport } from '../services/capability';
import { Icon } from '../workspace/Icon';
import { saveBlob } from '../services/http';
import { listSprintFactsPage } from '../services/facts';
import { listSprintGapsPage } from '../services/gaps';
import type { Fact, Gap, Sprint } from '../types/api';
import type { ReportReadiness } from '../types/capability';
import { STAGE_ONE } from '../utils/capability';
import { toCsv } from '../utils/csv';
import { errorMessage } from '../utils/errors';
import { date, pct, tidyText, valueText } from '../utils/format';
import { factDecidedBy } from '../utils/review';
import { reportFileName } from '../utils/reportName';
import { ReportStates } from '../components/ReportStates';
import { reportStatesNote } from '../utils/reportStates';
import { CollegeReports } from './CollegeReports';

/** The two reports for the institution (23 Nov): a short leadership report and the full detail. */
const REPORTS = [
  { audience: 'summary' as const, icon: 'file', title: 'Leadership report',
    text: 'The rating and the score, the nine areas at a glance, the three priorities with a first step on each, then each area with its strengths, gaps and next step.', meta: 'For the governing body' },
  { audience: 'detailed' as const, icon: 'assessment', title: 'Detailed report',
    text: 'Every requirement in all nine areas: what the documents show, the document and page it was found on, and what to do next.', meta: 'For the teams doing the work' },
];


export function Reports() {
  // A college login sees only its four assessment reports (pages/CollegeReports.tsx, 16 Dec 2026); InGage staff keep
  // this page as it was.
  const { staff } = useAccess();
  return <RequireSprint>{(sprint) => (staff ? <ReportsBody sprint={sprint} /> : <CollegeReports sprint={sprint} />)}</RequireSprint>;
}

function ReportsBody({ sprint }: { sprint: Sprint }) {
  const { staff } = useAccess();
  const cap = useCapability(sprint.id);
  const capRunId = cap.run.data?.assessment ? cap.run.data.id : '';
  // The stage comes from the run list (a final run names its Stage 1 run), not from the JSON report, which carries
  // every model packet (73 MB for test 13) and was downloaded just to read two fields.
  const final = cap.stage === 'final';
  const [exporting, setExporting] = useState(false);
  const [msg, setMsg] = useState<{ tone: 'success' | 'error' | 'info'; text: string } | null>(null);

  const download = async (fn: () => Promise<void>) => {
    try { await fn(); } catch (e) { setMsg({ tone: 'error', text: errorMessage(e) }); }
  };

  /**
   * Evidence register: every extracted, verified and requested fact of the sprint (GET /sprints/{id}/facts, all
   * pages) plus each missing document (GET /sprints/{id}/gaps?gap_type=missing_document), as one CSV.
   */
  const exportRegister = () => download(async () => {
    setExporting(true);
    try {
      const facts: Fact[] = [];
      for (let page = 1; ; page += 1) {
        const res = await listSprintFactsPage(sprint.id, { page, page_size: 100, ordering: 'field_key' });
        facts.push(...res.data.results);
        if (!res.data.next || res.data.results.length === 0) break;
      }
      const missing: Gap[] = [];
      for (let page = 1; ; page += 1) {
        const res = await listSprintGapsPage(sprint.id, { page, page_size: 100, gap_type: 'missing_document' });
        missing.push(...res.data.results);
        if (!res.data.next || res.data.results.length === 0) break;
      }
      const csv = toCsv(
        ['Evidence item', 'Value', 'Status', 'Verification', 'Area', 'AI-QIF indicators', 'Source document', 'Page', 'Source quote', 'Confidence', 'Decided by', 'Reviewed at'],
        [
          ...facts.map((f) => [f.field_name, valueText(f.value), f.status, f.verification?.status_label || '', f.pillar_label,
            f.aiqif_mappings.map((m) => m.indicator_code).join(' '), f.source_document_filename || '', f.source_page, tidyText(f.source_snippet),
            pct(f.confidence_score), factDecidedBy(f), f.reviewed_at || '']),
          ...missing.map((g) => [g.title, '', g.status === 'open' ? 'missing' : `missing (${g.status})`, '', g.pillar_label, '', '', '', tidyText(g.description), '', '', '']),
        ],
      );
      saveBlob(new Blob([csv], { type: 'text/csv;charset=utf-8' }), `${sprint.sprint_code}-evidence-register.csv`);
      setMsg({ tone: 'success', text: `Evidence register downloaded: ${facts.length} evidence items and ${missing.length} missing documents.` });
    } finally {
      setExporting(false);
    }
  });

  return (
    <>
      <PageHeading page="reports" />
      {msg && <Notice tone={msg.tone} onClose={() => setMsg(null)}>{msg.text}</Notice>}
      {capRunId && !final && (
        <Notice tone="info">These reports show your Stage 1 result, from your documents alone. Once the follow-up questions are answered and the result is published, the final reports appear here.</Notice>
      )}
      {!cap.run.data?.assessment ? (cap.run.loading ? <Loading /> : <Empty title="No reports yet">The reports are ready once the assessment of your documents completes.</Empty>) : (() => {
        // The result's own date, with the day, as the reports print it (Results-15).
        const rows = [{ runId: cap.run.data!.id, final, when: date(cap.run.data!.created_at), at: cap.run.data!.created_at, advice: cap.advice?.id },
          ...(final && cap.provisionalId
            ? [{ runId: cap.provisionalId, final: false, when: '', at: '', advice: undefined }] : [])];
        return (
          <>
            {rows.map((row) => (
              <section key={row.runId} className="ws-report-group">
                <h2 className="ws-report-group-title">{row.final ? 'Final result' : STAGE_ONE}{row.when && <small>{row.when}</small>}</h2>
                <ReportCards sprintId={sprint.id} runId={row.runId} staff={staff} published={cap.published?.run_id === row.runId}
                  name={(audience) => reportFileName(sprint.institution_name || '', audience, row.final, row.at)} />
                {staff && <details className="ws-technical">
                  <summary>Technical appendix (for InGage)</summary>
                  <p className="muted">Every requirement, model decision and source page, for review and audit.</p>
                  <div className="ws-row">
                    {(['leadership', 'evidence'] as const).flatMap((audience) => (['pdf', 'html', 'json'] as const).map((format) => (
                      <button key={`${audience}-${format}`} className="secondary-button" onClick={() => void download(() => downloadCapabilityReport(sprint.id, row.runId, format, audience, row.advice))}>
                        {audience === 'leadership' ? 'Basic' : 'Evidence'} · {format.toUpperCase()}
                      </button>
                    )))}
                  </div>
                </details>}
              </section>
            ))}
          </>
        );
      })()}
      {/* The register reads the sprint's facts and gaps, which the server keeps to InGage staff (Q6). */}
      {staff && <div className="button-row spaced">
        <button className="secondary-button" disabled={exporting} onClick={() => void exportRegister()}>
          {exporting ? 'Preparing evidence register…' : 'Evidence register · CSV'}
        </button>
      </div>}
    </>
  );
}

/**
 * The leadership and detailed reports of one result. Their text must be written and checked before a college can
 * download them (the draft gate, capability/publication.py): until then the college is told they are being written,
 * and InGage staff can open them marked Draft, with the reasons.
 */
function ReportCards({ sprintId, runId, staff, published, name }: {
  sprintId: string; runId: string; staff: boolean; published: boolean; name: (audience: 'summary' | 'detailed') => string;
}) {
  const readiness = useResource<ReportReadiness>(() => getReportReadiness(sprintId, runId), `ws-ready:${runId}`);
  const ready = !!readiness.data?.ready;
  const draft = !!readiness.data && !ready;
  const open = staff || ready;
  // Which button is waiting, and a failure to show (3 Dec 2026, Harsha: "clicking open or download does nothing").
  const [busy, setBusy] = useState('');
  const [failed, setFailed] = useState('');
  const run = async (key: string, fn: () => Promise<void>) => {
    setBusy(key); setFailed('');
    try { await fn(); } catch { setFailed(key); } finally { setBusy(''); }
  };
  // Staff: readiness and publication as two separate states (a ready report of an internal result, or a published
  // result whose reports are still being prepared). A college only ever sees a result that is visible to it.
  const readyState = readiness.data ? ready : null;
  return (
    <>
      {staff && (
        <div className="report-states-row">
          <ReportStates ready={readyState} published={published} checking={readiness.loading && !readiness.data} writing={!!readiness.data?.preparation?.running} />
          {readyState !== null && <p className="muted">{reportStatesNote(readyState, published)}</p>}
        </div>
      )}
      {draft && (staff
        ? <Notice tone="warn"><strong>Draft.</strong> {readiness.data!.reasons.join(' ')} The college can't download these reports yet; yours are marked Draft.</Notice>
        : <Notice tone="info">These reports are not ready yet. They can be downloaded here as soon as they are.</Notice>)}
      <div className="ws-cards ws-cards-2">
        {REPORTS.map((r) => (
          <article className="ws-card ws-report-card" key={r.audience}>
            <div className="ws-report-icon"><Icon name={r.icon} /></div>
            <h3>{r.title}{draft && staff && <span className="tag amber" style={{ marginLeft: 8 }}>Draft</span>}</h3>
            <p>{r.text}</p>
            <small className="ws-source">{r.meta}</small>
            <div className="ws-row">
              <button className="primary-action" disabled={!open || !!busy || (readiness.loading && !readiness.data)}
                onClick={() => void run(`open:${r.audience}`, () => openCapabilityReport(sprintId, runId, r.audience))}>
                {busy === `open:${r.audience}` ? 'Preparing the report…' : 'Open'}</button>
              <button className="secondary-button" disabled={!open || !!busy || (readiness.loading && !readiness.data)}
                onClick={() => void run(`pdf:${r.audience}`, () => downloadCapabilityReport(sprintId, runId, 'pdf', r.audience, undefined, name(r.audience)))}>
                {busy === `pdf:${r.audience}` ? 'Preparing the PDF…' : 'Download'}</button>
            </div>
            {busy.endsWith(`:${r.audience}`) && <p className="muted" role="status" style={{ fontSize: 13 }}>The first time a report is opened it can take up to a minute to prepare.</p>}
            {failed.endsWith(`:${r.audience}`) && <p role="alert" style={{ fontSize: 13 }}>The report could not be prepared. Please try again; if it fails again, tell InGage.</p>}
            {/* Nothing confirmed a download (Results-18). */}
          </article>
        ))}
      </div>
    </>
  );
}
