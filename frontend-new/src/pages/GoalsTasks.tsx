import { useState } from 'react';
import { RequireSprint } from '../components/RequireSprint';
import { ActionDialog, Empty, ErrorState, Loading, Notice, PageHeading, PageLink, Pill } from '../components/ui';
import { useAccess } from '../hooks/useAccess';
import { useCycle } from '../hooks/useCycle';
import { Link } from 'react-router-dom';
import { pathOf } from '../navigation';
import { aimText } from '../workspace/PacePage';
import { AfterLinks, monthsWords, scaleOf, TaskCard } from '../workspace/PlanParts';
import { countWords } from '../workspace/FactRows';
import { asLine, asName } from '../workspace/FactRows';
import { TaskFlag } from '../workspace/StatusKey';
import { useResource } from '../hooks/useResource';
import {
  addTask, getPlan, getReadinessPlan, refreshReadinessPlan, updateInitiative, updateTask,
} from '../services/assessments';
import type { ImprovementPlan, PlanInitiative, PlanStatus, ReadinessGoal, ReadinessPlan, ReadinessTask, Sprint } from '../types/api';
import { errorMessage } from '../utils/errors';
import { date, initials } from '../utils/format';
import { phaseWords, PLAN_STATUSES, stageName, whoLeads } from '../utils/readinessPlan';

export function GoalsTasks() {
  return <RequireSprint>{(sprint) => <GoalsBody sprint={sprint} />}</RequireSprint>;
}

type Msg = { tone: 'success' | 'error'; text: string } | null;
type Editing = { kind: 'goal'; goal: ReadinessGoal } | { kind: 'task'; task: ReadinessTask } | { kind: 'add'; goal: ReadinessGoal } | null;

/**
 * Goals and tasks (2 Dec 2026): the college's working plan, made from the transformation plan written for its
 * published result (backend apps/assessments/readiness_plan.py; capability/transformation_plan.py). One goal per
 * pillar; its tasks are the plan's tasks, dated by the chosen pace, with the work a longer pace would take in under
 * "Later". A practice counts as evidenced only when a newer published result finds its record: completing tasks
 * never changes the score.
 */
/** "AI Leadership and Investment", not "Pillar 1: AI Leadership and Investment" beside its numeral (spec 4). */
const upper = (x: string) => (x ? x[0].toUpperCase() + x.slice(1) : x);
const pillarTitle = (title: string) => title.replace(/^(Pillar|Area) \d+\s*[:·-]\s*/, '');
const laterWords = (word: string) => (word === 'short-term' ? 'the medium-term and long-term plans' : word === 'medium-term' ? 'the long-term plan' : 'a longer time scale');

/** A pillar's dated tasks by phase, in plan order (finished tasks keep their place and number). */
function phasesOf(tasks: ReadinessTask[]) {
  const out: { key: string; name: string; months: [number, number] | null; tasks: ReadinessTask[] }[] = [];
  for (const t of tasks) {
    const key = t.phase || 'own';
    let g = out.find((x) => x.key === key);
    if (!g) { g = { key, name: t.phase || 'Your own tasks', months: null, tasks: [] }; out.push(g); }
    g.tasks.push(t);
  }
  return out;
}

/** "Task 1 and task 2" in the same pillar, each linking to the task on Your plan. */
function goalAfter(after: string[], dated: ReadinessTask[], pillar: number) {
  const norm = (x: string) => x.replace(/\.$/, '').trim().toLowerCase();
  return after.map((text, i) => {
    const j = dated.findIndex((t) => norm(t.title) === norm(text));
    const label = j >= 0 ? `task ${j + 1}` : text.replace(/\.$/, '');
    return { text: i === 0 ? label[0].toUpperCase() + label.slice(1) : label, to: j >= 0 ? `${pathOf('plan')}?task=${pillar}-${j + 1}` : undefined };
  });
}

