import { useState } from 'react';
import { Link } from 'react-router-dom';
import { RequireSprint } from '../components/RequireSprint';
import { ActionDialog, ErrorState, Loading, Notice } from '../components/ui';
import { useAccess } from '../hooks/useAccess';
import { useCapability } from '../hooks/useCapability';
import { useResource } from '../hooks/useResource';
import { pathOf } from '../navigation';
import { cancelRun, getQuestions, startRun } from '../services/capability';
import { newKey } from '../utils/capability';
import { listSprintGapsPage } from '../services/gaps';
import { getSprintOverview } from '../services/sprints';
import { getReviewBatch } from '../services/facts';
import { reviewTally } from '../utils/reviewBatch';
import type { Sprint } from '../types/api';
import { codeOf, errorMessage } from '../utils/errors';
import { dateTime } from '../utils/format';
import { levelFor, whole } from '../utils/levels';
import { Icon, Stars } from './Icon';
import { PublishPanel } from './PublishPanel';

/**
 * The assessment for a college (23 Nov, Harsha's design): four steps from the documents to the final result, where
 * each one stands, and the one thing to do next. InGage staff keep the detailed run panel (pages/Assessment.tsx).
 */
export function AssessmentPage() {
  return <RequireSprint>{(sprint) => <AssessmentBody sprint={sprint} />}</RequireSprint>;
}

type StepState = 'done' | 'current' | 'waiting';

