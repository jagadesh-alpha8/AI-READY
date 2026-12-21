import { useEffect, useState } from 'react';
import { isAxiosError } from 'axios';
import { Link, useSearchParams } from 'react-router-dom';
import { RequireSprint } from '../components/RequireSprint';
import { ErrorState, Loading, Notice } from '../components/ui';
import { StatusKey } from './StatusKey';
import { usePolling, useResource } from '../hooks/useResource';
import { pathOf } from '../navigation';
import { getReadinessPlan, resetReadinessPace, setReadinessPace } from '../services/assessments';
import { downloadTransformationPlan, getTransformationPlan, writeTransformationPlan } from '../services/capability';
import type { DurationOption, PaceName, PlanPillarView, PlanStage, PlanTaskView, ReadinessPlan, Sprint, TransformationPlanResponse } from '../types/api';
import type { ScreenView } from '../types/capability';
import { errorMessage } from '../utils/errors';
import { date } from '../utils/format';
import { phaseWords } from '../utils/readinessPlan';
import { asName } from './FactRows';
import { levelOf } from '../utils/practices';
import { NoResult } from './NoResult';
import { useResultView } from './useResult';
import { AfterLinks, DimensionStandings, monthsWords, ScaleBar, scaleOf, TaskCard, type TaskCardData } from './PlanParts';
import { inOrder } from './V6';

export { DimensionStandings, SuggestedSteps } from './PlanParts';

/**
 * Plan › Your plan (merged 4 Dec 2026, design claude/ai-ready-plan-tab-design-spec-4-dec.md): the records rule, the nine
 * first steps (the old Steps tab, as an index into the plan), the time scale in one of three states, then the full plan
 * with its pillars closed. The plan is written once for the result (backend capability/transformation_plan.py); the
 * chosen time scale dates the work in Goals and tasks (apps/assessments/readiness_plan.py).
 */
export function PacePage() {
  return <RequireSprint>{(sprint) => <Body sprint={sprint} />}</RequireSprint>;
}

const POLL_MS = 5000;

