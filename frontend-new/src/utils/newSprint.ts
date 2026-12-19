/**
 * Starting another sprint for an institution that already exists (Manage › Institutions › Manage › New sprint,
 * 19 Dec 2026). Pure helpers, so the wording and the defaults are tested without a browser.
 */

/** The academic year a date falls in, as colleges write it ("2026-27"): the year starts in June. */
export function academicYear(on: Date = new Date()): string {
  const start = on.getMonth() >= 5 ? on.getFullYear() : on.getFullYear() - 1;
  return `${start}-${String((start + 1) % 100).padStart(2, '0')}`;
}

/** The line above the form: what the new sprint starts with, and who sees it. */
export function newSprintNote(institution: string, existing: number): string {
  const has = existing === 0 ? `${institution} has no sprints yet.`
    : `${institution} already has ${existing} sprint${existing === 1 ? '' : 's'}.`;
  return `${has} The new sprint is independent: its documents, facts, assessment runs and reports start empty. `
    + 'The college\'s users see every sprint of their institution, but only results you publish.';
}

/** The name as it is saved: trimmed, inner spaces collapsed. Empty means no name was given. */
export function cleanSprintName(name: string): string {
  return name.trim().replace(/\s+/g, ' ');
}

/** True when another sprint of the same institution already uses this name (the server refuses it too). */
export function nameTaken(name: string, existing: string[]): boolean {
  const n = cleanSprintName(name).toLowerCase();
  return !!n && existing.some((e) => cleanSprintName(e).toLowerCase() === n);
}
