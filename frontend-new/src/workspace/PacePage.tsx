import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { RequireSprint } from '../components/RequireSprint';
import { ErrorState, Loading, Notice, Pill } from '../components/ui';
import { StatusWord, TaskFlag } from './StatusKey';
import { useResource } from '../hooks/useResource';
import { pathOf } from '../navigation';
import { getReadinessPlan, resetReadinessPace, setReadinessPace } from '../services/assessments';
import { getTransformationPlan, writeTransformationPlan } from '../services/capability';
import type { DimensionStanding, DurationOption, PaceName, PlanPillarView, PlanStep, PlanTaskView, ReadinessPlan, Sprint, TransformationPlanResponse } from '../types/api';
import { errorMessage } from '../utils/errors';
import { date } from '../utils/format';
import { afterLine, monthsLabel, phaseWords, PRACTICE_WORDS, stageStatus, stepParts } from '../utils/readinessPlan';
import { asLine, asName, countWords, FactRows } from './FactRows';
import { StatusKey } from './StatusKey';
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
        <p style={{ margin: '0 0 14px', maxWidth: 820, lineHeight: 1.55 }}>The same plan at three lengths. Each one works
          through requirements the documents do not yet show in place; a longer one goes further, from setting things up
          to using them regularly and then checking their results. Look at each, then choose one. <strong>The choice sets
          the due dates in Goals and tasks and stays fixed until the next assessment.</strong></p>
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
                <small>Works through {d.practices} requirement{d.practices === 1 ? '' : 's'} not yet in place.</small>
                <p className="route-projection">If the next assessment finds {d.practices === 1 ? 'it' : 'all of them'} in place: <ProjectionText projection={d.projection} />.</p>
              </div>
            </button>
          );
        })}
      </div>
      <p className="muted" style={{ fontSize: 13, margin: '14px 0 0' }}>
        The scores are estimates: they assume every requirement in the plan is found in place at the next assessment.
        Confirm staff time, budget and purchasing before committing.
      </p>

      {selected && (
        <>
          <div className="spacer" />
          <WritingStatus data={data} onRetry={() => void load(selected, 'retry')} />
          {plan && (
            <>
              <div className="section-head">
                <div>
                  <h2>The plan over {plan.label}</h2>
                  <p>{plan.phases.map((p) => `${monthsLabel(p.from, p.to)}: ${phaseWords(p.name).toLowerCase()}`).join(' · ')}</p>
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
              <StatusKey />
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
      change the score. A requirement counts when a document shows it, so the records are what the next assessment reads.
      Send them with your documents then.</p>
  );
}

function WritingStatus({ data, onRetry }: { data: TransformationPlanResponse; onRetry: () => void }) {
  if (data.status === 'writing' || data.status === 'waiting') {
    return (
      <Notice tone="info">
        Writing your plan for every pillar. This takes a few minutes, and happens once: every time scale then reads the
        same plan. You can leave this page and come back. Until then, each requirement is shown in its plain form.
      </Notice>
    );
  }
  if (data.status === 'failed') {
    return (
      <Notice tone="error">
        The plan could not be written{data.job?.detail ? `: ${data.job.detail}` : ''}. Each requirement is shown in its plain form.{' '}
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
        <span className="plan-pillar-title"><strong>{pillar.name}</strong>
          <small>{pillar.tasks.length ? `${pillar.tasks.length} task${pillar.tasks.length === 1 ? '' : 's'} · ${practices} requirement${practices === 1 ? '' : 's'}` : 'Nothing to do at this time scale'}</small>
        </span>
      </summary>
      <div className="plan-pillar-body">
        {pillar.tasks.length === 0 && (
          <p className="muted">{pillar.open === 0 ? 'Every requirement in this pillar is already in place.'
            : `The ${pillar.beyond} requirement${pillar.beyond === 1 ? '' : 's'} still open here come${pillar.beyond === 1 ? 's' : ''} in a longer time scale.`}</p>
        )}
        {pillar.dimensions && pillar.dimensions.length > 0 && <DimensionStandings dimensions={pillar.dimensions} />}
        {phases.map((phase) => (
          <section key={phase.name} className="plan-phase">
            <h4>{monthsLabel(phase.months[0], phase.months[1])} · {phaseWords(phase.name)}</h4>
            {/* What the phase leaves the institution with, under its own heading (3 Dec 2026). */}
            {pillar.aims.filter((a) => a.phase === phase.name).map((a) => <p key={a.stage} className="plan-aim">By the end: {aimText(a.text)}</p>)}
            <ol className="plan-tasks">
              {phase.tasks.map((t) => <PlanTask key={t.practice_ids.join('+')} task={t} />)}
            </ol>
          </section>
        ))}
        {pillar.tasks.length > 0 && pillar.beyond > 0 && (
          <p className="muted" style={{ fontSize: 13 }}>{pillar.beyond} more requirement{pillar.beyond === 1 ? '' : 's'} in this pillar come{pillar.beyond === 1 ? 's' : ''} in a longer time scale.</p>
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
    <li className={`plan-task${task.recommended ? ' recommended' : ''}`}>
      {(task.recommended || task.kind === 'check_first') && (
        <div className="plan-task-head">
          {task.recommended && <TaskFlag kind="start" />}
          {task.kind === 'check_first' && <TaskFlag kind="check" />}
        </div>
      )}
      <strong className="v6-step-title">{asLine(task.action)}</strong>
      {task.kind === 'check_first' && <p className="plan-check-why">{checkFirstWhy(task.practices.map((p) => p.status))}</p>}
      {/* One layer of how-to: the steps carry out the task's brief (a recommended step's first step is their step 1),
          so the brief shows only where a task has no steps. */}
      {task.how && task.steps.length === 0 && <p>{task.how}</p>}
      <FactRows rows={[
        { label: 'Suggested size', text: asName(task.scope) },
        { label: 'Builds on', text: asName(task.builds_on) },
        { label: 'Suggested lead', text: asName(task.owner.name) },
        { label: 'Comes after', text: task.after?.length ? asName(afterLine(task.after).replace(/^After: /, '')) : '' },
        // A plain task's title is its requirement's standard, which is also its "done when" line: then only the
        // result. One "Done when" row, each line with its result beside it (4 Dec 2026), not a row per requirement.
        task.written
          ? { label: 'Done when', text: <ul className="done-list">{task.practices.map((p) => <li key={p.id}><span>{asLine(p.done_when)}</span><StatusWord status={p.status} /></li>)}</ul> }
          : { label: 'At present', text: <ul className="done-list">{task.practices.map((p) => <li key={p.id}><StatusWord status={p.status} /></li>)}</ul> },
      ]} />
      {task.steps.length > 0 && <SuggestedSteps steps={task.steps} spending={task.spending} />}
    </li>
  );
}

/** An aim after "By the end:": "The institution will have a named office ..." reads "a named office ..."; a
 * sentence in another form is kept whole. */
export function aimText(text: string) {
  const t = (text || '').trim();
  const m = t.match(/^The (?:institution|college|university) will (?:have )?(.+)$/i);
  const out = m ? m[1] : t;
  // "By the end: the pillar's foundations…", not "By the end: The pillar's…" (4 Dec 2026).
  return /^(The|A|An|Each|Every) /.test(out) ? out[0].toLowerCase() + out.slice(1) : out;
}

/** "If all are found in place: ..." for a time scale. The longest takes in every practice, which any college would turn into 100
 * out of 100, so it is said in words rather than as a number (2 Dec 2026). */
export function ProjectionText({ projection }: { projection: DurationOption['projection'] }) {
  if (projection.every_practice || projection.score === null) {
    return <>the <strong>{projection.tier}</strong> tier</>;
  }
  return <>about {projection.score} out of 100, in the <strong>{projection.tier}</strong> tier</>;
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
  // A table, not a line per dimension (3 Dec 2026, Harsha: "foundation evidence, not one of this many requirements
  // evidenced is just confusing"): each level is a column with what it means, each cell says the result in words.
  const levels = [
    { key: 'F' as const, name: 'Foundations', gloss: 'it is set up' },
    { key: 'A' as const, name: 'In practice', gloss: 'it is being used' },
    { key: 'O' as const, name: 'Results', gloss: 'its results are reviewed' },
  ];
  return (
    <div className="plan-standing">
      <h4>Where this pillar stands</h4>
      <p className="muted plan-standing-note">Each of the pillar's indicators is assessed at three levels. The plan
        starts with the earliest level not yet in place.</p>
      <div className="plan-standing-scroll">
        <table className="plan-standing-table">
          <thead>
            <tr><th scope="col"><span className="sr-only">Indicator</span></th>
              {levels.map((l) => <th key={l.key} scope="col"><strong>{l.name}</strong><small>{l.gloss}</small></th>)}</tr>
          </thead>
          <tbody>
            {dimensions.map((d) => (
              <tr key={d.code}>
                <th scope="row">{d.name}</th>
                {levels.map((l) => {
                  const status = stageStatus(d.stages[l.key]);
                  return <td key={l.key}><span className={`mark ${status}`} aria-hidden="true" />{PRACTICE_WORDS[status]}</td>;
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
