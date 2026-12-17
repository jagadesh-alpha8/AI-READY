import { useRef, useState, type FormEvent, type ReactNode } from 'react';
import { useLocation } from 'react-router-dom';
import { RequireSprint } from '../components/RequireSprint';
import { ActionDialog, Notice, PageHeading, Panel, Stat } from '../components/ui';
import { useSprint } from '../context/SprintContext';
import { useAccess } from '../hooks/useAccess';
import { useResource } from '../hooks/useResource';
import { getNextQuestion, listRuns } from '../services/capability';
import { archiveSprint, deleteSprint, getWorkSummary, updateSprint } from '../services/sprints';
import type { Sprint, WorkSummary } from '../types/api';
import { isActive, previewChoice, shownRun } from '../utils/capability';
import { errorMessage } from '../utils/errors';
import { date } from '../utils/format';
import { JOURNEY, journeyOf, stepState } from '../utils/journeySteps';
import {
  datesError, decisionsBreakdown, durationText, evidenceOwners, journeyPercent, localToday,
  planDates, type AssigneeRow, type Decisions,
} from '../utils/sprintSetup';
import './SprintSetup.css';

/*
 * Assessment setup (audited 16 Dec 2026). The cards and form belong to the selected assessment:
 * the body is remounted when the assessment changes, so nothing loaded or typed for one is shown or saved for another.
 * The timeline and the completion card follow the five-step journey of the rest of the site (utils/journeySteps),
 * not the stored sprint status or completion_percentage, which stay as they are.
 */

export function SprintSetup() {
  // Kept above the per-assessment body: after a delete the page moves on to another assessment, and says so.
  const [deleted, setDeleted] = useState('');
  return (
    <>
      {deleted && <Notice tone="success" onClose={() => setDeleted('')}>{deleted} was deleted.</Notice>}
      <RequireSprint>{(sprint) => <SprintBody key={sprint.id} sprint={sprint} onDeleted={setDeleted} />}</RequireSprint>
    </>
  );
}

/** The work summary with the fields this page reads beyond the shared type (backend apps/facts/work_summary.py). */
type SetupWork = WorkSummary & { decisions?: Decisions; by_assignee?: AssigneeRow[] };

/** The journey as workspace/journey.useJourney works it out, plus whether its data could be loaded: a failed load
 * must not read as "step 2" or 20%. Page-local so the shared hook stays as it is. */
function useSetupJourney(sprint: Sprint) {
  const { staff } = useAccess();
  const { search } = useLocation();
  const runs = useResource(() => listRuns(sprint.id), `setup-runs:${sprint.id}`);
  const list = runs.data?.results || [];
  const shown = shownRun(list, runs.data?.published, staff, staff ? previewChoice(sprint.id, search) : '');
  const final = shown.stage === 'final';
  const stage1 = !!shown.id && !final;
  const questions = useResource(() => getNextQuestion(sprint.id, shown.provisionalId), `setup-q:${shown.provisionalId}`,
    stage1 && !!shown.provisionalId);
  const progress = questions.data?.progress;
  const closed = !!progress?.closed || !!progress?.final_run_id;
  const current = journeyOf(sprint, { shown: !!shown.id, final, making: isActive(list[0] || null) || shown.preparing,
    draft: shown.preview }, closed);
  const waitingQuestions = stage1 && !!shown.provisionalId && !questions.data && !questions.error;
  return {
    current, shown,
    loading: runs.loading || waitingQuestions,
    failed: !!runs.error || (stage1 && !!questions.error),
    retry: () => { void runs.refetch(); if (questions.error) void questions.refetch(); },
  };
}

function Retry({ onClick }: { onClick: () => void }) {
  return <button type="button" className="link-button" onClick={onClick}>Try again</button>;
}