function Body({ sprint }: { sprint: Sprint }) {
  const { cap, view } = useResultView(sprint.id);
  const runId = cap.run.data?.id || '';
  const working = useResource<ReadinessPlan>(() => getReadinessPlan(sprint.id), `readiness-plan:${sprint.id}`);
  const [params] = useSearchParams();
  const [selected, setSelected] = useState<PaceName | null>(null);
  const preview = useResource<TransformationPlanResponse>(
    () => getTransformationPlan(sprint.id, runId, selected || undefined),
    `plan:${sprint.id}:${runId}:${selected}`, !!runId,
  );
  const data = preview.data?.run_id === runId ? preview.data : null;
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState<string | null>(null);
  const [compare, setCompare] = useState(false);
  // The time scale is chosen once and fixed until the next assessment (Harsha, 3 Dec 2026): `asking` holds the one
  // waiting for the "are you sure" answer.
  const [asking, setAsking] = useState<PaceName | null>(null);
  const chosenPlan = working.data?.has_plan ? working.data : null;
  const chosen = chosenPlan ? chosenPlan.pace : null;
  // ?task=2-1 opens pillar 2, scrolls to its task 1 and opens its "How to do it" (3.8).
  const focus = params.get('task') || '';

  // Previewing and polling never request paid work.
  usePolling(preview.refetch, data?.status === 'writing' || data?.status === 'waiting', POLL_MS);
  const generate = async () => {
    setBusy(true);
    setError(null);
    try {
      await writeTransformationPlan(sprint.id, runId, selected || undefined);
      await preview.refetch();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  // On opening: the college's own plan, or, before a choice, the short-term plan (C3).
  const shortest = data?.durations.length ? [...data.durations].sort((a, b) => a.months - b.months)[0].pace : null;
  useEffect(() => {
    if (!selected && data && !working.loading) setSelected(chosen || shortest);
  }, [data, chosen, shortest, selected, working.loading]);
  // A link to a task opens the college's own plan (or the one on show) at that task.
  useEffect(() => { if (focus && chosen && selected !== chosen) setSelected(chosen); }, [focus]); // eslint-disable-line react-hooks/exhaustive-deps

  const adoptPace = async (pace: PaceName) => {
    setError(null);
    setBusy(true);
    try {
      working.setData((await setReadinessPace(sprint.id, pace, runId)).data);
      setSaved(pace);
      setAsking(null);
      setCompare(false);
    } catch (e) {
      if (isAxiosError(e) && e.response?.data?.code === 'pace_locked') {
        setAsking(null);
        setSelected(null);
        await working.refetch();
      }
      setError(errorMessage(e));
    } finally { setBusy(false); }
  };
  const resetPace = async () => {
    setError(null);
    setBusy(true);
    try { working.setData((await resetReadinessPace(sprint.id)).data); setSaved(null); }
    catch (e) { setError(errorMessage(e)); } finally { setBusy(false); }
  };
  const staff = !!working.data?.staff;
  // Download plan: InGage staff at any time; a college once its time scale is chosen and fixed.
  const [downloading, setDownloading] = useState<PaceName | null>(null);
  const canDownload = staff || !!chosen;
  const download = async (pace: PaceName) => {
    setError(null);
    setDownloading(pace);
    try { await downloadTransformationPlan(sprint.id, runId, pace); }
    catch (e) { setError(errorMessage(e)); } finally { setDownloading(null); }
  };
  const downloads = { canDownload, downloading, onDownload: (p: PaceName) => void download(p) };

  if (cap.loading) return <Loading label="Loading your plan…" />;
  if (cap.error) return <ErrorState error={cap.error} onRetry={() => void cap.runs.refetch()} />;
  if (!view || !runId) return <NoResult cap={cap}>Your plan appears once the assessment has run.</NoResult>;
  if (working.error) return <ErrorState error={working.error} onRetry={working.refetch} />;
  if (preview.error) return <ErrorState error={preview.error} onRetry={preview.refetch} />;
  if (!data) return <Loading label="Loading your plan…" />;

  const pv = view.run.next_steps?.presentation;
  const plan = data.plan && selected && data.plan.pace === selected ? data.plan : null;
  const editable = working.data?.editable ?? false;
  const levels = levelCounts(pv?.cards);
  const durationOf = (pace: PaceName | null) => data.durations.find((d) => d.pace === pace);
  const shownInfo = scaleOf(durationOf(selected)?.months || 0, durationOf(selected)?.label);
  const chosenInfo = chosen ? scaleOf(durationOf(chosen)?.months || 0, durationOf(chosen)?.label) : null;
  const looking = !!chosen && !!selected && selected !== chosen;
  const goTask = (anchor: string) => `${pathOf('plan')}?task=${anchor}`;

  return (
    <>
      {error && <Notice tone="error" onClose={() => setError(null)}>{error}</Notice>}
      {/* The rule that decides whether the work counts, second on the page and once (Plan-14; spec 3.2). */}
      <RecordsNote />

      {pv && <WhereToStart v={pv} plan={plan} word={shownInfo.word} durations={data.durations} goTask={goTask} />}

      <WritingStatus data={data} staff={staff} busy={busy} onGenerate={generate} />
      <section className="plan-block" aria-label="The time scale">
        {chosenPlan && chosenInfo ? (
          // State B: chosen. One block; the three cards fold away behind "Compare" (C2).
          <div className="pace-chosen-block">
            <div className="pace-chosen-top">
              <div>
                <div className="v6-kicker">Your time scale</div>
                <strong className="pace-name">{chosenInfo.name}, {chosenInfo.length}</strong>
                <p>Chosen on {date(chosenPlan.chosen_at)}{chosenPlan.chosen_by ? ` by ${chosenPlan.chosen_by}` : ''}. The choice stays fixed until the next assessment. Chosen by mistake? Ask InGage to reset it.</p>
                {staff && <button className="text-btn" disabled={busy} onClick={() => void resetPace()}>Reset the time scale (InGage staff)</button>}
              </div>
              <div className="ws-row">
                <button className="secondary-button" disabled={!!downloading} onClick={() => chosen && void download(chosen)}>
                  {downloading === chosen ? 'Preparing PDF…' : 'Download plan'}</button>
                <button className="secondary-button" onClick={() => setCompare(!compare)}>{compare ? 'Hide the three time scales' : 'Compare the three time scales'}</button>
              </div>
            </div>
            {compare && <ScaleCards data={data} selected={selected} chosen={chosen} editable={false} onSee={setSelected} onChoose={() => undefined} {...downloads} />}
          </div>
        ) : (
          // State A: nothing chosen.
          <div className="pace-choose-block">
            <div className="v6-kicker">Choose a time scale</div>
            <h2 className="v6-h">How much of the plan will the {pv?.word_title || 'institution'} take on?</h2>
            <p className="muted">The same plan at three lengths: a longer one goes further, from setting things up to using them
              regularly and then reviewing their results. <strong>The choice decides which tasks Goals and tasks tracks, and stays
              fixed until the next assessment.</strong></p>
            <ScaleCards data={data} selected={selected} chosen={null} editable={editable && !!plan?.written} onSee={setSelected}
              onChoose={(pace) => { setSelected(pace); setAsking(pace); }} {...downloads} />
            {asking && (
              <div className="pace-confirm" role="alertdialog" aria-label="Choose this plan">
                <strong>Choose the {scaleOf(durationOf(asking)?.months || 0).word} plan?</strong>
                <p>Goals and tasks will follow this plan. It cannot be changed
                  until the next assessment.</p>
                <div className="ws-row">
                  <button className="primary-action" disabled={busy || !plan?.written || plan.pace !== asking} onClick={() => void adoptPace(asking)}>Yes, choose it</button>
                  <button className="secondary-button" disabled={busy} onClick={() => setAsking(null)}>Go back</button>
                </div>
              </div>
            )}
          </div>
        )}
        <p className="muted plan-estimate">The scores are estimates. They assume every requirement in the plan is found in place at
          the next assessment. Confirm staff time, budget and purchasing before committing.</p>
        {saved && chosen === saved && (
          <Notice tone="success" onClose={() => setSaved(null)}>Goals and tasks now follows the {chosenInfo?.word} plan.</Notice>
        )}
      </section>

      {selected && (
        <section className="plan-block" aria-label="The full plan">
          {/* State C: looking at a time scale that is not the college's plan (Plan-5). */}
          {looking && (
            <div className="pace-looking" role="status">
              <p><strong>You are looking at the {shownInfo.word} plan.</strong> Your plan is {chosenInfo?.name.toLowerCase()}, {chosenInfo?.length}.</p>
              <button className="secondary-button" onClick={() => setSelected(chosen)}>Back to your plan</button>
            </div>
          )}
          {plan && (
            <>
              <div className="section-head plan-head">
                <div>
                  <div className="v6-kicker">The full plan{looking ? ' · not your plan' : ''}</div>
                  <h2 className="v6-h">The {shownInfo.word} plan: {plan.pillars.reduce((n, p) => n + p.tasks.length, 0)} tasks in {plan.pillars.filter((p) => p.tasks.length).length} areas</h2>
                  <p className="muted">{plan.phases.length ? `Months 1 to ${Math.max(...plan.phases.map((p) => p.to))}. ` : ''}
                    {chosen ? 'Open an area to see where it stands and what to do.' : 'Shown so you can read it. Nothing is chosen yet.'}</p>
                </div>
                {chosen && !looking && <Link className="btn primary" to={pathOf('goals')}>Track these tasks in Goals and tasks</Link>}
              </div>
              {plan.written && (
                <p className="muted plan-suggest-note">
                  Each task has suggested steps, written from your own documents as a starting point. Adapt them to how
                  your institution works; they are suggestions, not part of the assessment.
                </p>
              )}
              <StatusKey />
              <div className="plan-pillars">
                {plan.pillars.map((p) => (
                  <PillarPlan key={`${plan.pace}:${p.code}`} pillar={p} levels={levels} word={shownInfo.word}
                    inPlan={plan.phases.map((ph) => ph.stage)} all={plan.pillars} focus={focus} goTask={goTask} />
                ))}
              </div>
            </>
          )}
        </section>
      )}

      <div className="spacer" />
      <div className="callout">
        <p>Have your own plan already? Check it against your assessment.</p>
        <Link className="text-btn" to={pathOf('plancompare')}>Check your own plan</Link>
      </div>
    </>
  );
}

/** The three time scale cards (3.4): name, length, sentence, the three-part bar, counts and the projection. */
function ScaleCards({ data, selected, chosen, editable, onSee, onChoose, canDownload, downloading, onDownload }: {
  data: TransformationPlanResponse; selected: PaceName | null; chosen: PaceName | null; editable: boolean;
  onSee: (p: PaceName) => void; onChoose: (p: PaceName) => void;
  canDownload: boolean; downloading: PaceName | null; onDownload: (p: PaceName) => void;
}) {
  return (
    <div className="route-grid scale-cards">
      {[...data.durations].sort((a, b) => a.months - b.months).map((d) => {
        const info = scaleOf(d.months, d.label);
        const onShow = selected === d.pace;
        const tasks = data.plan && data.plan.pace === d.pace ? data.plan.pillars.reduce((n, p) => n + p.tasks.length, 0) : null;
        return (
          <article key={d.pace} className={`route scale-card${onShow ? ' recommended' : ''}`}>
            {chosen === d.pace ? <div className="route-band">Your plan</div> : onShow && <div className="route-band lime">Shown below</div>}
            <div className="route-content">
              <h3>{info.name}</h3>
              <small className="muted">{info.length}</small>
              {info.sentence && <p>{info.sentence}</p>}
              <ScaleBar info={info} />
              <p className="scale-counts">{tasks !== null ? `${tasks} tasks · ` : ''}{d.practices} requirement{d.practices === 1 ? '' : 's'}</p>
              <p className="route-projection">If all are found in place: <ProjectionText projection={d.projection} />.</p>
              <div className="ws-row scale-actions">
                {chosen !== d.pace && <button className="secondary-button" disabled={onShow} onClick={() => onSee(d.pace)}>{onShow ? 'Shown below' : 'See this plan'}</button>}
                {editable && !chosen && <button className="primary-action" onClick={() => onChoose(d.pace)}>Choose this plan</button>}
                <button className="secondary-button" disabled={!canDownload || !!downloading} onClick={() => onDownload(d.pace)}
                  title={canDownload ? undefined : 'Available once a time scale has been chosen'}>
                  {downloading === d.pace ? 'Preparing PDF…' : 'Download plan'}</button>
              </div>
              {!canDownload && <small className="muted">Download is available once a time scale has been chosen.</small>}
            </div>
          </article>
        );
      })}
    </div>
  );
}

/**
 * Where to start (3.3): the three priorities, then the first step in the other six pillars, one list in two weights.
 * An index into the plan: the action and its lead, with a link to the task, which carries the detail.
 */
function WhereToStart({ v, plan, word, durations, goTask }: {
  v: ScreenView; plan: { pillars: PlanPillarView[] } | null; word: string; durations: DurationOption[]; goTask: (a: string) => string;
}) {
  const e = v.executive;
  const priorities = (e?.priorities || []).filter((p) => p.step);
  const firstCodes = new Set(priorities.map((p) => p.area_code));
  const others = inOrder(v.cards).filter((c) => c.step && !firstCodes.has(c.code));
  const count = priorities.length + others.length;
  if (!count) return null;
  // The first step is task 1 of its pillar in the plan on show; else it is not in this time scale (Plan-6).
  const taskOf = (code: string) => {
    const p = plan?.pillars.find((x) => x.code === code);
    const i = p ? p.tasks.findIndex((t) => t.recommended) : -1;
    return p && i >= 0 ? `${p.number}-${i + 1}` : '';
  };
  const line = (code: string, lead: string | undefined, comes?: { word: string } | null) => {
    const leadChip = lead ? <small className="first-lead-chip"><span>Suggested lead</span>{asName(lead)}</small> : null;
    if (!plan) return leadChip && <span className="first-line">{leadChip}</span>;
    const anchor = taskOf(code);
    // Plan-6: say when the step comes, from the server's time_scale on the step (4 Dec 2026).
    if (!anchor) return <small className="first-lead muted">Not in the {word} plan. {comes && comes.word !== word
      ? `This step belongs to the ${comes.word} plan.` : 'This step comes in a longer time scale.'}</small>;
    return (
      <span className="first-line">
        {leadChip}
        <Link to={goTask(anchor)}>See this task in the plan <span aria-hidden="true">→</span></Link>
      </span>
    );
  };
  // Overview-5's bridge: what reaching the next tier takes, and which time scale does it.
  const tierIndex = (name: string) => v.levels.findIndex((l) => l.name === name);
  const next = v.level.next;
  const reaching = next ? [...durations].sort((a, b) => a.months - b.months).find((d) => tierIndex(d.projection.tier) >= tierIndex(next)) : undefined;
  const stop = (s: string) => { const t = s.trim(); const c = t ? t[0].toUpperCase() + t.slice(1) : t; return /[.!?]$/.test(c) ? c : `${c}.`; };
  return (
    <section className="plan-block where-start" aria-label="Where to start">
      <div className="v6-kicker">Where to start</div>
      <h2 className="v6-h">{count === 9 ? 'Nine first steps' : `${count} first steps`}, one in each area.{priorities.length ? ` ${['', 'One', 'Two', 'Three'][priorities.length] || priorities.length} of them ${priorities.length === 1 ? 'is a priority' : 'are priorities'}.` : ''}</h2>
      <p className="muted">{priorities.length ? `The ${priorities.length === 1 ? 'priority is the largest gap' : 'priorities are the largest gaps'} in what has been set up: written rules, a named office, a first version. ` : ''}Each first step is also the first task of its area in the full plan below.</p>
      {priorities.length > 0 && <div className="first-list">
        {priorities.map((p, i) => (
          <div key={p.area_code} className="first-row prio">
            <b className="n" aria-label={`Priority ${i + 1}`}>{i + 1}</b>
            <div className="what">
              <span className="first-area"><b>Area {v.cards.find((c) => c.code === p.area_code)?.number ?? ''}</b>{p.area}</span>
              {p.title ? <><p className="t">{p.title}</p><p>{p.text}</p></> : <p className="t">{p.text}</p>}</div>
            <div className="step-panel"><div className="v6-kicker g">First step</div><p>{stop(p.step!.title)}</p>{line(p.area_code, p.step!.lead, p.step!.time_scale)}</div>
          </div>
        ))}
      </div>}
      {others.length > 0 && priorities.length > 0 && <div className="first-divider v6-kicker">First step in the other {others.length === 6 ? 'six' : others.length} areas</div>}
      {others.length > 0 && (
        <div className="first-grid">
          {others.map((c) => (
            <div key={c.code} className="first-card">
              <span className="first-area"><b>Area {c.number}</b>{c.name}</span>
              <p>{stop(c.step!.title)}</p>
              {line(c.code, c.step!.lead, c.step!.time_scale)}
            </div>
          ))}
        </div>
      )}
      {next && reaching && e?.next_from != null && (
        <p className="muted where-bridge">Reaching the next rating tier, {next} ({e.next_from} out of 100), takes more than these
          {count === 9 ? ' nine' : ''} steps: {reaching.practices} requirements across the areas need to be in place. That is the {scaleOf(reaching.months, reaching.label).word} plan.</p>
      )}
    </section>
  );
}

/** How a plan's work comes to count (3 Dec 2026, Harsha: "it says submit; is there a way to submit?"). */
export function RecordsNote() {
  return (
    <p className="plan-records"><strong>Keep the records these tasks produce.</strong> Finishing a task does not change the
      score. A requirement counts when a document shows it, so the records are what the next assessment reads. Send them
      with your documents then.</p>
  );
}

function WritingStatus({ data, staff, busy, onGenerate }: {
  data: TransformationPlanResponse; staff: boolean; busy: boolean; onGenerate: () => void;
}) {
  if (data.status === 'written') return null;
  if (data.status === 'writing') {
    return <Notice tone="info">InGage is preparing the plan for all three time scales. You can preview the outline below.</Notice>;
  }
  if (!staff) {
    return <Notice tone="info">You can compare the outlines now. Once InGage prepares the plan, reopen this page to choose a time scale.</Notice>;
  }
  if (data.status === 'waiting') {
    return <Notice tone="info">Another assessment job is running. You can generate the plan after it finishes.</Notice>;
  }
  const plain = data.status === 'unavailable';
  const failed = data.status === 'failed';
  return (
    <Notice tone={failed ? 'error' : 'info'}>
      {failed && <p>Plan preparation stopped. {data.job?.detail}</p>}
      {plain ? 'AI writing is off. Save the outline so the college can choose a time scale.'
        : 'Generating the plan uses AI credits for all three time scales, including any missing next steps.'}{' '}
      <button className="primary-action" disabled={busy} onClick={onGenerate}>
        {busy ? 'Starting…' : plain ? 'Save outline' : failed ? 'Retry plan generation' : 'Generate plan'}
      </button>
    </Notice>
  );
}

/** {indicator code: {F|A|O: the level's requirements' statuses, in the rubric's order}} from the result view. */
export function levelCounts(cards: { topics: { code: string; practices: { id: string; status: string }[] }[] }[] | undefined) {
  const m = new Map<string, Record<string, string[]>>();
  for (const c of cards || []) for (const t of c.topics) {
    const row: Record<string, string[]> = {};
    for (const p of t.practices) { const l = levelOf(p.id); if (l) (row[l] ||= []).push(p.status); }
    m.set(t.code, row);
  }
  return m;
}

/** "Task 1 and task 2": the tasks a task comes after, matched by their action in this pillar or another (3.7). */
export function afterItems(after: string[] | undefined, pillar: PlanPillarView, all: PlanPillarView[], goTask: (a: string) => string) {
  const norm = (s: string) => s.replace(/\.$/, '').trim().toLowerCase();
  return (after || []).map((text) => {
    for (const p of [pillar, ...all.filter((x) => x.code !== pillar.code)]) {
      const i = p.tasks.findIndex((t) => norm(t.action) === norm(text));
      if (i >= 0) return { text: p.code === pillar.code ? `task ${i + 1}` : `task ${i + 1} in area ${p.number}`, to: goTask(`${p.number}-${i + 1}`) };
    }
    return { text: text.replace(/\.$/, '') };
  }).map((x, i) => (i === 0 ? { ...x, text: x.text[0].toUpperCase() + x.text.slice(1) } : x));
}

/** A plan task as the shared task card reads it. */
export function planCard(task: PlanTaskView, n: number, pillar: PlanPillarView, all: PlanPillarView[], goTask: (a: string) => string): TaskCardData {
  return {
    anchor: `${pillar.number}-${n}`, number: n, title: task.action, recommended: task.recommended,
    checkFirst: task.kind === 'check_first' ? checkFirstWhy(task.practices.map((p) => p.status)) : undefined,
    spending: task.spending, brief: task.how, builds_on: task.builds_on, lead: task.owner.name, scope: task.scope,
    after: task.after?.length ? <AfterLinks items={afterItems(task.after, pillar, all, goTask)} /> : undefined,
    // A plain task's title is its requirement's standard: then only the present result under it.
    done: task.practices.map((p) => ({ id: p.id, text: task.written ? p.done_when : '', status: p.status })).filter((d) => d.text || d.status),
    steps: task.steps,
  };
}

function PillarPlan({ pillar, levels, word, inPlan, all, focus, goTask }: {
  pillar: PlanPillarView; levels: Map<string, Record<string, string[]>>; word: string; inPlan: PlanStage[];
  all: PlanPillarView[]; focus: string; goTask: (a: string) => string;
}) {
  const focused = focus.split('-')[0] === String(pillar.number);
  const [open, setOpen] = useState(focused);
  useEffect(() => { if (focused) setOpen(true); }, [focused]);
  const phases: { name: string; months: [number, number]; tasks: { task: PlanTaskView; n: number }[] }[] = [];
  pillar.tasks.forEach((task, i) => {
    let phase = phases.find((p) => p.name === task.phase);
    if (!phase) { phase = { name: task.phase, months: task.months, tasks: [] }; phases.push(phase); }
    phase.tasks.push({ task, n: i + 1 });
  });
  const practices = pillar.tasks.reduce((n, t) => n + t.practices.length, 0);
  const later = word === 'short-term' ? 'the medium-term and long-term plans' : word === 'medium-term' ? 'the long-term plan' : 'a longer time scale';
  return (
    <details className="plan-pillar surface" open={open} onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}>
      <summary>
        <span className="plan-pillar-number">{pillar.number}</span>
        <span className="plan-pillar-title"><strong>{pillar.name}</strong></span>
        <small className="plan-pillar-count">{pillar.tasks.length
          ? `${pillar.tasks.length} task${pillar.tasks.length === 1 ? '' : 's'} · ${practices} requirement${practices === 1 ? '' : 's'}`
          : pillar.open === 0 ? 'Every requirement is already in place.'
            : `Nothing in the ${word} plan. Its ${pillar.beyond} open requirement${pillar.beyond === 1 ? '' : 's'} come${pillar.beyond === 1 ? 's' : ''} in ${later}.`}</small>
      </summary>
      {open && (
        <div className="plan-pillar-body">
          {pillar.dimensions && pillar.dimensions.length > 0 && <DimensionStandings dimensions={pillar.dimensions} counts={levels} inPlan={inPlan} planWord={word} />}
          {phases.map((phase) => (
            <section key={phase.name} className="plan-phase">
              <h4>{monthsWords(phase.months[0], phase.months[1])} · {phaseWords(phase.name).toLowerCase()}</h4>
              {pillar.aims.filter((a) => a.phase === phase.name).map((a) => <p key={a.stage} className="plan-aim">By the end: {aimText(a.text)}</p>)}
              <ol className="plan-tasks task-cards">
                {phase.tasks.map(({ task, n }) => (
                  <TaskCard key={task.practice_ids.join('+')} t={planCard(task, n, pillar, all, goTask)}
                    focus={focus === `${pillar.number}-${n}`} />
                ))}
              </ol>
            </section>
          ))}
          {pillar.tasks.length > 0 && pillar.beyond > 0 && (
            <p className="muted plan-beyond">{pillar.beyond} more requirement{pillar.beyond === 1 ? '' : 's'} in this area come{pillar.beyond === 1 ? 's' : ''} in {later}.</p>
          )}
        </div>
      )}
    </details>
  );
}

/** Why a task says "Check first": on a Stage 1 result, a practice not found in the documents may exist without having
 * been sent; one partly found may have the rest on file. Either way, check before starting new work. */
export function checkFirstWhy(statuses: string[]) {
  return statuses.every((s) => s === 'not_shown')
    ? 'Nothing on this was found in the documents. It may exist without having been sent, so check before starting new work.'
    : 'Part of this was found in the documents. The rest may already exist, so check and put it on record before starting new work.';
}

/** An aim after "By the end:": "The institution will have a named office ..." reads "a named office ..."; a
 * sentence in another form is kept whole, and always ends with a full stop (Plan-9). */
export function aimText(text: string) {
  const t = (text || '').trim();
  const m = t.match(/^The (?:institution|college|university) will (?:have )?(.+)$/i);
  let out = m ? m[1] : t;
  out = /^(The|A|An|Each|Every) /.test(out) ? out[0].toLowerCase() + out.slice(1) : out;
  return out && !/[.!?]$/.test(out) ? `${out}.` : out;
}

/** "If all are found in place: ..." for a time scale. The longest takes in every practice, which any college would turn
 * into 100 out of 100, so it is said in words rather than as a number (2 Dec 2026). */
export function ProjectionText({ projection }: { projection: DurationOption['projection'] }) {
  if (projection.every_practice || projection.score === null) {
    // Plan-4: the reason there is no figure, said on the card.
    return <>every requirement in place, the <strong>{projection.tier}</strong> tier</>;
  }
  return <>about {projection.score} out of 100, the <strong>{projection.tier}</strong> tier</>;
}
