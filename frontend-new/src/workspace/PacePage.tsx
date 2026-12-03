import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { RequireSprint } from '../components/RequireSprint';
import { ErrorState, Loading, Notice, Pill } from '../components/ui';
import { useResource } from '../hooks/useResource';
import { pathOf } from '../navigation';
import { getReadinessPlan, resetReadinessPace, setReadinessPace } from '../services/assessments';
import { getTransformationPlan, writeTransformationPlan } from '../services/capability';
import type { DimensionStanding, DurationOption, PaceName, PlanPillarView, PlanStep, PlanTaskView, ReadinessPlan, Sprint, TransformationPlanResponse } from '../types/api';
import { errorMessage } from '../utils/errors';
import { date } from '../utils/format';
import { afterLine, monthsLabel, PRACTICE_WORDS, practiceTone, stageStatus, standingLine, stepParts } from '../utils/readinessPlan';
import { asLine, countWords, FactRows } from './FactRows';
import { Icon } from './Icon';
import { NoResult } from './NoResult';
import { useResultView } from './useResult';

/**
 * Transformation › Choose a pace (2 Dec 2026): three time scales as buttons; a click shows that time scale's
 * transformation plan for every pillar (backend capability/transformation_plan.py). The plan is written once for the
 * result, on the first click; every later click, on any time scale, reads what was written. The chosen pace dates
 * the work in Goals and tasks (apps/assessments/readiness_plan.py).
 */
export function PacePage() {
  return <RequireSprint>{(sprint) => <Body sprint={sprint} />}</RequireSprint>;
}

const POLL_MS = 5000;

