import { Link } from 'react-router-dom';
import { RequireSprint } from '../components/RequireSprint';
import { ErrorState, Loading } from '../components/ui';
import { useResource } from '../hooks/useResource';
import { pathOf } from '../navigation';
import { getQuestions } from '../services/capability';
import type { Sprint } from '../types/api';
import { whole } from '../utils/levels';
import { Icon, Stars } from './Icon';
import { ActionCard, AreaBars, FocusCards, LevelLadder, LevelRing, NextLevel, StrengthCards } from './ResultParts';
import { NoResult } from './NoResult';
import { useResultView } from './useResult';
import { ChartV5, HowToRead, NextLevelV5, ResultV5, WhereToStartV5 } from './V5';
import { FindingsV6, PathV6, PillarChartV6, ScaleV6, TitleV6 } from './V6';
import { useAccess } from '../hooks/useAccess';
import { downloadCapabilityReport, getReportReadiness } from '../services/capability';
import type { ReportReadiness, ScreenView } from '../types/capability';
import { useState } from 'react';
import './v5.css';
import { JOURNEY, useJourney } from './journey';
import { label } from '../utils/glossary';
import { reportFileName } from '../utils/reportName';
import { ReportStates } from '../components/ReportStates';

/** The college's dashboard (Vijay, 23 Nov): the level, what you do well, where to focus, and the next step. */
export function OverviewPage() {
  return <RequireSprint>{(sprint) => <OverviewBody sprint={sprint} />}</RequireSprint>;
}

