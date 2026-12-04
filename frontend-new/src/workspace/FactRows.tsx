import type { ReactNode } from 'react';

/** Labelled rows for a step or task on a screen (3 Dec 2026): "Builds on", "Suggested lead", "Done when" and the like,
 * each on its own line, never glued into a sentence with colons inside it. Rows with nothing to say are left out. */
export function FactRows({ rows }: { rows: { label: string; text: ReactNode }[] }) {
  const shown = rows.filter((r) => r.text !== null && r.text !== undefined && r.text !== '' && r.text !== false);
  if (!shown.length) return null;
  return (
    <dl className="v6-step-rows">
      {shown.map((r, i) => <div key={i} className="row"><dt>{r.label}</dt><dd>{r.text}</dd></div>)}
    </dl>
  );
}

export { asLine, asName, countWords } from '../utils/lines';
