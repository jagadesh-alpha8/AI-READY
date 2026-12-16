import { useCallback, useEffect, useRef, useState } from 'react';
import { Notice, PageHeading, Pill } from '../components/ui';
import { usePolling, useResource } from '../hooks/useResource';
import { downloadCapabilityReport, getReportReadiness, listRuns, openCapabilityReport } from '../services/capability';
import type { Sprint } from '../types/api';
import type { ReportReadiness } from '../types/capability';
import { CARD_STATUS, cardStatus, stageRuns, type CardStatus, type ReadinessLike } from '../utils/collegeReports';
import { date } from '../utils/format';
import { reportFileName } from '../utils/reportName';
import { Icon } from '../workspace/Icon';
import './CollegeReports.css';

/*
 * Results › Reports for a college login (16 Dec 2026): only the four assessment reports, the leadership and detailed
 * reports of the Stage 1 result and of the final result. The staff page (pages/Reports.tsx) is unchanged. This page
 * never starts a report or an assessment and asks nothing of the staff-only report APIs.
 */

type Audience = 'summary' | 'detailed';

const STAGES = [
  { key: 'stage1' as const, title: 'Stage 1 result · Document review', final: false, cards: [
    { audience: 'summary' as Audience, icon: 'file', title: 'Leadership report',
      text: "A concise overview of the institution's initial assessment, rating, strengths, gaps and recommended priorities based on submitted documents." },
    { audience: 'detailed' as Audience, icon: 'assessment', title: 'Detailed report',
      text: 'A detailed requirement-wise assessment covering all nine areas, supporting evidence, document references, identified gaps and recommended improvements.' },
  ] },
  { key: 'final' as const, title: 'Final result', final: true, cards: [
    { audience: 'summary' as Audience, icon: 'file', title: 'Leadership report',
      text: 'A concise overview of the final assessment, including updated ratings, strengths, improvement priorities and recommendations following reassessment.' },
    { audience: 'detailed' as Audience, icon: 'assessment', title: 'Detailed report',
      text: 'A comprehensive final assessment covering requirements, document evidence, follow-up responses, reassessment findings and recommended improvements.' },
  ] },
];

const NOTE: Partial<Record<CardStatus, string>> = {
  waiting: 'This report can be opened once InGage publishes this result to you.',
  preparing: 'This report is being written. It opens here as soon as it is ready.',
  unavailable: 'This report cannot be opened at the moment. Please check again later; if it stays unavailable, tell InGage.',
  not_ready: 'This report is not ready yet. Please check again later.',
  error: 'The status of this report could not be loaded.',
};

export function CollegeReports({ sprint }: { sprint: Sprint }) {
  // Remounted per assessment (key), so nothing of one assessment is shown under another.
  return <CollegeReportsBody key={sprint.id} sprint={sprint} />;
}