function OverviewBody({ sprint }: { sprint: Sprint }) {
  const { cap, view } = useResultView(sprint.id);
  const provisionalId = cap.provisionalId;
  const questions = useResource(() => getQuestions(sprint.id, provisionalId), `ws-q:${provisionalId}`, !!provisionalId);

  if (cap.loading) return <Loading label="Loading your result…" />;
  if (cap.error) return <ErrorState error={cap.error} onRetry={() => void cap.runs.refetch()} />;
  if (!view) {
    return (
      <NoResult cap={cap} action={<Link className="btn primary" to={pathOf('uploads')}>Send your documents</Link>}>
        Send your institution's documents, then run the assessment. Your readiness level and the areas to focus on appear here.
      </NoResult>
    );
  }
  // "Where to start": the steps of the three weakest areas (all nine are on the actions page).
  const startHere = view.actions.filter((a) => a.start_here).length ? view.actions.filter((a) => a.start_here) : view.actions.slice(0, 3);
  const progress = questions.data?.progress;
  const left = progress?.open ?? 0;
  const closed = !!progress?.final_run_id || view.final;
  const v5 = view.run.next_steps?.presentation;
  // Questions not planned yet (none on the result): the next-step box says so instead of sending the college to an
  // empty page (Overview-1, 4 Dec 2026).
  const waiting = !!questions.data && !progress?.questions && !closed;
  if (v5) return <OverviewV5 v={v5} sprint={sprint} runId={view.run.id} final={view.final} closed={closed} left={progress ? left : null} waiting={waiting} />;

  return (
    <>
      <div className="overview-grid">
        <section className="standing" aria-label="Your readiness">
          <div className="standing-top">
            <h2>Your AI readiness</h2>
            <span className="tag">{view.final ? 'Final result' : 'Stage 1 · from your documents'}</span>
          </div>
          <div className="standing-body">
            <LevelRing view={view} />
            <div className="standing-copy">
              <div className="ws-row"><Stars stars={view.level.stars} size={22} /><h3 style={{ margin: 0 }}>{view.level.name}</h3></div>
              <p style={{ marginTop: 10 }}>{view.level.meaning}</p>
              <p className="muted" style={{ marginTop: 10 }}>{view.summary}</p>
              <Link className="text-btn" style={{ marginTop: 14 }} to={pathOf('areas')}>See your full result <Icon name="chevron" size={14} /></Link>
            </div>
          </div>
          <div className="standing-meta">
            <div><small>Readiness areas</small><strong>{view.areas.length} assessed</strong></div>
            <div><small>Strongest area</small><strong>{view.strengths[0]?.name || '—'}</strong></div>
            <div><small>Next level</small><strong>{view.level.next ? `${view.level.next.name} · ${view.level.pointsToNext} points` : 'Top level'}</strong></div>
          </div>
        </section>

        <section className="next-action">
          <div className="eyebrow">Your next best step</div>
          {closed && !view.final ? (
            <>
              <h2>Your final result is being prepared.</h2>
              <p>The follow-up questions are closed. Your final result appears here as soon as its reports are written; until then this is your Stage 1 result.</p>
            </>
          ) : closed ? (
            <>
              <h2>Plan the road to {view.level.next?.name || 'staying at the top'}.</h2>
              <p>Your final result is ready. Your pathway shows which steps move you up fastest.</p>
              <Link className="btn olive" to={pathOf('pathway')}><Icon name="route" />See your pathway</Link>
              <div className="mini-stat">
                <div><b>{view.level.stars} ★</b><small>{view.level.name}</small></div>
                {view.level.next && <div><b>{view.level.pointsToNext}</b><small>Points to {view.level.next.name}</small></div>}
              </div>
            </>
          ) : (
            <>
              <h2>Complete your assessment picture.</h2>
              <p>Answer the follow-up questions with a document wherever you can. Your final result comes when you finish.</p>
              <Link className="btn olive" to={pathOf('questionnaire')}><Icon name="assessment" />Continue the questions</Link>
              <div className="mini-stat">
                <div><b>{progress ? left : '—'}</b><small>Questions left</small></div>
                {view.heldPoints > 0 && <div><b>about {whole(view.heldPoints)}</b><small>Points held for your answers</small></div>}
              </div>
            </>
          )}
        </section>
      </div>

      <div className="spacer" />
      <section className="surface surface-pad">
        <div className="section-head">
          <div><h2>Your nine readiness areas</h2><p>Out of 100 in each area, with its stars</p></div>
          <Link className="text-btn" to={pathOf('areas')}>Open the areas <Icon name="chevron" size={14} /></Link>
        </div>
        <AreaBars view={view} />
      </section>

      <div className="spacer" />
      <div className="section-head"><div><h2>Where you're strong</h2><p>What your own documents show best</p></div></div>
      <StrengthCards view={view} />

      <div className="spacer" />
      <div className="section-head"><div><h2>Where to focus next</h2><p>The areas with the most room to grow, and where to start</p></div>
        <Link className="text-btn" to={pathOf('plan')}>Your plan <Icon name="chevron" size={14} /></Link></div>
      <FocusCards view={view} />

      {startHere.length > 0 && (
        <>
          <div className="spacer" />
          <div className="section-head"><div><h2>{label('where_to_start')}</h2><p>{label('where_to_start_note')}</p></div>
            <Link className="text-btn" to={pathOf('plan')}>Your plan <Icon name="chevron" size={14} /></Link></div>
          <div className="ws-action-list">{startHere.map((a, i) => <ActionCard key={a.key} a={a} n={i + 1} compact />)}</div>
        </>
      )}

      <div className="spacer" />
      <div className="two-col">
        <section className="surface surface-pad">
          <div className="section-head"><h2>Reaching the next level</h2></div>
          <NextLevel view={view} />
        </section>
        <section className="surface surface-pad">
          <div className="section-head"><h2>Your reports</h2></div>
          <p className="muted" style={{ fontSize: 14 }}>A short report for leadership, and a detailed report with every finding and the documents behind it.</p>
          <Link className="btn" style={{ marginTop: 16 }} to={pathOf('reports')}><Icon name="download" />Open reports</Link>
        </section>
      </div>

      <div className="spacer" />
      <section className="surface surface-pad">
        <div className="section-head"><div><h2>Readiness levels</h2><p>One star for every 20 points. The levels are provisional until calibrated across colleges.</p></div></div>
        <LevelLadder score={view.score} />
      </section>
    </>
  );
}

/** The v5 Overview (approved 26 Nov 2026): how to read the page, the result, one next step chosen by the state,
 * one chart of the overall score and the nine areas, the next level, and where to start. */