function AssessmentBody({ sprint }: { sprint: Sprint }) {
  const { can, staff } = useAccess();
  const cap = useCapability(sprint.id);
  const overview = useResource(() => getSprintOverview(sprint.id), `ws-ov:${sprint.id}`);
  const questions = useResource(() => getQuestions(sprint.id, cap.provisionalId), `ws-aq:${cap.provisionalId}`, !!cap.provisionalId);
  const conflicts = useResource<number>(async () => {
    const res = await listSprintGapsPage(sprint.id, { gap_type: 'conflict', status: 'open', page_size: 1 });
    return { data: res.data.count };
  }, `ws-conf:${sprint.id}`);
  // Staff: Facts to settle, for the informational counts (the review batch is staff-only, Q6).
  const batch = useResource(() => getReviewBatch(sprint.id), `ws-rb:${sprint.id}`, staff);
  const [confirming, setConfirming] = useState(false);
  // A fresh key each time the dialog opens: one run per confirmation, and a second run is never mistaken for the first.
  const [key, setKey] = useState(newKey);
  const [msg, setMsg] = useState<{ tone: 'success' | 'error'; text: string } | null>(null);
  const [identity, setIdentity] = useState(false);

  if (cap.loading && !cap.runs.data) return <Loading label="Loading the assessment…" />;
  if (cap.error) return <ErrorState error={cap.error} onRetry={() => void cap.runs.refetch()} />;

  const docs = overview.data?.documents;
  const processed = docs?.processed ?? 0;
  const result = cap.assessment?.result;
  const score = result?.score ?? null;
  const final = cap.stage === 'final';
  const progress = questions.data?.progress;
  const asked = progress?.questions ?? 0;
  const open = progress?.open ?? 0;
  const toCheck = progress?.to_check ?? 0;
  const disagree = conflicts.data || 0;
  const hasResult = score != null;
  const preparing = cap.shown.preparing;   // a college: a result exists, InGage hasn't published it yet
  const finalWaiting = !final && !!progress?.final_run_id;   // the final result exists, not published yet
  const failed = cap.newest?.status === 'failed' && !cap.running;
  // Staff see the newest result before it is published: it is a draft until the college sees it.
  const draft = staff && cap.shown.preview;

  const steps: { title: string; text: string; state: StepState; link?: { to: string; label: string } }[] = [
    {
      title: 'Documents', state: processed > 0 ? 'done' : 'current',
      text: processed > 0 ? `${processed} document${processed === 1 ? '' : 's'} read${disagree ? `; ${disagree} open conflict${disagree === 1 ? '' : 's'}` : ''}.`
        : 'No documents read yet: the college sends the documents that show its AI practice.',
      link: { to: processed > 0 && disagree ? `${pathOf('gaps')}?type=conflict` : pathOf('uploads'), label: processed > 0 && disagree ? 'Open conflicts' : 'Documents' },
    },
    {
      title: 'Stage 1 result', state: hasResult ? 'done' : cap.running || preparing || processed > 0 ? 'current' : 'waiting',
      text: cap.running ? 'Reading the documents now. This takes a while; you can leave this page.'
        : preparing ? 'The result is being prepared. It appears as soon as its reports are written.'
        : hasResult ? (final ? 'Done: the documents were read and scored.' : `From the documents: ${whole(score)} out of 100.`) : 'The documents are read against 216 requirements in nine areas.',
    },
    {
      title: 'Follow-up questions', state: final ? 'done' : hasResult ? 'current' : 'waiting',
      text: final ? 'Closed.' : hasResult ? (asked ? `${asked - open} of ${asked} answered${toCheck ? `, ${toCheck} to check` : ''}. Answers backed by documents can add to the score.` : 'Questions on what the documents show.')
        : 'After the Stage 1 result.',
      link: hasResult && !final ? { to: pathOf('questionnaire'), label: open ? 'Answer' : 'Review' } : undefined,
    },
    {
      title: 'Final result', state: final ? (draft ? 'current' : 'done') : 'waiting',
      text: final ? (draft ? `Draft: ${whole(score)} out of 100, not published yet.` : `Published: ${whole(score)} out of 100.`) : finalWaiting ? 'Being prepared: the final result appears as soon as its reports are written.'
        : 'Published when the college finishes the follow-up questions.',
      link: final ? { to: pathOf('areas'), label: 'See result' } : undefined,
    },
  ];

  const level = hasResult ? levelFor(score) : null;
  // Only InGage staff start an assessment run: it is paid work (workflow audit, 17 Dec 2026, finding 2).
  const canRun = staff && can('sprint.manage') && cap.enabled && !cap.running;
  const disagreeText = disagree ? `${disagree} fact${disagree === 1 ? '' : 's'} where the documents disagree ${disagree === 1 ? 'is' : 'are'} not settled yet. ` +
    'The assessment reads the documents as they are now, so settle them first if you can. ' : '';

  return (
    <>
      {msg && <Notice tone={msg.tone} onClose={() => setMsg(null)}>{msg.text}</Notice>}
      {identity && (
        <Notice tone="error" onClose={() => setIdentity(false)}>
          The assessment did not start, and nothing was spent. The documents name the institution differently from its
          profile, so first say which institution they belong to: it is the first question in{' '}
          <Link to={`${pathOf('questionnaire')}?tab=facts`}>the facts check</Link>. Then run the assessment again.
        </Notice>
      )}
      <p className="muted" style={{ marginBottom: 12 }}>College: <strong>{sprint.institution_name || 'not named'}</strong></p>
      <div className="ws-steps" role="list">
        {steps.map((s, i) => (
          <div key={s.title} role="listitem" className={`ws-step ${s.state}`}>
            <span className="ws-step-mark">{s.state === 'done' ? <Icon name="check" size={14} /> : i + 1}</span>
            <div>
              <h3>{s.title}</h3>
              <p>{s.text}</p>
              {s.link && <Link className="text-btn" to={s.link.to}>{s.link.label} <Icon name="chevron" size={13} /></Link>}
            </div>
          </div>
        ))}
      </div>

      <div className="ws-grid-2" style={{ marginTop: 24 }}>
        <section className="surface surface-pad">
          {cap.running ? (
            <>
              <h2>The assessment is running</h2>
              <p className="muted" style={{ marginTop: 8 }}>Started {dateTime(cap.newest?.created_at)}. The documents are being read against each requirement and quoting what we find. This page updates by itself.</p>
              <div className="meter" style={{ marginTop: 18 }}><i style={{ width: '45%' }} className="ws-pulse" /></div>
              {can('sprint.manage') && cap.newest && (
                <button className="secondary-button" style={{ marginTop: 18 }} onClick={async () => {
                  try { await cancelRun(sprint.id, cap.newest!.id); await cap.runs.refetch(); setMsg({ tone: 'success', text: 'The assessment was stopped.' }); }
                  catch (e) { setMsg({ tone: 'error', text: errorMessage(e) }); }
                }}>Stop the assessment</button>
              )}
            </>
          ) : preparing ? (
            <>
              <h2>The result is being prepared</h2>
              <p className="muted" style={{ marginTop: 8 }}>The documents have been read. The result appears on the college's Overview as soon as its reports are written.</p>
            </>
          ) : hasResult && level ? (
            <>
              <div className="ws-row" style={{ justifyContent: 'space-between' }}>
                <h2>{final ? 'Final result' : 'Stage 1 result'}</h2>
                {draft ? <span className="tag amber">Draft, not published</span> : <span className="tag">{final ? 'Final' : 'From the documents'}</span>}
              </div>
              <div className="ws-row" style={{ marginTop: 16, gap: 18 }}>
                <span className="ws-big-number">{whole(score)}</span>
                <div><Stars stars={level.stars} size={20} /><div style={{ fontWeight: 650, color: 'var(--green)' }}>{level.name}{final ? '' : ' so far'}</div></div>
              </div>
              <p className="muted" style={{ marginTop: 12 }}>{level.meaning}</p>
              <div className="ws-row" style={{ marginTop: 18 }}>
                <Link className="primary-action" to={pathOf(final ? 'areas' : open ? 'questionnaire' : 'areas')}>{final ? 'See the result' : open ? 'Open the follow-up questions' : 'See the result'}</Link>
                <Link className="secondary-button" to={pathOf('reports')}>Reports</Link>
                {staff && canRun && <button className="secondary-button" onClick={() => { setKey(newKey()); setConfirming(true); }}>Run the assessment again</button>}
              </div>
              {staff && failed && <Notice tone="error">The last run could not finish. The result above is from an earlier run.</Notice>}
            </>
          ) : (
            <>
              <h2>Run the assessment</h2>
              <p className="muted" style={{ marginTop: 8 }}>Every document the college sent is read against 216 requirements in nine areas of AI readiness, with the document and page behind each finding. The college gets its Stage 1 result, then follow-up questions to complete it.</p>
              {failed && <Notice tone="error">The last attempt could not finish, so nothing was published. You can run it again.</Notice>}
              {disagree > 0 && <Notice tone="info">{disagreeText}<Link to={pathOf('gaps')}>Settle them</Link></Notice>}
              {canRun ? <button className="primary-action" style={{ marginTop: 16 }} disabled={processed === 0} onClick={() => { setKey(newKey()); setConfirming(true); }}>Run the assessment</button>
                : !cap.enabled ? <p className="muted" style={{ marginTop: 12 }}>Assessments are switched off on this server for now.</p>
                : !staff ? <p className="muted" style={{ marginTop: 12 }}>Your InGage team starts the assessment once your documents have been read. Your result appears here when it is ready.</p> : null}
              {processed === 0 && <p className="muted" style={{ marginTop: 10 }}>No documents have been read yet.</p>}
            </>
          )}
        </section>

        <aside className="surface surface-pad">
          <h2>How it works</h2>
          <ol className="ws-plain-list" style={{ marginTop: 12 }}>
            <li><strong>The documents are the evidence.</strong> A requirement counts when a document shows it; every finding names the document and page it rests on.</li>
            <li><strong>Part of the credit is held.</strong> At Stage 1 a quarter of the credit for each requirement in place is held until a follow-up answer, with a document, shows how widely and how regularly it is done.</li>
            <li><strong>Nothing missing lowers the score.</strong> A requirement we did not find may still exist: send the document and it can be counted.</li>
            <li><strong>Five levels, one star for every 20 points</strong>, from Emerging to Leading.</li>
          </ol>
        </aside>
      </div>

      {staff && <ReviewCounts conflicts={disagree} tally={batch.data?.started ? reviewTally(batch.data) : null} />}
      {staff && <PublishPanel sprintId={sprint.id} cap={cap} />}

      {confirming && (
        <ActionDialog
          title="Run the assessment?"
          description={hasResult && staff
            ? `${disagreeText}This starts a new run on the documents as they are now. What the college sees changes only when a result is published.`
            : `${disagreeText}The documents sent so far are read. Documents sent later can be added through the follow-up questions.`}
          fields={[]}
          confirmLabel="Run the assessment"
          onSubmit={async () => {
            try {
              await startRun(sprint.id, key);
            } catch (err) {
              // The documents name the institution differently from its profile: the run waits for someone to say which
              // institution they concern (the facts check's first question), and nothing is spent.
              if (codeOf(err) !== 'source_identity_confirmation_required') throw err;
              setMsg(null);
              setIdentity(true);
              return;
            }
            setIdentity(false);
            await cap.runs.refetch();   // the panel shows it running, then the result
          }}
          onClose={() => setConfirming(false)}
        />
      )}
    </>
  );
}

