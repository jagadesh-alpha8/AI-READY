/**
 * The words a college reads (3 Dec 2026, the plain-reader redesign): the screens a college sees say "in place",
 * never "evidenced"; no exhibit numbers (those are the PDF reports'); none of the earlier vocabularies ("CRI",
 * "maturity level", "audit sprint", "stars"); and nothing to "submit". Reads the source of the
 * college-facing screens, leaving out comments and staff-only pages.
 */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';

const ROOT = fileURLToPath(new URL('..', import.meta.url));
const FILES = [
  ...readdirSync(join(ROOT, 'workspace')).filter((f) => f.endsWith('.tsx') && !['V5.tsx'].includes(f)).map((f) => `workspace/${f}`),
  'workspace/sections.ts', 'navigation.ts', 'components/AuthLayout.tsx',
  'pages/Login.tsx', 'pages/Help.tsx', 'pages/Reports.tsx', 'pages/GoalsTasks.tsx', 'pages/Questionnaire.tsx',
];
const WORDS: [RegExp, string][] = [
  [/(?<![.\w_'])evidenced\b(?!['_])/i, '"evidenced": say in place, partly in place or not found'],
  [/\bExhibit \d/, 'exhibit numbers belong to the PDF reports'],
  [/\bCRI\b/, '"CRI"'],
  [/\bmaturity level\b/i, '"maturity level"'],
  [/\baudit sprint\b/i, '"audit sprint"'],
  [/\blevel and stars\b/i, 'the earlier vocabulary'],
  [/To submit\b/, 'nothing is submitted: "Record to keep"'],
  // 4 Dec 2026 (Harsha): pillars, indicators and requirements again (15 Dec 2026: areas, not pillars); the sentence a requirement is judged against is
  // its "Expected standard". The patterns catch the words as prose, not the code's own names (t.practices).
  [/\b(a|an|the|each|every|six|four|216|of|more) (practices?|dimensions?)\b/i, 'say indicator or requirement'],
  [/(?<![.\w])(practices?|dimensions?) (in|of|that|to|shown|counts?|come)\b/i, 'say indicator or requirement'],
  [/>Standard</, '"Expected standard"'],
];

/** The file's text without comments (line comments, block comments, JSX comments). */
function withoutComments(text: string) {
  return text.replace(/\{\/\*[\s\S]*?\*\/\}/g, '').replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
}

test('the screens a college reads use its words, not ours', () => {
  const found: string[] = [];
  for (const file of FILES) {
    const lines = withoutComments(readFileSync(join(ROOT, file), 'utf8')).split('\n');
    lines.forEach((line, i) => {
      for (const [re, why] of WORDS) if (re.test(line)) found.push(`${file}:${i + 1}: ${why}: ${line.trim().slice(0, 120)}`);
    });
  }
  assert.deepEqual(found, []);
});
