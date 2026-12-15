/**
 * The medal for a rating tier (Bronze to Diamond, 15 Dec 2026; option B, approved the same day): a two-tone disc, the
 * darker rim and the lighter face, with a five-point star in the rim's colour, or a cut diamond for Diamond. The same
 * drawing as the reports' medal filter (backend templatetags/report_tags.py).
 */
import { MEDALS } from '../utils/glossary';

const STAR = '0,-9 2.23,-3.07 8.56,-2.78 3.61,1.17 5.29,7.28 0,3.8 -5.29,7.28 -3.61,1.17 -8.56,-2.78 -2.23,-3.07';
const DIAMOND = '0,-9 8,-2.5 0,9 -8,-2.5';
const STAR_PATH = 'M12 2.6l2.9 6.1 6.6.9-4.8 4.6 1.2 6.6L12 17.6 6.1 20.8l1.2-6.6L2.5 9.6l6.6-.9z';

/** The medal for a level name; nothing for a name that isn't a medal. */
export function Medal({ name, size = 20 }: { name: string | null | undefined; size?: number }) {
  const m = name ? MEDALS[name] : undefined;
  if (!m) return null;
  const diamond = m.mark === 'diamond';
  return (
    <svg className="medal" width={size} height={size} viewBox="-25 -25 50 50" role="img" aria-label={`${name} medal`}
      style={{ flex: 'none', display: 'block', width: size, height: size, stroke: 'none' }}>
      <circle r="24" fill={m.colour} />
      <circle r="18.5" fill={m.face} />
      {diamond
        ? <><polygon points={DIAMOND} fill={m.colour} transform="scale(1.35)" />
          <line x1="-10.8" y1="-3.4" x2="10.8" y2="-3.4" stroke={m.face} strokeWidth="1.2" /></>
        : <polygon points={STAR} fill={m.colour} transform="scale(1.25)" />}
    </svg>
  );
}

/** The medal's stars, 1 (Bronze) to 5 (Diamond): filled gold for the level, outlined for the rest. */
export function MedalStars({ name, size = 13 }: { name: string | null | undefined; size?: number }) {
  const stars = (name && MEDALS[name]?.stars) || 0;
  if (!stars) return null;
  return (
    <span className="medal-stars" role="img" aria-label={`${stars} of 5 stars`}>
      {[0, 1, 2, 3, 4].map((i) => (
        <svg key={i} width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" style={{ width: size, height: size }}>
          <path d={STAR_PATH} fill={i < stars ? '#b9a23c' : 'none'} stroke={i < stars ? '#b9a23c' : '#b7c0b9'} strokeWidth="1.6" strokeLinejoin="round" />
        </svg>
      ))}
    </span>
  );
}

/** The medal and its rating (15 Dec 2026): the medal on the left across two rows, centred; its stars in the first
 * row and the level's name under them in the second. The same block in the reports (templates/scoring). */
export function MedalBadge({ name, size = 46, starSize = 14 }: { name: string; size?: number; starSize?: number }) {
  return (
    <div className="medal-badge">
      <Medal name={name} size={size} />
      <div><MedalStars name={name} size={starSize} /><div className="n">{name}</div></div>
    </div>
  );
}

/** A medal level's earlier name, kept in small text (Silver: Developing). */
export const plainName = (name: string | null | undefined) => (name && MEDALS[name]?.plain) || '';