function SprintBody({ sprint, onDeleted }: { sprint: Sprint; onDeleted: (code: string) => void }) {
  const { can } = useAccess();
  const { reload } = useSprint();
  const work = useResource<SetupWork>(() => getWorkSummary(sprint.id), `setup-work:${sprint.id}`);
  const [msg, setMsg] = useState<{ tone: 'success' | 'error'; text: string } | null>(null);
  const [confirm, setConfirm] = useState<'archive' | 'delete' | null>(null);
  const journey = useSetupJourney(sprint);
  const archived = sprint.status === 'archived';

  const plan = planDates(sprint.start_date, sprint.target_completion_date, localToday());
  const dur = durationText(plan);
  const allDone = journey.current >= JOURNEY.length;
  const stepLabel = allDone ? 'Final result published' : `Step ${Math.min(journey.current + 1, JOURNEY.length)} of ${JOURNEY.length}: ${JOURNEY[journey.current].label}`;
  const owners = evidenceOwners(work.data?.by_assignee);
  const decisions = work.data?.decisions;

  const workCard = (value: (w: SetupWork) => ReactNode) => (work.error ? '—' : work.data ? value(work.data) : '…');
  const workNote = (note: (w: SetupWork) => ReactNode) => (work.error
    ? <>Could not load. <Retry onClick={() => void work.refetch()} /></> : work.data ? note(work.data) : 'Loading…');

  return (
    <>
      <PageHeading page="sprint" actions={can('sprint.manage') && (
        <>
          {!archived && sprint.status !== 'completed' && <button className="secondary-button" onClick={() => setConfirm('archive')}>Archive sprint</button>}
          {(sprint.status === 'draft' || archived) && <button className="secondary-button" onClick={() => setConfirm('delete')}>Delete sprint</button>}
        </>
      )} />
      {confirm && (
        <ActionDialog
          title={confirm === 'archive' ? `Archive ${sprint.sprint_code}?` : `Delete ${sprint.sprint_code}?`}
          danger={confirm === 'delete'}
          description={confirm === 'archive' ? 'The sprint becomes read-only and leaves the active list. Its records are kept.' : 'Only draft or archived sprints can be deleted. This removes the sprint and cannot be undone.'}
          confirmLabel={confirm === 'archive' ? 'Archive' : 'Delete permanently'}
          fields={[]}
          onSubmit={async () => {
            if (confirm === 'archive') {
              await archiveSprint(sprint.id);
              await reload();
              setMsg({ tone: 'success', text: 'Sprint archived.' });
            } else {
              await deleteSprint(sprint.id);
              onDeleted(sprint.sprint_code);
              await reload();
            }
          }}
          onClose={() => setConfirm(null)} />
      )}
      {msg && <Notice tone={msg.tone} onClose={() => setMsg(null)}>{msg.text}</Notice>}
      {archived && <Notice tone="info">This sprint is archived: its plan is read-only.</Notice>}
      <div className="stat-grid">
        <Stat label="Sprint duration" value={dur.value} note={dur.note} />
        <Stat label="Completion"
          value={journey.failed ? '—' : journey.loading ? '…' : `${journeyPercent(journey.current, JOURNEY.length)}%`}
          note={journey.failed ? <>Could not check the assessment. <Retry onClick={journey.retry} /></>
            : journey.loading ? 'Checking where the assessment is…'
              : <>{stepLabel}{journey.shown.preview ? ' · a staff preview, not published' : ''}</>} />
        <Stat label="Evidence owners" value={workCard(() => (owners ? owners.people : '—'))}
          note={workNote(() => (owners
            ? `${owners.people === 1 ? 'Person' : 'People'} with outstanding work · ${owners.unassigned} unassigned item${owners.unassigned === 1 ? '' : 's'}`
            : 'Assignees are not available'))} />
        <Stat label="Open decisions" value={workCard((w) => (decisions ? decisions.total : w.totals.pending_facts + w.totals.open_gaps))}
          note={workNote((w) => (decisions
            ? <>{decisionsBreakdown(decisions)}{decisions.overdue ? ` · ${decisions.overdue} overdue` : ''}</>
            : `Records, not de-duplicated: ${w.totals.pending_facts} facts, ${w.totals.open_gaps} gaps · ${w.totals.overdue} overdue`))} />
      </div>
      <Panel title="Sprint timeline" sub="Set up, documents, Stage 1 result, follow-up questions and the final result">
        <ol className="timeline setup-timeline" aria-busy={journey.loading}>
          {JOURNEY.map((s, i) => {
            const state = journey.loading || journey.failed ? 'todo' : stepState(i, journey.current);
            return (
              <li key={s.label} className={state === 'todo' ? '' : state} aria-current={state === 'current' ? 'step' : undefined}>
                <span aria-hidden="true">{state === 'done' ? '✓' : i + 1}</span>{s.label}
                <em className="sr-only">{state === 'done' ? ', done' : state === 'current' ? ', current step' : ''}</em>
              </li>
            );
          })}
        </ol>
        {journey.failed && <p className="muted">The steps could not be checked. <Retry onClick={journey.retry} /></p>}
        {journey.shown.preview && <p className="muted">This shows the result you are looking at, which the college can't see yet: its step is not counted as done.</p>}
        <p className="muted">{sprint.sprint_code} · Start {date(sprint.start_date)} · Target {date(sprint.target_completion_date)}</p>
        {can('sprint.manage') && !archived && (
          <DatesForm sprint={sprint}
            onDone={async () => { await reload(); setMsg({ tone: 'success', text: 'Sprint plan saved.' }); }}
            onError={(t) => setMsg({ tone: 'error', text: `The sprint plan was not saved: ${t}` })} />
        )}
      </Panel>
    </>
  );
}

function DatesForm({ sprint, onDone, onError }: { sprint: Sprint; onDone: () => Promise<void>; onError: (t: string) => void }) {
  const [form, setForm] = useState({ start_date: sprint.start_date || '', target_completion_date: sprint.target_completion_date || '', description: sprint.description || '' });
  const [busy, setBusy] = useState(false);
  // One request at a time, even on a fast double click (state updates only after the next render).
  const sending = useRef(false);
  const invalid = datesError(form.start_date, form.target_completion_date);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (sending.current || invalid) return;
    sending.current = true;
    setBusy(true);
    try {
      await updateSprint(sprint.id, { start_date: form.start_date || null, target_completion_date: form.target_completion_date || null, description: form.description });
      await onDone();
    } catch (err) {
      onError(errorMessage(err)); // the typed values stay in the form
    } finally {
      sending.current = false;
      setBusy(false);
    }
  };
  return (
    <form className="form-grid" onSubmit={submit} noValidate>
      <label className="field"><span>Start</span><input type="date" value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} /></label>
      <label className="field"><span>Target completion</span>
        <input type="date" value={form.target_completion_date} min={form.start_date || undefined} aria-invalid={!!invalid}
          aria-describedby={invalid ? 'setup-dates-error' : undefined} onChange={(e) => setForm({ ...form, target_completion_date: e.target.value })} /></label>
      {invalid && <p id="setup-dates-error" className="span-2 setup-field-error" role="alert">{invalid}</p>}
      <label className="field span-2"><span>Scope</span><textarea rows={2} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></label>
      <button className="primary-action span-2" disabled={busy || !!invalid}>{busy ? 'Saving…' : 'Save sprint plan'}</button>
    </form>
  );
}
