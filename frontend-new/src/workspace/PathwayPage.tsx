import { Link } from 'react-router-dom';
import { RequireSprint } from '../components/RequireSprint';
import { ErrorState, Loading } from '../components/ui';
import { useResource } from '../hooks/useResource';
import { pathOf } from '../navigation';
import { getTransformationPlan } from '../services/capability';
import type { Sprint, TransformationPlanResponse } from '../types/api';
import { whole } from '../utils/levels';
import { Icon, Stars } from './Icon';
import { LevelLadder, NextLevel } from './ResultParts';
import { NoResult } from './NoResult';
import { useResultView } from './useResult';

/** Transformation › Your pathway: the five levels, where you are, what the next one takes, and the three time scales
 * of the transformation plan (capability/transformation_plan.py; the plan itself is on "Choose a pace"). */
export function PathwayPage() {
  return <RequireSprint>{(sprint) => <Body sprint={sprint} />}</RequireSprint>;
}

function Body({ sprint }: { sprint: Sprint }) {
  const { cap, view } = useResultView(sprint.id);
  const runId = cap.run.data?.id || '';
  const scales = useResource<TransformationPlanResponse>(() => getTransformationPlan(sprint.id, runId),
    `transformation-durations:${runId}`, !!runId && cap.run.data?.status === 'completed');
  if (cap.loading) return <Loading label="Loading your pathway…" />;
  if (cap.error) return <ErrorState error={cap.error} onRetry={() => void cap.runs.refetch()} />;
  if (!view) return <NoResult cap={cap}>Your pathway appears once the assessment has run.</NoResult>;
  const durations = scales.data?.durations || [];

  return (
    <>
      <section className="surface surface-pad">
        <div className="section-head"><div><h2>Five levels of AI readiness</h2><p>One star for every 20 points. Provisional until calibrated across colleges.</p></div></div>
        <LevelLadder score={view.score} />
      </section>
      <div className="spacer" />
      <div className="two-col">
        <section className="surface surface-pad">
          <div className="section-head"><h2>Your next level</h2></div>
          <NextLevel view={view} />
        </section>
        <section className="surface surface-pad">
          <div className="section-head"><h2>Your transformation plan</h2></div>
          {durations.length === 0 ? <p className="muted">The time scales appear once the assessment has completed.</p> : (
            <div className="check-list">
              {durations.map((d) => (
                <div className="check-item" key={d.pace} style={{ justifyContent: 'space-between' }}>
                  <span><strong>{d.label}</strong><p>{d.scope}</p></span>
                  <span className="muted">If completed: {d.projection.every_practice ? `every requirement in place, ${d.projection.tier}` : d.projection.tier}</span>
                </div>
              ))}
            </div>
          )}
          <p className="muted" style={{ fontSize: 13, marginTop: 14 }}>Every pillar, every requirement not yet in place. A longer time scale takes in more of the work.</p>
          <span style={{ display: 'flex', gap: 16, marginTop: 12, flexWrap: 'wrap' }}>
            <Link className="text-btn" to={pathOf('plan')}>See the plan <Icon name="chevron" size={14} /></Link>
            <Link className="text-btn" to={pathOf('goals')}>Assign and track the work <Icon name="chevron" size={14} /></Link>
          </span>
        </section>
      </div>
      <div className="spacer" />
      <div className="callout"><Icon name="target" />
        <p>Each step counts once a fresh assessment reads the documents that show it. <Stars stars={view.level.stars} size={13} /> today, {whole(view.score)} points.</p>
      </div>
    </>
  );
}