function OverviewV5({ v, sprint, runId, final, closed, left, waiting }: {
  v: ScreenView; sprint: Sprint; runId: string; final: boolean; closed: boolean; left: number | null; waiting: boolean;
}) {
  // "Step 4 of 5" in the next-step box says the same as the progress bar above (merged design, 27 Nov).
  const journey = useJourney(sprint);
  const fileName = (audience: 'summary' | 'detailed') => reportFileName(sprint.institution_name || '', audience, final, journey.shownDate);
  // The v6 layout (approved 1 Dec 2026), when the result carries it: the reports' first page, on the screen.
  if (v.cards.some((c) => c.number)) {
    return (
      <div className="v5">
        {/* The one next step leads, full width, so the rating's scale has the page's width (v6, 1 Dec 2026). */}
        <NextStepBox v={v} sprintId={sprint.id} runId={runId} final={final} closed={closed} left={left} waiting={waiting} step={journey.stepNumber} fileName={fileName}
          published={journey.shown.published && journey.shown.id === runId} />
        <div className="v6-page">
          <TitleV6 v={v} kicker={final ? 'Final result' : 'Stage 1 result · from the documents'} />
          <ScaleV6 v={v} />
          <FindingsV6 v={v} />
          <p className="muted v6-docs"><strong>How this was reached.</strong> InGage read the {v.documents.toLocaleString('en-IN')} document{v.documents === 1 ? '' : 's'}{v.pages ? ` (${v.pages.toLocaleString('en-IN')} pages)` : ''} the {v.word_title || v.institution_word} sent, and looked for {v.requirements} requirements of an AI-ready institution, grouped into nine areas. A requirement counts only where a document shows it.</p>
        </div>
        <div className="v6-page"><PillarChartV6 v={v} /></div>
        {v.level.next && v.executive?.priorities.length ? <div className="v6-page"><PathV6 v={v} /></div> : <NextLevelV5 v={v} />}
        {/* At final the next-step box above has both downloads; the strip would repeat them (16 Dec 2026). */}
        {!final && <ReportsStrip sprintId={sprint.id} runId={runId} final={final} fileName={fileName} published={journey.shown.published && journey.shown.id === runId} />}
      </div>
    );
  }
  return (
    <div className="v5">
      <HowToRead v={v} />
      <div className="v5-hero">
        <div>
          <ResultV5 v={v} tag={final ? 'Final result' : 'Stage 1 · from your documents'} />
          <p className="muted v6-docs">Read from the {v.documents.toLocaleString('en-IN')} documents{v.pages ? ` (${v.pages.toLocaleString('en-IN')} pages)` : ''} you sent.</p>
        </div>
        <NextStepBox v={v} sprintId={sprint.id} runId={runId} final={final} closed={closed} left={left} waiting={waiting} step={journey.stepNumber} fileName={fileName}
          published={journey.shown.published && journey.shown.id === runId} />
      </div>
      <ChartV5 v={v} />
      <NextLevelV5 v={v} />
      <WhereToStartV5 v={v} />
      {!final && <ReportsStrip sprintId={sprint.id} runId={runId} final={final} fileName={fileName} published={journey.shown.published && journey.shown.id === runId} />}
    </div>
  );
}

/** The reports, on the Overview at both stages (merged design, 27 Nov): Harsha's placement, our PDFs. */
function ReportsStrip({ sprintId, runId, final, fileName, published }: {
  sprintId: string; runId: string; final: boolean; fileName: (a: 'summary' | 'detailed') => string; published: boolean;
}) {
  const { staff } = useAccess();
  const readiness = useResource<ReportReadiness>(() => getReportReadiness(sprintId, runId), `ws-ready:${runId}`);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const open = staff || !!readiness.data?.ready;
  const get = async (audience: 'summary' | 'detailed') => {
    setBusy(true);
    setFailed(false);
    try { await downloadCapabilityReport(sprintId, runId, 'pdf', audience, undefined, fileName(audience)); } catch { setFailed(true); } finally { setBusy(false); }
  };
  return (
    <section className="surface surface-pad v6-reports" aria-label="Your reports">
      <div>
        <h2>Your {final ? 'final' : 'Stage 1'} reports</h2>
        {/* Staff: the two states apart, so a draft they can open is never read as ready for the college. */}
        {staff && <ReportStates ready={readiness.data ? readiness.data.ready : null} published={published} checking={readiness.loading && !readiness.data} writing={!!readiness.data?.preparation?.running} />}
        <p className="muted">{open ? 'The leadership report is the short version for the board. The detailed report lists every requirement, with the page it was found on.'
          : 'Your reports are being written. They can be downloaded here as soon as they are ready.'}</p>
        {busy && <p role="status">Preparing the report…</p>}
        {failed && <p role="alert">The report could not be downloaded. Try again, or open it from the Reports page.</p>}
      </div>
      {open && (
        <div className="row">
          <button className="btn" disabled={busy} onClick={() => void get('summary')}>Download the leadership report</button>
          <button className="btn" disabled={busy} onClick={() => void get('detailed')}>Download the detailed report</button>
        </div>
      )}
    </section>
  );
}