function GoalsBody({ sprint }: { sprint: Sprint }) {
  const plan = useResource<ReadinessPlan>(() => getReadinessPlan(sprint.id), `readiness-plan:${sprint.id}`);
  const [open, setOpen] = useState<string | null>(null);
  const [detail, setDetail] = useState<string | null>(null);
  const [editing, setEditing] = useState<Editing>(null);
  const [msg, setMsg] = useState<Msg>(null);
  const [busy, setBusy] = useState(false);

  if (plan.loading) return <Loading label="Loading goals and tasks…" />;
  if (plan.error) return <ErrorState error={plan.error} onRetry={() => void plan.refetch()} />;
  const data = plan.data!;

  if (!data.has_plan) {
    return (
      <>
        <PageHeading page="goals" />
        <Empty title={data.reason === 'not_written' ? 'Plan pending' : data.reason === 'not_chosen' ? 'Choose a time scale first' : 'Your goals appear once your result is published'}
          action={data.reason === 'not_published' ? undefined : <PageLink to="plan">Open your plan</PageLink>}>
          {data.reason === 'not_written'
            ? (data.staff ? 'Open Your plan to prepare the plan for this result.' : 'InGage needs to prepare your plan before you can choose a time scale.')
            : data.reason === 'not_chosen'
            ? 'Your goals are made from your transformation plan. Look at the three time scales under Your plan, then choose one. The choice decides which tasks are in your plan and stays fixed until the next assessment.'
            : data.reason === 'unreadable'
              ? 'The published result could not be read. InGage staff have been shown this message too.'
              : data.staff
                ? 'The plan is made from the published result. Publish a result under Assessment, Run and publish.'
                : 'Your goals are made from your published result: one for each area, with tasks you can assign and track.'}
        </Empty>
        {data.staff && <BenchmarkGoals sprint={sprint} />}
      </>
    );
  }

  const save = async (fn: () => Promise<unknown>, ok: string) => {
    setMsg(null);
    setBusy(true);
    try { await fn(); await plan.refetch(); setMsg({ tone: 'success', text: ok }); } catch (e) { setMsg({ tone: 'error', text: errorMessage(e) }); }
    finally { setBusy(false); }
  };
  const s = data.summary;
  // The earliest due date among tasks not done, and how many fall due that day.
  const openTasks = data.goals.flatMap((g) => g.tasks).filter((t) => t.due_date && t.status !== 'complete' && !t.later);
  const due = openTasks.map((t) => t.due_date as string).sort()[0];
  const dueThen = openTasks.filter((t) => t.due_date === due);
  const anyDated = data.goals.some((g) => g.tasks.some((t) => !!t.due_date));
  const next = due ? { due, count: dueThen.length, pillars: new Set(data.goals.filter((g) => g.tasks.some((t) => dueThen.includes(t))).map((g) => g.id)).size } : null;
  const pace = data.paces.find((p) => p.name === data.pace);
  // "Months 1 to 6" for a phase, from the chosen pace's own schedule.
  const phaseMonths = (name: string) => { const ph = pace?.phases.find((x) => x.name === name); return ph ? monthsWords(ph.from, ph.to) : ''; };
  const scale = scaleOf(pace ? Math.max(...pace.phases.map((p) => p.to)) : 0, pace?.duration || String(data.pace));

  return (
    <>
      <PageHeading page="goals" />
      {msg && <Notice tone={msg.tone} onClose={() => setMsg(null)}>{msg.text}</Notice>}
      {/* The records rule once, as a sentence (Plan-14; spec 4). */}
      <p className="muted goals-rule">Marking a task done does not change the score. Keep each task's record: the records are what the next assessment reads.</p>
      {data.newer_result && data.measured_against && (
        <Notice tone="info">
          These goals were made from an earlier result. Progress is measured against your newest published
          {' '}{stageName(data.measured_against.stage)}, from {date(data.measured_against.published_at)}.
          {data.staff && (
            <> {' '}<button className="text-btn" disabled={busy}
              onClick={() => void save(async () => {
                const r = await refreshReadinessPlan(sprint.id);
                const a = r.data.has_plan ? r.data.added : undefined;
                if (a && !a.goals && !a.tasks) throw new Error('The newest result asks for nothing the plan lacks.');
              }, 'Added what the newest result asks for.')}>Add anything new from that result</button></>
          )}
        </Notice>
      )}


      {/* The time scale and tasks done (spec 4). No due dates are set for the college (4 Dec 2026): Overdue and Next
          due appear only once someone gives a task a date. */}
      <div className="goals-strip">
        <div className="gs-scale"><small>Your time scale</small><strong>{scale.name}, {scale.length}</strong>
          <span>Chosen on {date(data.chosen_at || data.starts_on)}{data.chosen_by ? ` by ${data.chosen_by}` : ''}. Tasks have no due dates unless you set one.</span></div>
        <div><small>Tasks done</small><strong>{s.tasks_done} of {s.tasks}</strong></div>
        {next && <div><small>Overdue</small><strong>{s.tasks_overdue}</strong></div>}
        {next && <div><small>Next due</small><strong>{date(next.due)}</strong>
          <span>{`${next.count} task${next.count === 1 ? '' : 's'}${next.pillars > 1 ? `, in ${next.pillars} areas` : ''}`}</span></div>}
      </div>

      {data.goals.length === 0 ? (
        <Empty title="Every requirement is in place" action={<PageLink to="plan">See your plan</PageLink>}>
          Your published result shows every requirement in every area.
        </Empty>
      ) : (
        <div className="goals-list">
          <div className="goals-head" aria-hidden="true"><span>Area</span><span>Lead</span><span>{anyDated ? 'Next due' : ''}</span></div>
          {data.goals.map((g) => {
            const dated = g.tasks.filter((t) => !t.later);
            const later = g.tasks.filter((t) => t.later);
            const done = dated.filter((t) => t.status === 'complete').length;
            const nextDue = dated.filter((t) => t.due_date && t.status !== 'complete').map((t) => t.due_date as string).sort()[0];
            const total = (g.dimensions || []).reduce((n, d) => n + d.practices, 0);
            const inPlace = (g.dimensions || []).reduce((n, d) => n + d.evidenced, 0);
            const isOpen = open === g.id;
            return (
              <article key={g.id} className={`goal-row${isOpen ? ' open' : ''}`}>
                <button className="goal-row-head" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : g.id)}>
                  <b className="plan-pillar-number">{g.number}</b>
                  <span className="gr-name"><strong>{pillarTitle(g.title)}</strong>
                    <small>{dated.length ? `${done} of ${dated.length} task${dated.length === 1 ? '' : 's'} done`
                      : `No tasks in your ${scale.word} plan.${later.length ? ` This area's ${later.length} task${later.length === 1 ? '' : 's'} come${later.length === 1 ? 's' : ''} later.` : ''}`}</small></span>
                  <span className="gr-lead">{g.owner || <em>No one named yet</em>}</span>
                  <span className={`gr-due${g.overdue ? ' text-danger' : ''}`}>{nextDue ? date(nextDue) : anyDated ? '—' : ''}</span>
                </button>
                {isOpen && (
                  <div className="goal-body">
                    {total > 0 && <p className="muted">At the last assessment, {inPlace} of this area's {total} requirements {inPlace === 1 ? 'was' : 'were'} in place.</p>}
                    {data.editable && (
                      <button className="text-btn" onClick={() => setEditing({ kind: 'goal', goal: g })}>Name who leads this area</button>
                    )}
                    {phasesOf(dated).map((ph) => (
                      <section key={ph.key} className="plan-phase">
                        {ph.name && <h4>{phaseMonths(ph.name) ? `${phaseMonths(ph.name)} · ${phaseWords(ph.name).toLowerCase()}` : phaseWords(ph.name)}</h4>}
                        {g.aims.filter((a) => a.phase === ph.name).map((a) => <p key={a.stage} className="plan-aim">By the end: {aimText(a.text)}</p>)}
                        <ol className="goal-tasks">
                          {ph.tasks.map((t) => {
                            const n = dated.indexOf(t) + 1;
                            const lead = whoLeads(t);
                            const shown = detail === t.id;
                            return (
                              <li key={t.id} className="goal-task">
                                <div className="gt-title">
                                  <strong>{n}. {asLine(t.title)}</strong>
                                  <span className="gt-controls">
                                    {data.editable ? (
                                      <select aria-label={`Status of ${t.title}`} value={t.status} disabled={busy}
                                        onChange={(e) => void save(() => updateTask(t.id, { status: e.target.value as PlanStatus }), 'Task updated.')}>
                                        {PLAN_STATUSES.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                                      </select>
                                    ) : <Pill status={t.status} label={t.status_label} />}
                                    {data.editable && <button className="text-btn" onClick={() => setEditing({ kind: 'task', task: t })}>Edit</button>}
                                  </span>
                                </div>
                                <div className="gt-meta">
                                  {t.recommended && <TaskFlag kind="start" />}
                                  {t.kind === 'check_first' && <TaskFlag kind="check" />}
                                  <span><small>Lead</small> {t.owner ? t.owner : <em>No one named yet{lead.name ? ` (suggested: ${asName(lead.name)})` : ''}</em>}</span>
                                  {t.due_date && <span><small>Due</small> {`${date(t.due_date)}${t.overdue ? ' (overdue)' : ''}`}</span>}
                                </div>
                                <button className="text-btn gt-more" aria-expanded={shown} onClick={() => setDetail(shown ? null : t.id)}>
                                  {shown ? 'Hide the detail' : 'Done when, and how to do it'}</button>
                                {shown && (
                                  <div className="gt-detail">
                                    <TaskCard rowsOnly t={{
                                      anchor: `${g.number}-${n}`, number: n, title: t.title, builds_on: t.builds_on, scope: t.scope,
                                      after: t.after?.length ? <AfterLinks items={goalAfter(t.after, dated, g.number)} /> : undefined,
                                      done: t.completes.length
                                        ? t.completes.map((c) => ({ id: c.id, text: t.written ? c.done_when : '', status: g.practices.find((p) => p.id === c.id)?.status }))
                                        : t.evidence_due ? [{ id: t.id, text: t.evidence_due }] : [],
                                      steps: [],
                                    }} />
                                    {t.steps.length > 0 && (
                                      <p className="gt-howto"><small>How to do it</small> {upper(countWords(t.steps.length, 'suggested step'))}, each with a record to keep.{' '}
                                        <Link to={`${pathOf('plan')}?task=${g.number}-${n}`}>Open them</Link></p>
                                    )}
                                  </div>
                                )}
                              </li>
                            );
                          })}
                        </ol>
                      </section>
                    ))}
                    {data.editable && <button className="secondary-button" onClick={() => setEditing({ kind: 'add', goal: g })}>Add a task</button>}
                    {later.length > 0 && (
                      // "Later" closed, titles only (spec 4): no status menus, no "Due: no date yet" on each.
                      <details className="goal-later">
                        <summary><strong>Later: {later.length} more task{later.length === 1 ? '' : 's'}</strong> in {laterWords(scale.word)}. They have no dates.</summary>
                        {(['A', 'O'] as const).map((st) => {
                          const ts = later.filter((t) => t.stage === st);
                          return ts.length ? <div key={st}><h5>{st === 'A' ? 'Medium term' : 'Long term'}</h5><ul>{ts.map((t) => <li key={t.id}>{asLine(t.title)}</li>)}</ul></div> : null;
                        })}
                        {later.some((t) => t.stage !== 'A' && t.stage !== 'O') && <ul>{later.filter((t) => t.stage !== 'A' && t.stage !== 'O').map((t) => <li key={t.id}>{asLine(t.title)}</li>)}</ul>}
                      </details>
                    )}
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}

      {editing?.kind === 'goal' && (
        <ActionDialog
          title={editing.goal.title}
          description="Name the person who is responsible for this area's work."
          fields={[{ name: 'owner', label: 'Responsible', initial: editing.goal.owner },
            { name: 'target_date', label: 'Due date', type: 'date', initial: editing.goal.target_date || '' }]}
          confirmLabel="Save"
          onSubmit={async (v) => {
            await updateInitiative(editing.goal.id, { owner: v.owner, target_date: v.target_date || null });
            await plan.refetch();
            setMsg({ tone: 'success', text: 'Area updated.' });
          }}
          onClose={() => setEditing(null)}
        />
      )}
      {editing?.kind === 'task' && (
        <ActionDialog
          title={editing.task.title}
          description={editing.task.suggested_lead ? `Suggested lead: ${editing.task.suggested_lead}. Name the person who is responsible.` : undefined}
          fields={[{ name: 'owner', label: 'Responsible', initial: editing.task.owner },
            { name: 'due_date', label: 'Due date', type: 'date', initial: editing.task.due_date || '' }]}
          confirmLabel="Save"
          onSubmit={async (v) => {
            await updateTask(editing.task.id, { owner: v.owner, due_date: v.due_date || null });
            await plan.refetch();
            setMsg({ tone: 'success', text: 'Task updated.' });
          }}
          onClose={() => setEditing(null)}
        />
      )}
      {editing?.kind === 'add' && (
        <ActionDialog
          title={`Add a task to ${editing.goal.title}`}
          fields={[{ name: 'title', label: 'Task', required: true }, { name: 'owner', label: 'Responsible' },
            { name: 'due_date', label: 'Due date', type: 'date', initial: editing.goal.target_date || '' }]}
          confirmLabel="Add task"
          onSubmit={async (v) => {
            await addTask(editing.goal.id, { title: v.title, owner: v.owner || undefined, due_date: v.due_date || undefined });
            await plan.refetch();
            setOpen(editing.goal.id);
            setMsg({ tone: 'success', text: 'Task added.' });
          }}
          onClose={() => setEditing(null)}
        />
      )}

      {data.staff && <BenchmarkGoals sprint={sprint} />}
    </>
  );
}

/**
 * InGage staff: the benchmark improvement plan (apps/assessments/plan.py), made from a finalized benchmark
 * assessment cycle. Separate from the college's readiness goals above; shown only when such a plan exists.
 */
function BenchmarkGoals({ sprint }: { sprint: Sprint }) {
  const { can, role } = useAccess();
  const { cycleId } = useCycle(sprint.institution_id);
  const plan = useResource<ImprovementPlan>(() => getPlan(cycleId), `plan:${cycleId}`, !!cycleId);
  const [open, setOpen] = useState<string | null>(null);
  const [adding, setAdding] = useState<PlanInitiative | null>(null);
  const [msg, setMsg] = useState<Msg>(null);
  const editable = can('facts.review') && !!role;

  if (!cycleId || plan.loading || plan.error || !plan.data?.has_plan) return null;
  const items = plan.data.gaps.flatMap((g) => g.initiatives.map((i) => ({ gap: g, i })));
  if (items.length === 0) return null;

  const save = async (fn: () => Promise<unknown>, ok: string) => {
    setMsg(null);
    try { await fn(); await plan.refetch(); setMsg({ tone: 'success', text: ok }); } catch (e) { setMsg({ tone: 'error', text: errorMessage(e) }); }
  };

  return (
    <>
      <div className="spacer" />
      <div className="section-head"><div><h2>Benchmark improvement plan</h2>
        <p>InGage staff only. From the finalized benchmark assessment cycle; separate from the goals above.</p></div></div>
      {msg && <Notice tone={msg.tone} onClose={() => setMsg(null)}>{msg.text}</Notice>}
      <div className="action-list">
        {items.map(({ gap, i }, idx) => (
          <article key={i.id} className="action-row-wrap">
            <div className="action-row">
              <span>{idx + 1}</span>
              <button className="action-title" aria-expanded={open === i.id} onClick={() => setOpen(open === i.id ? null : i.id)}>
                <strong>{i.title}</strong>
                <small>{gap.benchmark_code} · evidence that closes it: {i.expected_evidence || gap.closing_evidence_title || 'to be defined'}</small>
              </button>
              <span className="owner"><i>{initials(i.owner || '?')}</i>{i.owner || 'Unassigned'}</span>
              <span className="due">Due {date(i.target_date)}</span>
              {editable ? (
                <select aria-label={`Status of ${i.title}`} value={i.status} onChange={(e) => void save(() => updateInitiative(i.id, { status: e.target.value as PlanStatus }), 'Initiative updated.')}>
                  {PLAN_STATUSES.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                </select>
              ) : <Pill status={i.status} label={i.status_label} />}
            </div>
            {open === i.id && (
              <div className="task-list">
                {i.tasks.length === 0 && <p className="muted">No tasks yet.</p>}
                {i.tasks.map((t) => (
                  <div key={t.id} className="task-row">
                    <span><b>{t.title}</b><small className="cell-sub">Responsible {t.owner || '—'} · due {date(t.due_date)}{t.evidence_due && ` · evidence: ${t.evidence_due}`}</small></span>
                    {editable ? (
                      <select aria-label={`Status of ${t.title}`} value={t.status} onChange={(e) => void save(() => updateTask(t.id, { status: e.target.value as PlanStatus }), 'Task updated.')}>
                        {PLAN_STATUSES.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                      </select>
                    ) : <Pill status={t.status} label={t.status_label} />}
                  </div>
                ))}
                {editable && <button className="secondary-button" onClick={() => setAdding(i)}>Add task</button>}
              </div>
            )}
          </article>
        ))}
      </div>
      {adding && (
        <ActionDialog
          title={`Add task to "${adding.title}"`}
          fields={[{ name: 'title', label: 'Action', required: true }, { name: 'owner', label: 'Responsible' }, { name: 'due_date', label: 'Due date', type: 'date' }]}
          confirmLabel="Add task"
          onSubmit={async (v) => {
            await addTask(adding.id, { title: v.title, owner: v.owner || undefined, due_date: v.due_date || undefined });
            await plan.refetch();
            setOpen(adding.id);
            setMsg({ tone: 'success', text: 'Task added.' });
          }}
          onClose={() => setAdding(null)}
        />
      )}
    </>
  );
}
