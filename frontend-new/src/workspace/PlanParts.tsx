/**
 * The pieces of the merged Your plan tab and of Goals and tasks (design: claude/ai-ready-plan-tab-design-spec-4-dec.md,
 * chat F, 4 Dec 2026): the time scales in plain names, "Where this pillar stands" with a mark and a count for each
 * level, and the task card both tabs draw from, so a task reads the same in both.
 */
import { useEffect, useRef, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import type { DimensionStanding, PlanStage, PlanStep } from '../types/api';
import { LEVELS } from '../utils/glossary';
import { levelCount } from '../utils/practices';
import { PRACTICE_WORDS, stageStatus, stepParts } from '../utils/readinessPlan';
import { asLine, asName, countWords, FactRows } from './FactRows';
import { TaskFlag } from './StatusKey';

/** The three time scales by their length (Q8, 4 Dec 2026): the internal pace keys stay as they are. */
export interface ScaleInfo { name: string; word: string; length: string; sentence: string; bar: { stage: PlanStage; months: string | null }[] }
const SCALES: Record<number, ScaleInfo> = {
  6: { name: 'Short term', word: 'short-term', length: 'about 6 months', sentence: 'Set things up: written rules, a named office, a first version.',
    bar: [{ stage: 'F', months: 'months 1 to 6' }, { stage: 'A', months: null }, { stage: 'O', months: null }] },
  12: { name: 'Medium term', word: 'medium-term', length: 'about 12 months', sentence: 'Set things up, then put them to regular use.',
    bar: [{ stage: 'F', months: 'months 1 to 4' }, { stage: 'A', months: 'months 5 to 12' }, { stage: 'O', months: null }] },
  18: { name: 'Long term', word: 'long-term', length: 'about 18 months', sentence: 'Set things up, put them to use, then review the results.',
    bar: [{ stage: 'F', months: 'months 1 to 4' }, { stage: 'A', months: 'months 5 to 10' }, { stage: 'O', months: 'months 11 to 18' }] },
};
export function scaleOf(months: number, fallback = ''): ScaleInfo {
  return SCALES[months] || { name: fallback || `${months} months`, word: fallback || `${months}-month`, length: `about ${months} months`, sentence: '', bar: [] };
}
/** The first time scale that takes a level in: Foundations short, In practice medium, Results long. */
export const LEVEL_PLAN: Record<PlanStage, string> = { F: 'Short-term plan', A: 'Medium-term plan', O: 'Long-term plan' };

/** "Months 1 to 6 · setting things up" */
export const monthsWords = (from: number, to: number) => (from === to ? `Month ${from}` : `Months ${from} to ${to}`);

/** The level names, glosses and the three-part bar of a time scale card (3.4). */
export function ScaleBar({ info }: { info: ScaleInfo }) {
  if (!info.bar.length) return null;
  return (
    <div className="scale-bar" aria-label="Levels in this time scale">
      {info.bar.map((b) => {
        const level = LEVELS.find((l) => l.key === b.stage);
        return (
          <div key={b.stage} className={`seg${b.months ? ' on' : ''}`}>
            <i aria-hidden="true" />
            <small><b>{level?.name}</b>{b.months || 'not included'}</small>
          </div>
        );
      })}
    </div>
  );
}

/** One mark per requirement, in the rubric's order. */
const Marks = ({ statuses }: { statuses: string[] }) => (
  <span className="lvl-marks" aria-hidden="true">{statuses.map((s, i) => <span key={i} className={`mark ${s === 'shown' ? 'shown' : s === 'partly' ? 'partly' : 'not_shown'}`} />)}</span>
);

/** One level of one indicator: the marks, "1 of 2 in place", and "1 partly in place" where it applies (3.6). */
function LevelCell({ statuses, fallback }: { statuses?: string[]; fallback: 'evidenced' | 'partly' | 'not_evidenced' | undefined }) {
  if (!statuses?.length) {
    const s = stageStatus(fallback as never);
    return <><span className={`mark ${s}`} aria-hidden="true" />{PRACTICE_WORDS[s]}</>;
  }
  const partly = statuses.filter((s) => s === 'partly').length;
  return (
    <>
      <Marks statuses={statuses} /><span>{levelCount(statuses).split(' · ')[0]}</span>
      {partly > 0 && <small className="lvl-partly">{partly} partly in place</small>}
    </>
  );
}

/**
 * Where each of a pillar's indicators stands (Plan-7; spec 3.6 and 5.2): a mark and a count for each level, never a
 * result word for two requirements, and under each level which plan works on it. One markup: a table on a wide
 * screen, each indicator stacked with its three levels on a phone (no sideways scroll).
 * inPlan: the levels the time scale on show works on; planWord: "short-term".
 */
export function DimensionStandings({ dimensions, counts, inPlan, planWord }: {
  dimensions: DimensionStanding[]; counts?: Map<string, Record<string, string[]>>; inPlan?: PlanStage[]; planWord?: string;
}) {
  const on = new Set(inPlan || []);
  const which = inPlan?.length ? (inPlan.length === 3 ? 'all three' : inPlan.length === 2 ? 'the first two levels' : 'the first level') : '';
  return (
    <div className="plan-standing">
      <h4>Where this pillar stands</h4>
      <p className="muted plan-standing-note">Each of this pillar's {dimensions.length === 4 ? 'four ' : ''}indicators is assessed at three
        levels, with two requirements at each. A mark shows each requirement's result.
        {which && planWord ? ` The ${planWord} plan works on ${which}.` : ' The plan starts with the earliest level not yet in place.'}</p>
      {/* On a phone the levels are said once, above the stacked indicators (5.2). */}
      <div className="standing-key">
        {LEVELS.map((l) => <p key={l.key}><b>{l.name}:</b> {l.gloss}.{on.has(l.key) ? ' In this plan.' : ''}</p>)}
      </div>
      <div className="standing-grid" role="table" aria-label="Where this pillar stands">
        <div className="sg-row sg-head" role="row">
          <span role="columnheader"><span className="sr-only">Indicator</span></span>
          {LEVELS.map((l) => (
            <span key={l.key} role="columnheader" className={on.has(l.key) ? 'in-plan' : ''}>
              <strong>{l.name}</strong><small>{l.gloss}</small>
              {inPlan && <em>{on.has(l.key) ? 'In this plan' : LEVEL_PLAN[l.key]}</em>}
            </span>
          ))}
        </div>
        {dimensions.map((d) => (
          <div key={d.code} className="sg-row" role="row">
            <strong role="rowheader">{d.code.replace(/^AIQIF-C/, '')} {d.name}</strong>
            {LEVELS.map((l) => (
              <span key={l.key} role="cell" className={`sg-cell${on.has(l.key) ? ' in-plan' : ''}`}>
                <span className="sg-level">{l.name}</span>
                <span className="sg-val"><LevelCell statuses={counts?.get(d.code)?.[l.key]} fallback={d.stages[l.key]} /></span>
              </span>
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}

/** A task's suggested implementation: closed by default, open when the task was reached by a link (3.8). */
export function SuggestedSteps({ steps, spending, open = false, chip = true }: { steps: PlanStep[]; spending: boolean; open?: boolean; chip?: boolean }) {
  return (
    <details className="plan-steps" open={open}>
      <summary>
        How to do it: {countWords(steps.length, 'suggested step')}
        {spending && chip && <span className="plan-chip">May need spending approval</span>}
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

/** "Now: partly in place" for a requirement's present result. */
const nowWord = (s: string) => (s === 'shown' ? PRACTICE_WORDS.shown : s === 'partly' ? PRACTICE_WORDS.partly
  : s === 'unknown' ? PRACTICE_WORDS.unknown : PRACTICE_WORDS.not_shown).toLowerCase();

export interface TaskCardData {
  /** The task's address on Your plan ("2-1": pillar 2, task 1). */
  anchor: string;
  number: number;
  title: string;
  recommended?: boolean;
  checkFirst?: string;
  spending?: boolean;
  /** A task with no steps keeps its brief. */
  brief?: string;
  builds_on?: string;
  lead?: string;
  scope?: string;
  /** The tasks it comes after, as links where they are found. */
  after?: ReactNode;
  done: { id: string; text: string; status?: string }[];
  steps: PlanStep[];
}

/** The task card (3.7): the chips, "1. Title" with its number inside the title, labelled rows in one order, each
 * "Done when" line with its present result under it, then how to do it. Your plan and Goals and tasks both use it. */
export function TaskCard({ t, focus = false, rowsOnly = false }: { t: TaskCardData; focus?: boolean; rowsOnly?: boolean }) {
  const ref = useRef<HTMLLIElement>(null);
  useEffect(() => { if (focus) ref.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }); }, [focus]);
  const rows = (
    <FactRows rows={[
      { label: 'Builds on', text: asName(t.builds_on) },
      { label: 'Suggested lead', text: asName(t.lead) },
      // "Start with" for what was "Suggested size" (Plan-8).
      { label: 'Start with', text: asName(t.scope) },
      { label: 'Comes after', text: t.after || '' },
      { label: 'Done when', text: t.done.length ? (
        <ul className="done-list done-now">{t.done.map((d) => (
          <li key={d.id}><span>{asLine(d.text)}</span>
            {d.status && <small className={`now ${d.status}`}><span className={`mark ${d.status === 'shown' ? 'shown' : d.status === 'partly' ? 'partly' : 'not_shown'}`} aria-hidden="true" />Now: {nowWord(d.status)}</small>}</li>
        ))}</ul>) : '' },
    ]} />
  );
  if (rowsOnly) return rows;
  return (
    <li ref={ref} id={`task-${t.anchor}`} className={`plan-task task-card${focus ? ' focused' : ''}`}>
      {(t.recommended || t.checkFirst || t.spending) && (
        <div className="plan-chips">
          {t.recommended && <TaskFlag kind="start" />}
          {t.checkFirst && <TaskFlag kind="check" />}
          {t.spending && <span className="plan-chip">May need spending approval</span>}
        </div>
      )}
      <strong className="task-title">{t.number}. {asLine(t.title)}</strong>
      {t.checkFirst && <p className="plan-check-why">{t.checkFirst}</p>}
      {t.brief && !t.steps.length && <p>{t.brief}</p>}
      {rows}
      {t.steps.length > 0 && <SuggestedSteps steps={t.steps} spending={!!t.spending} open={focus} chip={false} />}
    </li>
  );
}

/** "Task 1 and task 2", each a link to that task; a task in another pillar is named with its pillar (3.7). */
export function AfterLinks({ items }: { items: { text: string; to?: string }[] }) {
  if (!items.length) return null;
  return (
    <>{items.map((x, i) => (
      <span key={i}>{i > 0 && (i === items.length - 1 ? ' and ' : ', ')}{x.to ? <Link to={x.to}>{x.text}</Link> : x.text}</span>
    ))}</>
  );
}
