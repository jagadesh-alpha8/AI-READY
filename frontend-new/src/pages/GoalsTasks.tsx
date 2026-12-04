import { useState } from 'react';
import { RequireSprint } from '../components/RequireSprint';
import { ActionDialog, Empty, ErrorState, Loading, Notice, PageHeading, PageLink, Pill, Stat } from '../components/ui';
import { useAccess } from '../hooks/useAccess';
import { useCycle } from '../hooks/useCycle';
import { aimText, DimensionStandings, SuggestedSteps } from '../workspace/PacePage';
import { asLine, asName, FactRows } from '../workspace/FactRows';
import { StatusWord, TaskFlag } from '../workspace/StatusKey';
import { useResource } from '../hooks/useResource';
import {
  addTask, getPlan, getReadinessPlan, refreshReadinessPlan, updateInitiative, updateTask,
} from '../services/assessments';
import type { ImprovementPlan, PlanInitiative, PlanStatus, ReadinessGoal, ReadinessPlan, ReadinessTask, Sprint } from '../types/api';
import { errorMessage } from '../utils/errors';
import { date, initials } from '../utils/format';
import { afterLine, monthsLabel, phaseWords, PLAN_STATUSES, stageName, tasksByPhase, tasksLine, whoLeads } from '../utils/readinessPlan';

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
function GoalsBody({ sprint }: { sprint: Sprint }) {
  const plan = useResource<ReadinessPlan>(() => getReadinessPlan(sprint.id), `readiness-plan:${sprint.id}`);
  const [open, setOpen] = useState<string | null>(null);
  const [showPractices, setShowPractices] = useState<string | null>(null);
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
        <Empty title={data.reason === 'not_written' || data.reason === 'not_chosen' ? 'Choose a time scale first' : 'Your goals appear once your result is published'}
          action={data.reason === 'not_published' ? undefined : <PageLink to="plan">Choose a time scale</PageLink>}>
          {data.reason === 'not_written' || data.reason === 'not_chosen'
            ? 'Your goals are made from your transformation plan. Look at the three time scales under Choose a time scale, then choose one. The choice decides which tasks are in your plan and stays fixed until the next assessment.'
            : data.reason === 'unreadable'
              ? 'The published result could not be read. InGage staff have been shown this message too.'
              : data.staff
                ? 'The plan is made from the published result. Publish a result under Assessment, Run and publish.'
                : 'Your goals are made from your published result: one for each pillar, with tasks you can assign and track.'}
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
  const next = due ? { due, count: openTasks.filter((t) => t.due_date === due).length } : null;
  const pace = data.paces.find((p) => p.name === data.pace);

  return (
    <>
      <PageHeading page="goals" />
      {msg && <Notice tone={msg.tone} onClose={() => setMsg(null)}>{msg.text}</Notice>}
      <Notice tone="info">
        Completing a task does not change your score. A requirement counts as in place when a new assessment finds its
        record in your documents and that result is published.
      </Notice>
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

      <div className="section-head">
        <div>
          <p className="muted" style={{ margin: 0 }}>
            Made from your {stageName(data.source.stage)}. The plan: <strong>{pace?.duration || data.pace}</strong>,
            chosen on {date(data.chosen_at || data.starts_on)}{data.chosen_by ? ` by ${data.chosen_by}` : ''}{pace ? `: ${pace.phases.map((p) => `${monthsLabel(p.from, p.to)}, ${phaseWords(p.name).toLowerCase()}`).join('; ')}` : ''}.
            Tasks have no due dates unless you set one.
            The time scale stays fixed until the next assessment.
          </p>
        </div>
      </div>

      <div className="stat-grid">
        {/* Three counts, each with one meaning (3 Dec 2026): tasks out of the plan's tasks; no practice totals here,
            which counted open practices only and read as "0 of 179" beside a result with 37 in place. */}
        <Stat label="Tasks done" value={`${s.tasks_done} of ${s.tasks}`} note="Mark a task done when its record exists" />
        {/* No due dates are set for the college (4 Dec 2026): these show only once someone gives a task a date. */}
        {next && <Stat label="Overdue" value={s.tasks_overdue} note="Past their due date and not done" />}
        {next && <Stat label="Next due" value={date(next.due)} note={`${next.count} task${next.count === 1 ? '' : 's'} due that day`} />}
      </div>

      {data.goals.length === 0 ? (
        <Empty title="Every requirement is in place" action={<PageLink to="actions">See your steps</PageLink>}>
          Your published result shows every requirement in every pillar.
        </Empty>
      ) : (
        <div className="action-list">
          {data.goals.map((g) => {
            const inPace = g.tasks.filter((t) => !t.later).length;
            return (
              <article key={g.id} className="action-row-wrap">
                <div className="action-row">
                  <span title={`Pillar ${g.number}`}>{g.number}</span>
                  <button className="action-title" aria-expanded={open === g.id} onClick={() => setOpen(open === g.id ? null : g.id)}>
                    <strong>{g.title}</strong>
                    <small>{tasksLine(g, inPace)}</small>
                  </button>
                  <span className="owner" title="Responsible">
                    <i>{g.owner ? initials(g.owner) : '?'}</i>{g.owner || <em>No one named yet</em>}
                  </span>
                  <span className={`due ${g.overdue ? 'text-danger' : ''}`}>{g.target_date ? `Due ${date(g.target_date)}` : g.tasks.length > 0 && g.tasks.every((t) => t.later) ? 'Later' : ''}</span>
                  {data.editable ? (
                    <select aria-label={`Status of pillar ${g.number}`} value={g.status} disabled={busy}
                      onChange={(e) => void save(() => updateInitiative(g.id, { status: e.target.value as PlanStatus }), 'Pillar updated.')}>
                      {PLAN_STATUSES.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                    </select>
                  ) : <Pill status={g.status} label={g.status_label} />}
                </div>
                {open === g.id && (
                  <div className="task-list">
                    {g.aims.length > 0 && (
                      <ul className="goal-aims">
                        {g.aims.map((a) => <li key={a.stage}><span className="muted">By the end of {a.phase.toLowerCase()}:</span> {aimText(a.text)}</li>)}
                      </ul>
                    )}
                    {data.editable && (
                      <button className="text-btn" onClick={() => setEditing({ kind: 'goal', goal: g })}>
                        Name who is responsible for this pillar, or change its due date
                      </button>
                    )}
                    {g.dimensions && g.dimensions.length > 0 && <DimensionStandings dimensions={g.dimensions} />}
                    {tasksByPhase(g.tasks).map((group) => (
                      <section key={group.key}>
                        <strong style={{ display: 'block', marginTop: 10 }}>{phaseWords(group.title)}</strong>
                        {group.tasks.map((t) => {
                          const lead = whoLeads(t);
                          return (
                            <div key={t.id} className="task-row">
                              <span>
                                {(t.recommended || t.kind === 'check_first') && (
                                  <span className="plan-task-head">
                                    {t.recommended && <TaskFlag kind="start" />}
                                    {t.kind === 'check_first' && <TaskFlag kind="check" />}
                                  </span>
                                )}
                                <b style={{ display: 'block' }}>{t.title}</b>
                                {t.detail && t.steps.length === 0 && <small className="cell-sub">{t.detail}</small>}
                                <FactRows rows={[
                                  t.owner ? { label: 'Responsible', text: asName(t.owner) } : { label: 'Suggested lead', text: asName(lead.name) },
                                  { label: 'Due', text: t.due_date ? `${date(t.due_date)}${t.overdue ? ' (overdue)' : ''}` : '' },
                                  { label: 'Suggested size', text: asName(t.scope) },
                                  { label: 'Builds on', text: asName(t.builds_on) },
                                  { label: 'Comes after', text: t.after?.length ? asName(afterLine(t.after).replace(/^After: /, '')) : '' },
                                  // A plain task's title is already its practice's standard ("done when" line).
                                  t.completes.length > 0
                                    ? { label: 'Done when', text: t.written ? <ul className="done-list">{t.completes.map((c, i) => <li key={i}><span>{asLine(c.done_when)}</span></li>)}</ul> : '' }
                                    : { label: 'Done when', text: t.evidence_due ? asLine(t.evidence_due) : '' },
                                ]} />
                                {t.steps.length > 0 && <SuggestedSteps steps={t.steps} spending={t.spending} />}
                                {data.editable && <button className="text-btn" onClick={() => setEditing({ kind: 'task', task: t })}>Edit</button>}
                              </span>
                              {data.editable ? (
                                <select aria-label={`Status of ${t.title}`} value={t.status} disabled={busy}
                                  onChange={(e) => void save(() => updateTask(t.id, { status: e.target.value as PlanStatus }), 'Task updated.')}>
                                  {PLAN_STATUSES.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                                </select>
                              ) : <Pill status={t.status} label={t.status_label} />}
                            </div>
                          );
                        })}
                      </section>
                    ))}
                    {data.editable && <button className="secondary-button" onClick={() => setEditing({ kind: 'add', goal: g })}>Add a task</button>}

                    <button className="text-btn" style={{ marginTop: 12 }} aria-expanded={showPractices === g.id}
                      onClick={() => setShowPractices(showPractices === g.id ? null : g.id)}>
                      {showPractices === g.id ? 'Hide' : 'Show'} the {g.practices.length} requirement{g.practices.length === 1 ? '' : 's'} this pillar asks you to show
                    </button>
                    {showPractices === g.id && g.practices.map((p) => (
                      <div key={p.id} className="task-row">
                        <span><b>{p.label}</b><small className="cell-sub">Done when {p.done_when}</small></span>
                        <StatusWord status={p.status} />
                      </div>
                    ))}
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
          description="Name the person who is responsible for this pillar's work."
          fields={[{ name: 'owner', label: 'Responsible', initial: editing.goal.owner },
            { name: 'target_date', label: 'Due date', type: 'date', initial: editing.goal.target_date || '' }]}
          confirmLabel="Save"
          onSubmit={async (v) => {
            await updateInitiative(editing.goal.id, { owner: v.owner, target_date: v.target_date || null });
            await plan.refetch();
            setMsg({ tone: 'success', text: 'Pillar updated.' });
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
