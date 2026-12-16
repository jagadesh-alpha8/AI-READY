import { Empty, ErrorState, KeyValues, Loading, Notice, PageHeading, PageLink, Panel, Pill } from '../components/ui';
import { useSprint } from '../context/SprintContext';
import { useResource } from '../hooks/useResource';
import { useRunner } from '../hooks/useRunner';
import { dismissGuide, getGuideStatus, resetGuide, skipGuideStep, updateMenuTour, type GuideStatus } from '../services/auth';
import type { PageKey } from '../utils/access';
import { humanize } from '../utils/format';
import { visibleGuide } from '../utils/guideSteps';

/** Backend guide step → the screen of this app that does that step (the guide's own target_path is the old app's). */
const STEP_PAGE: Record<string, PageKey> = {
  institution_dna: 'profile',
  sprint_setup: 'sprint',
  upload_documents: 'uploads',
  monitor_processing: 'processing',
  facts_review: 'review',
  gaps_evidence: 'gaps',
  live_cri: 'cri',
  baseline_approval: 'baseline',
  recommendations: 'actions',
  transformation_plan: 'plan',
  reports: 'reports',
};

export function SetupGuide() {
  const { sprint } = useSprint();
  const scope = sprint ? { sprint_id: sprint.id, institution_id: sprint.institution_id } : {};
  const guide = useResource<GuideStatus>(() => getGuideStatus(scope), `guide:${sprint?.id || ''}`);
  const { busy, msg, setMsg, run } = useRunner();
  const g = guide.data;
  // Baseline approval is not an AI-READY step: left out, renumbered, its messages dropped (utils/guideSteps.ts).
  const { steps, currentId } = visibleGuide(g?.steps || [], g?.current_step_id);
  const act = (key: string, fn: () => Promise<{ data: GuideStatus }>, ok: string) =>
    run(key, async () => { const res = await fn(); guide.setData(res.data); }, ok);
  // Dismissed (saved per user and assessment): the steps fold into one line until "Show guide" (16 Dec 2026).
  const dismissed = !!g?.is_dismissed;
  const skipped = steps.filter((s) => s.status === 'skipped').length;
  const current = steps.find((s) => s.id === currentId);
  const toggle = () => void act('dismiss', () => dismissGuide(!dismissed, scope), dismissed ? 'Guide shown again.' : 'Guide hidden. Show it again at any time.');

  return (
    <>
      <PageHeading page="guide" actions={g && !dismissed && (
        <>
          <button className="secondary-button" disabled={!!busy} onClick={toggle}>Dismiss guide</button>
          {/* Reset reopens skipped steps, so it shows only when there is one. */}
          {skipped > 0 && (
            <button className="secondary-button" disabled={!!busy} title="Open every skipped step again"
              onClick={() => void act('reset', () => resetGuide(scope), `Guide reset: ${skipped} skipped step${skipped === 1 ? ' is' : 's are'} open again.`)}>Reset skipped steps</button>
          )}
        </>
      )} />
      {msg && <Notice tone={msg.tone} onClose={() => setMsg(null)}>{msg.text}</Notice>}
      {guide.loading && !g ? <Loading /> : guide.error ? <ErrorState error={guide.error} onRetry={() => void guide.refetch()} /> : !g ? <Empty title="No guide" /> : dismissed ? (
        <Panel title="The guide is hidden" sub={`${steps.filter((s) => s.status === 'completed').length} of ${steps.length} steps done${current ? ` · current step: ${current.shownNumber}. ${current.title}` : ''}`}
          actions={<button className="primary-action" disabled={!!busy} onClick={toggle}>Show guide</button>}>
          <p className="muted">You hid the step-by-step guide for this assessment. Nothing in the records changed; show it again whenever you need it.</p>
        </Panel>
      ) : (
        <>
          <p className="muted">
            {g.institution_name || 'No institution yet'}{g.sprint_code && ` · ${g.sprint_code}`} · {steps.filter((s) => s.status === 'completed').length} of {steps.length} done
            {steps.some((s) => s.status === 'skipped') && `, ${steps.filter((s) => s.status === 'skipped').length} skipped`}. Skipping a step changes nothing in the records.
            {' '}Baseline approval is not a required AI-READY step.
          </p>
          {steps.map((s) => {
            const page = STEP_PAGE[s.id];
            return (
              <Panel key={s.id} title={`${s.shownNumber}. ${s.title}`} sub={s.purpose}
                actions={<Pill status={s.status === 'completed' ? 'active' : s.status === 'skipped' ? 'neutral' : s.id === currentId ? 'pending' : s.status} label={s.id === currentId ? 'Current step' : undefined} />}>
                {s.block_reason && <p className="muted">{s.block_reason}</p>}
                <KeyValues data={s.details} />
                <div className="button-row">
                  {page && s.is_authorized && <PageLink to={page} className={s.id === currentId ? 'primary-action' : 'secondary-button'}>{s.action_label || 'Open'}</PageLink>}
                  {s.status !== 'completed' && s.is_authorized && (
                    <button className="secondary-button" disabled={!!busy} onClick={() => void act(`skip:${s.id}`, () => skipGuideStep(s.id, s.status !== 'skipped', scope), s.status === 'skipped' ? 'Step resumed.' : 'Step skipped.')}>
                      {s.status === 'skipped' ? 'Resume step' : 'Skip step'}
                    </button>
                  )}
                </div>
              </Panel>
            );
          })}
          {Object.keys(g.menu_tours || {}).length > 0 && (
            <Panel title="Screen tours" sub="Which screen walkthroughs you have finished or dismissed">
              {Object.entries(g.menu_tours).map(([menu, status]) => (
                <div key={menu} className="row-actions">
                  <span>{humanize(menu)}</span><Pill status={status === 'completed' ? 'active' : 'neutral'} label={humanize(String(status))} />
                  <button className="secondary-button" disabled={!!busy} onClick={() => void act(`tour:${menu}`, () => updateMenuTour(menu, 'reset', scope), 'Tour reset.')}>Show again</button>
                </div>
              ))}
            </Panel>
          )}
        </>
      )}
    </>
  );
}