function CollegeReportsBody({ sprint }: { sprint: Sprint }) {
  const runs = useResource(() => listRuns(sprint.id), `college-reports-runs:${sprint.id}`);
  const { stage1, final } = stageRuns(runs.data?.published);
  const s1 = useResource<ReportReadiness & ReadinessLike>(() => getReportReadiness(sprint.id, stage1.runId), `college-ready:${stage1.runId}`, !!stage1.runId);
  const fin = useResource<ReportReadiness & ReadinessLike>(() => getReportReadiness(sprint.id, final.runId), `college-ready:${final.runId}`, !!final.runId);
  const listFailed = !!runs.error && !runs.data;
  const listLoading = runs.loading && !runs.data;
  const status = { stage1: cardStatus(listFailed, listLoading, stage1.runId, s1), final: cardStatus(listFailed, listLoading, final.runId, fin) };

  // Refresh: every 20 s only while a report is being written (stops when it is ready or fails); otherwise when the
  // window comes back into focus, which also picks up a publication or a withdrawal.
  const preparing = status.stage1 === 'preparing' || status.final === 'preparing';
  usePolling(() => { if (status.stage1 === 'preparing') void s1.refetch(); if (status.final === 'preparing') void fin.refetch(); }, preparing, 20000);
  const refreshAll = useCallback(() => {
    void runs.refetch();
    if (stage1.runId) void s1.refetch();
    if (final.runId) void fin.refetch();
  }, [runs, s1, fin, stage1.runId, final.runId]);
  useEffect(() => {
    window.addEventListener('focus', refreshAll);
    return () => window.removeEventListener('focus', refreshAll);
  }, [refreshAll]);

  // One open or download at a time, on the whole page (a double click sends one request).
  const [busy, setBusy] = useState('');
  const [failed, setFailed] = useState('');
  const sending = useRef(false);
  const act = async (key: string, fn: () => Promise<void>) => {
    if (sending.current) return;
    sending.current = true;
    setBusy(key); setFailed('');
    try { await fn(); } catch { setFailed(key); } finally { sending.current = false; setBusy(''); }
  };
  const createdAt = (runId: string) => runs.data?.results.find((r) => r.id === runId)?.created_at || null;
  const retry = () => {
    if (listFailed) void runs.refetch();
    if (s1.error) void s1.refetch();
    if (fin.error) void fin.refetch();
  };

  return (
    <>
      <PageHeading page="reports" />
      {(status.stage1 === 'error' || status.final === 'error') && (
        <Notice tone="error">The report status could not be loaded. <button type="button" className="link-button" onClick={retry}>Try again</button></Notice>
      )}
      {STAGES.map((stage) => {
        const run = stage.key === 'stage1' ? stage1 : final;
        const st = status[stage.key];
        const badge = CARD_STATUS[st];
        const open = st === 'available';
        return (
          <section key={stage.key} className="ws-report-group college-reports" aria-label={stage.title}>
            <h2 className="ws-report-group-title">{stage.title}
              {run.publishedAt && st !== 'waiting' && <small>Published {date(run.publishedAt)}</small>}</h2>
            <div className="ws-cards ws-cards-2">
              {stage.cards.map((card) => {
                const key = `${stage.key}:${card.audience}`;
                const name = reportFileName(sprint.institution_name || '', card.audience, stage.final, createdAt(run.runId));
                return (
                  <article className="ws-card ws-report-card college-report-card" key={key}>
                    <div className="ws-report-icon"><Icon name={card.icon} /></div>
                    <h3>{card.title}</h3>
                    <p>{card.text}</p>
                    <div className="college-report-status">
                      <Pill tone={badge.tone} label={badge.label} />
                      {NOTE[st] && <small className="muted">{NOTE[st]}</small>}
                    </div>
                    <div className="ws-row college-report-actions">
                      <button className="primary-action" disabled={!open || !!busy} aria-disabled={!open || !!busy}
                        title={open ? undefined : badge.label}
                        onClick={() => void act(`open:${key}`, () => openCapabilityReport(sprint.id, run.runId, card.audience))}>
                        {busy === `open:${key}` ? 'Opening…' : 'Open'}</button>
                      <button className="secondary-button" disabled={!open || !!busy} aria-disabled={!open || !!busy}
                        title={open ? undefined : badge.label}
                        onClick={() => void act(`pdf:${key}`, () => downloadCapabilityReport(sprint.id, run.runId, 'pdf', card.audience, undefined, name))}>
                        {busy === `pdf:${key}` ? 'Downloading…' : 'Download'}</button>
                    </div>
                    {busy.endsWith(key) && <p className="muted" role="status">The first time a report is opened it can take up to a minute to prepare.</p>}
                    {failed.endsWith(key) && <p role="alert" className="college-report-error">The report could not be {failed.startsWith('open') ? 'opened' : 'downloaded'}. Please try again; if it fails again, tell InGage.</p>}
                  </article>
                );
              })}
            </div>
          </section>
        );
      })}
    </>
  );
}