/**
 * Staff: two separate counts, for information only (they change no Run or Publish check, including the
 * different-institution check): open conflicts in Conflicts and gaps, and unanswered Facts to settle. Deferred and
 * Cannot establish are recorded decisions, not unanswered.
 */
function ReviewCounts({ conflicts, tally }: { conflicts: number; tally: ReturnType<typeof reviewTally> | null }) {
  return (
    <section className="surface surface-pad review-counts" style={{ marginTop: 24 }}>
      <h2>Before you run or publish</h2>
      <p className="muted">For information: these counts do not stop a run or a publication.</p>
      <div className="ws-row" style={{ marginTop: 12, gap: 24, flexWrap: 'wrap' }}>
        <div>
          <strong className="ws-count">{conflicts}</strong> open conflict{conflicts === 1 ? '' : 's'}
          {' '}<Link className="text-btn" to={`${pathOf('gaps')}?type=conflict`}>Conflicts and gaps <Icon name="chevron" size={13} /></Link>
        </div>
        <div>
          <strong className="ws-count">{tally ? tally.unanswered : '—'}</strong> unanswered in Facts to settle
          {tally && (tally.deferred > 0 || tally.cannotEstablish > 0) && (
            <small className="muted"> ({tally.deferred} deferred, {tally.cannotEstablish} cannot establish: recorded decisions)</small>
          )}
          {tally && tally.settledElsewhere + tally.changed > 0 && (
            <small className="muted"> ({tally.settledElsewhere + tally.changed} closed without an answer: facts settled or changed since)</small>
          )}
          {!tally && <small className="muted"> (review not started)</small>}
          {' '}<Link className="text-btn" to={`${pathOf('questionnaire')}?tab=facts`}>Facts to settle <Icon name="chevron" size={13} /></Link>
        </div>
      </div>
    </section>
  );
}