function Body({ sprint }: { sprint: Sprint }) {
  const { cap, view } = useResultView(sprint.id);
  const runId = cap.run.data?.id || '';
  const working = useResource<ReadinessPlan>(() => getReadinessPlan(sprint.id), `readiness-plan:${sprint.id}`);
  const [selected, setSelected] = useState<PaceName | null>(null);
  const [data, setData] = useState<TransformationPlanResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState<string | null>(null);
  // The time scale is chosen once and fixed until the next assessment (Harsha, 3 Dec 2026): `asking` holds the one
  // waiting for the "are you sure" answer.
  const [asking, setAsking] = useState<PaceName | null>(null);
  const chosenPlan = working.data?.has_plan ? working.data : null;
  const chosen = chosenPlan ? chosenPlan.pace : null;

  const load = useCallback(async (pace: PaceName | null, write: boolean | 'retry') => {
    if (!runId) return;
    setError(null);
    try {
      const read = (await getTransformationPlan(sprint.id, runId, pace || undefined)).data;
      // The first click on a time scale asks for the plan to be written; it is written once for every time scale.
      // A failed plan is written again only from "Try again" (write === 'retry'), never by a click on a time scale.
      const needs = (write && (read.status === 'not_started' || read.status === 'waiting' || read.status === 'unavailable'))
        || (write === 'retry' && read.status === 'failed');
      setData(needs ? (await writeTransformationPlan(sprint.id, runId, pace || undefined)).data : read);
    } catch (e) { setError(errorMessage(e)); }
  }, [sprint.id, runId]);

  // The time scales and their projections, and the chosen pace's plan once one has been written.
  useEffect(() => { void load(null, false); }, [load]);
  useEffect(() => {
    if (!selected && data?.status === 'written') setSelected(chosen || 'Progressive');
  }, [data?.status, chosen, selected]);
  useEffect(() => { if (selected) void load(selected, true); }, [selected, load]);
  // While it is being written (or waits for another job of this assessment), ask again every few seconds.
  useEffect(() => {
    if (!selected || !data || !['writing', 'waiting'].includes(data.status)) return undefined;
    const timer = window.setTimeout(() => void load(selected, data.status === 'waiting'), POLL_MS);
    return () => window.clearTimeout(timer);
  }, [data, selected, load]);

  const adoptPace = async (pace: PaceName) => {
    setError(null);
    setBusy(true);
    try {
      working.setData((await setReadinessPace(sprint.id, pace, runId)).data);
      setSaved(pace);
      setAsking(null);
    } catch (e) { setError(errorMessage(e)); } finally { setBusy(false); }
  };
  const resetPace = async () => {
    setError(null);
    setBusy(true);
    try { working.setData((await resetReadinessPace(sprint.id)).data); setSaved(null); }
    catch (e) { setError(errorMessage(e)); } finally { setBusy(false); }
  };
  const staff = !!working.data?.staff;

  if (cap.loading) return <Loading label="Loading the time scales…" />;
  if (cap.error) return <ErrorState error={cap.error} onRetry={() => void cap.runs.refetch()} />;
  if (!view || !runId) return <NoResult cap={cap}>The plan appears once the assessment has run.</NoResult>;
  if (!data) return error ? <ErrorState error={error} onRetry={() => void load(selected, false)} /> : <Loading label="Loading the time scales…" />;

  const plan = data.plan && selected && data.plan.pace === selected ? data.plan : null;
  const editable = working.data?.editable ?? false;

  return (
    <>
      {error && <Notice tone="error" onClose={() => setError(null)}>{error}</Notice>}
      {chosenPlan ? (
        <div className="pace-chosen" role="status">
          <strong>The plan: {data.durations.find((d) => d.pace === chosenPlan.pace)?.label || chosenPlan.pace}</strong>
          <p>Chosen on {date(chosenPlan.chosen_at)}{chosenPlan.chosen_by ? ` by ${chosenPlan.chosen_by}` : ''}. Due dates in Goals and
            tasks count from that day. The choice stays fixed until the next assessment; if it was made by mistake,
            ask InGage to reset it. The other time scales can still be looked at.</p>
          {staff && <button className="text-btn" disabled={busy} onClick={() => void resetPace()}>Reset the time scale (InGage staff)</button>}
        </div>
      ) : (
        <p style={{ margin: '0 0 14px', maxWidth: 820, lineHeight: 1.55 }}>These are three versions of the same plan: a
          longer one takes in more of the work. Look at each, then choose one. <strong>The choice sets the due dates in
          Goals and tasks and stays fixed until the next assessment.</strong></p>
      )}
      <div className="route-grid" role="tablist" aria-label="Time scale">
        {data.durations.map((d) => {
          const isSelected = selected === d.pace;
          return (
            <button key={d.pace} type="button" role="tab" aria-selected={isSelected}
              className={`route route-button ${isSelected ? 'recommended' : ''}`} onClick={() => setSelected(d.pace)}>
              {chosen === d.pace && <div className="route-band">The plan</div>}
              <div className="route-content">
                <div className="duration">{d.label}</div>
                <p>{d.scope}.</p>
                <small>{d.practices} practice{d.practices === 1 ? '' : 's'} to work on</small>
                <p className="route-projection">If completed: <ProjectionText projection={d.projection} /></p>
              </div>
            </button>
          );
        })}
      </div>
      <p className="muted" style={{ fontSize: 13, margin: '14px 0 0' }}>
        The projection assumes every practice in the time scale is evidenced in a new assessment. It is an estimate, not a promise; confirm staff time, budget and purchasing before you commit.
      </p>

      {selected && (
        <>
          <div className="spacer" />
          <WritingStatus data={data} onRetry={() => void load(selected, 'retry')} />
          {plan && (
            <>
              <div className="section-head">
                <div>
                  <h2>Your {plan.label} plan</h2>
                  <p>{plan.phases.map((p) => `${monthsLabel(p.from, p.to)}: ${p.name.toLowerCase()}`).join(' · ')}</p>
                </div>
                {chosen === plan.pace
                  ? <Link className="text-btn" to={pathOf('goals')}>Track this plan in Goals and tasks <Icon name="chevron" size={14} /></Link>
                  : editable && !chosen && (
                    <button className="primary-action" disabled={busy || !plan.written}
                      title={plan.written ? '' : 'Available once the plan has been written'}
                      onClick={() => setAsking(plan.pace)}>Choose this plan</button>
                  )}
              </div>
              {asking === plan.pace && !chosen && (
                <div className="pace-confirm" role="alertdialog" aria-label="Choose this plan">
                  <strong>Choose the {plan.label} plan?</strong>
                  <p>Goals and tasks will follow this plan, with due dates counted from today. It cannot be changed
                    until the next assessment.</p>
                  <div className="ws-row">
                    <button className="primary-action" disabled={busy} onClick={() => void adoptPace(plan.pace)}>Yes, choose it</button>
                    <button className="secondary-button" disabled={busy} onClick={() => setAsking(null)}>Go back</button>
                  </div>
                </div>
              )}
              {saved === plan.pace && chosen === plan.pace && (
                <Notice tone="success" onClose={() => setSaved(null)}>
                  Goals and tasks now follows the {plan.label} plan, with due dates counted from today.
                </Notice>
              )}
              {plan.written && (
                <p className="muted" style={{ fontSize: 13 }}>
                  Each task has suggested steps, written from your own documents as a starting point. Adapt them to how
                  your institution works; they are suggestions, not part of the assessment.
                </p>
              )}
              <div className="plan-pillars">
                {plan.pillars.map((p) => <PillarPlan key={`${plan.pace}:${p.code}`} pillar={p}
                  open={p.code === plan.pillars.find((x) => x.tasks.length)?.code} />)}
              </div>
              <RecordsNote />
            </>
          )}
        </>
      )}

      <div className="spacer" />
      <div className="callout"><Icon name="route" />
        <p>Assign the work and track it in Goals and tasks. Have your own plan already? Check it against your assessment.</p>
        <Link className="text-btn" to={pathOf('goals')}>Goals and tasks <Icon name="chevron" size={14} /></Link>
        <Link className="text-btn" to={pathOf('plancompare')}>Check your own plan <Icon name="chevron" size={14} /></Link>
      </div>
    </>
  );
}