/** One main button, by the state (audit finding 11): the final result goes to the board; at Stage 1 the questions
 * are the next step; with the questions closed, the final result is being prepared. */
function NextStepBox({ v, sprintId, runId, final, closed, left, waiting, step, fileName, published }: {
  v: ScreenView; sprintId: string; runId: string; final: boolean; closed: boolean; left: number | null; waiting: boolean; step: number;
  fileName: (a: 'summary' | 'detailed') => string; published: boolean;
}) {
  const eb = `Step ${step} of ${JOURNEY.length}: your next step`;
  const { staff } = useAccess();
  const readiness = useResource<ReportReadiness>(() => getReportReadiness(sprintId, runId), `ws-ready:${runId}`, final);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const open = staff || !!readiness.data?.ready;
  const get = async (audience: 'summary' | 'detailed') => {
    setBusy(true);
    setFailed(false);
    try { await downloadCapabilityReport(sprintId, runId, 'pdf', audience, undefined, fileName(audience)); } catch { setFailed(true); } finally { setBusy(false); }
  };
  if (final) {
    return (
      <section className="v5-next" aria-label="Your next step">
        <div className="eb">{eb}</div>
        <h2>Take the result to your board.</h2>
        {/* Staff: readiness and publication apart (the reports strip, which showed them, is hidden at final). */}
        {staff && <ReportStates ready={readiness.data ? readiness.data.ready : null} published={published} checking={readiness.loading && !readiness.data} writing={!!readiness.data?.preparation?.running} />}
        {open ? (
          <>
            <p>The leadership report is the short version for the board. The detailed report lists every requirement, with the page it was found on.</p>
            <div className="row">
              <button className="btn-ol" disabled={busy} onClick={() => void get('summary')}>Download the leadership report</button>
              <button className="btn-ol2" disabled={busy} onClick={() => void get('detailed')}>Download the detailed report</button>
            </div>
            {busy && <p role="status">Preparing the report…</p>}
            {failed && <p role="alert">The report could not be downloaded. Try again, or open it from the Reports page.</p>}
          </>
        ) : <p>Your reports are being written. They can be downloaded here, and on the Reports page, as soon as they are ready.</p>}
      </section>
    );
  }
  if (closed) {
    return (
      <section className="v5-next" aria-label="Your next step">
        <div className="eb">{eb}</div>
        <h2>Your final result is being prepared.</h2>
        <p>The follow-up questions are closed. Your final result appears here as soon as its reports are written; until then this is your Stage 1 result.</p>
      </section>
    );
  }
  if (waiting) {
    return (
      <section className="v5-next" aria-label="Your next step">
        <div className="eb">{eb}</div>
        <h2>Your follow-up questions are being prepared.</h2>
        <p>They will appear under Assessment once they are ready. Meanwhile, read your result area by area and look at your plan.</p>
        <div className="row">
          <Link className="btn-ol" to={pathOf('areas')}>Read your result</Link>
          <Link className="btn-ol2" to={pathOf('plan')}>See your plan</Link>
        </div>
      </section>
    );
  }
  return (
    <section className="v5-next" aria-label="Your next step">
      <div className="eb">{eb}</div>
      <h2>Answer the follow-up questions, and attach a document to each answer.</h2>
      <p>{v.follow_up_effect ? `${v.follow_up_effect} ` : ''}An answer counts only when a document supports it. When you have answered what you can, press “Finish and get the final result” under Assessment; the final result is then prepared.{left !== null && left > 0 ? ` ${left} question${left === 1 ? '' : 's'} left.` : ''}</p>
      <div className="row"><Link className="btn-ol" to={pathOf('questionnaire')}>Answer the questions</Link></div>
    </section>
  );
}
