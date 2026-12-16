import { Link } from 'react-router-dom';
import { useAccess } from '../hooks/useAccess';
import { pathOf } from '../navigation';
import { nextStep, type GapLike } from '../utils/gapNext';
import { Pill } from './ui';

/** A gap's next step (utils/gapNext.ts), with a link to the page that does it when the user may open that page. */
export function GapNextStep({ gap, compact = false }: { gap: GapLike; compact?: boolean }) {
  const { canSee } = useAccess();
  const step = nextStep(gap);
  if (!step) return null;
  return (
    <div className={`gap-next${compact ? ' compact' : ''}`}>
      <span title={step.detail}><Pill tone={step.tone} label={step.label} /></span>
      <span className="gap-next-text" title={step.text}>{step.text}</span>
      {step.link && canSee(step.link.page) && <Link className="link-button" to={pathOf(step.link.page)}>{step.link.label}</Link>}
    </div>
  );
}
