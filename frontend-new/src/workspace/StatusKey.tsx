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

/** A requirement's result beside a line of text (4 Dec 2026): the key's own mark and word, in sentence case, never a
 * boxed capital-letter chip (Harsha found the boxes ugly). `status` takes the plan's names (not_shown, unknown) too. */
export function StatusWord({ status: s, label }: { status: string; label?: string }) {
  const key = s === 'shown' ? 'shown' : s === 'partly' ? 'partly' : s === 'unknown' ? 'unknown' : 'not_shown';
  const word = label ?? (key === 'shown' ? status('shown') : key === 'partly' ? status('partly') : key === 'unknown' ? 'No published result' : status('missing'));
  return <span className={`status-word ${key}`}><span className={`mark ${key}`} aria-hidden="true" />{word}</span>;
}

/** The flag over a task: "Start here" on the recommended one, "Check first" where something may already exist. */
export function TaskFlag({ kind }: { kind: 'start' | 'check' }) {
  return <span className={`task-flag ${kind}`}>{kind === 'start' ? 'Start here' : 'Check first'}</span>;
}
