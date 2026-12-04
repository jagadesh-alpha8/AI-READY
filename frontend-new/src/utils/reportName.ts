import { date } from './format.ts';

/**
 * The name a downloaded report carries (Results-17, 4 Dec 2026): what the chairman sees on the email attachment, so the
 * institution, the report, the stage and the result's date, never "capability-890f2b7e-summary".
 * "ABC University - AI Readiness Assessment - Leadership report - Stage 1 - 27 Nov 2026.pdf"
 */
export function reportFileName(institution: string, audience: 'summary' | 'detailed', final: boolean,
  when: string | null | undefined, format = 'pdf'): string {
  const report = audience === 'summary' ? 'Leadership report' : 'Detailed report';
  const day = when ? date(when) : '';
  const parts = [institution.trim(), 'AI Readiness Assessment', report, final ? 'Final result' : 'Stage 1', day]
    .filter((x) => x && x !== '—');
  // Only letters, digits, spaces and . _ - in a file name: other characters break on some systems.
  const safe = parts.join(' - ').replace(/[^\p{L}\p{N} ._-]+/gu, ' ').replace(/\s+/g, ' ').trim();
  return `${safe}.${format}`;
}