/** How a plan's work comes to count (3 Dec 2026, Harsha: "it says submit; is there a way to submit?"). Nothing is
 * submitted between assessments: the records are what the next assessment reads. */
export function RecordsNote() {
  return (
    <p className="plan-records"><strong>Keep the records these steps produce.</strong> Completing a task here does not
      change the score. A practice counts when a document shows it, so the records are what the next assessment reads.
      Send them with your documents then.</p>
  );
}

function WritingStatus({ data, onRetry }: { data: TransformationPlanResponse; onRetry: () => void }) {
  if (data.status === 'writing' || data.status === 'waiting') {
    return (
      <Notice tone="info">
        Writing your plan for every pillar. This takes a few minutes, and happens once: every time scale then reads the
        same plan. You can leave this page and come back. Until then, each practice is shown in its plain form.
      </Notice>
    );
  }
  if (data.status === 'failed') {
    return (
      <Notice tone="error">
        The plan could not be written{data.job?.detail ? `: ${data.job.detail}` : ''}. Each practice is shown in its plain form.{' '}
        <button className="text-btn" onClick={onRetry}>Try again</button>
      </Notice>
    );
  }
  return null;
}

function PillarPlan({ pillar, open }: { pillar: PlanPillarView; open: boolean }) {
  const phases: { name: string; months: [number, number]; tasks: PlanTaskView[] }[] = [];
  for (const task of pillar.tasks) {
    let phase = phases.find((p) => p.name === task.phase);
    if (!phase) { phase = { name: task.phase, months: task.months, tasks: [] }; phases.push(phase); }
    phase.tasks.push(task);
  }
  const practices = pillar.tasks.reduce((n, t) => n + t.practices.length, 0);
  return (
    <details className="plan-pillar surface" open={open}>
      <summary>
        <span className="plan-pillar-number">{pillar.number}</span>
        <span className="plan-pillar-title"><strong>Pillar {pillar.number}: {pillar.name}</strong>
          <small>{pillar.tasks.length ? `${pillar.tasks.length} task${pillar.tasks.length === 1 ? '' : 's'} · ${practices} practice${practices === 1 ? '' : 's'}` : 'Nothing to do at this time scale'}</small>
        </span>
      </summary>
      <div className="plan-pillar-body">
        {pillar.tasks.length === 0 && (
          <p className="muted">{pillar.open === 0 ? 'Every practice in this pillar is already evidenced.'
            : `The ${pillar.beyond} practice${pillar.beyond === 1 ? '' : 's'} still open here come${pillar.beyond === 1 ? 's' : ''} in a longer time scale.`}</p>
        )}
        {pillar.dimensions && pillar.dimensions.length > 0 && <DimensionStandings dimensions={pillar.dimensions} />}
        {pillar.aims.length > 0 && (
          <ul className="plan-aims">
            {pillar.aims.map((a) => <li key={a.stage}><span className="muted">{a.phase}:</span> {a.text}</li>)}
          </ul>
        )}
        {phases.map((phase) => (
          <section key={phase.name} className="plan-phase">
            <h4>{monthsLabel(phase.months[0], phase.months[1])}: {phase.name}</h4>
            <ol className="plan-tasks">
              {phase.tasks.map((t) => <PlanTask key={t.practice_ids.join('+')} task={t} />)}
            </ol>
          </section>
        ))}
        {pillar.tasks.length > 0 && pillar.beyond > 0 && (
          <p className="muted" style={{ fontSize: 13 }}>{pillar.beyond} more practice{pillar.beyond === 1 ? '' : 's'} in this pillar come{pillar.beyond === 1 ? 's' : ''} in a longer time scale.</p>
        )}
      </div>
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

function PlanTask({ task }: { task: PlanTaskView }) {
  return (
    <li className="plan-task">
      <div className="plan-task-head">
        {task.recommended && <Pill tone="good" label="Start here" />}
        {task.kind === 'check_first' && <Pill tone="neutral" label="Check first" />}
      </div>
      <strong className="v6-step-title">{asLine(task.action)}</strong>
      {task.kind === 'check_first' && <p className="plan-check-why">{checkFirstWhy(task.practices.map((p) => p.status))}</p>}
      {/* One layer of how-to: the steps carry out the task's brief (a recommended step's first step is their step 1),
          so the brief shows only where a task has no steps. */}
      {task.how && task.steps.length === 0 && <p>{task.how}</p>}
      <FactRows rows={[
        { label: 'Suggested size', text: asLine(task.scope) },
        { label: 'Builds on', text: asLine(task.builds_on) },
        { label: 'Suggested lead', text: asLine(task.owner.name) },
        { label: 'Comes after', text: task.after?.length ? asLine(afterLine(task.after).replace(/^After: /, '')) : '' },
        ...task.practices.map((p) => ({ label: 'Done when', text: <>{asLine(p.done_when)} <Pill tone={practiceTone(p.status)} label={PRACTICE_WORDS[p.status]} /></> })),
      ]} />
      {task.steps.length > 0 && <SuggestedSteps steps={task.steps} spending={task.spending} />}
    </li>
  );
}

/** "If completed: ..." for a time scale. The longest takes in every practice, which any college would turn into 100
 * out of 100, so it is said in words rather than as a number (2 Dec 2026). */
export function ProjectionText({ projection }: { projection: DurationOption['projection'] }) {
  if (projection.every_practice || projection.score === null) {
    return <>every practice in the assessment evidenced, the <strong>{projection.tier}</strong> tier</>;
  }
  return <><strong>{projection.tier}</strong>, about {projection.score} out of 100</>;
}

/** A task's suggested implementation (2 Dec 2026): the steps an administrator could follow, offered as a starting
 * point. Folded by default so the plan stays readable; a mark where a step spends money or takes on people. */
export function SuggestedSteps({ steps, spending }: { steps: PlanStep[]; spending: boolean }) {
  return (
    <details className="plan-steps">
      <summary>
        How to do it: {countWords(steps.length, 'suggested step')}
        {spending && <> <Pill tone="warn" label="May need spending approval" /></>}
      </summary>
      <ol>
        {steps.map((s, i) => {
          const { step, submit } = stepParts(s);
          return <li key={i}>{step}{submit && <small className="plan-step-submit">Record to keep: {submit}</small>}</li>;
        })}
      </ol>
    </details>
  );
}

/** Where each of a pillar's dimensions stands (Harsha, 2 Dec 2026): the stage reached, strictly in order, and each
 * stage's standing. The stages are the framework's own: two practices each. */
export function DimensionStandings({ dimensions }: { dimensions: DimensionStanding[] }) {
  return (
    <div className="plan-standing">
      <h4>Where each dimension stands</h4>
      <ul>
        {dimensions.map((d) => (
          <li key={d.code}>
            <span><strong>{d.name}</strong><small className="muted">{standingLine(d)} · {d.evidenced} of {d.practices} practices evidenced</small></span>
            <span className="plan-standing-stages">
              {(['F', 'A', 'O'] as const).map((s) => (
                <Pill key={s} tone={practiceTone(stageStatus(d.stages[s]))}
                  label={{ F: 'Foundations', A: 'In practice', O: 'Results' }[s]} />
              ))}
            </span>
          </li>
        ))}
      </ul>
      <p className="muted" style={{ fontSize: 12, margin: '6px 0 0' }}>
        A stage counts as reached once its practices, and those of every stage before it, are evidenced in full.
      </p>
    </div>
  );
}
