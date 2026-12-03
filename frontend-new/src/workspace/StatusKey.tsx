import { status, STATUS_MEANINGS } from '../utils/glossary';

/** The three results a practice can have, each with what it means: once, at the top of a page that uses them
 * (3 Dec 2026: a first-time reader is never left to guess what "partly in place" covers). */
export function StatusKey() {
  const rows = (['shown', 'partly', 'missing'] as const).map((k) => ({ k, name: status(k), meaning: STATUS_MEANINGS[k] }));
  return (
    <dl className="status-key" aria-label="What the results mean">
      {rows.map((r) => (
        <div key={r.k}><dt><span className={`mark ${r.k === 'missing' ? 'not_shown' : r.k}`} aria-hidden="true" />{r.name}</dt><dd>{r.meaning}</dd></div>
      ))}
    </dl>
  );
}
