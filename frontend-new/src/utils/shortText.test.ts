import { test } from 'node:test';
import assert from 'node:assert/strict';
import { shortText } from './shortText.ts';

test('a long description is cut to its first sentence or a word boundary', () => {
  assert.deepEqual(shortText('Short enough.'), { text: 'Short enough.', cut: false });
  const long = 'AI Research is at risk at 0/100 (71 evidence items). No confirmed AI evidence yet for C7.4 and a great deal more text that goes on.';
  assert.deepEqual(shortText(long, 80), { text: 'AI Research is at risk at 0/100 (71 evidence items).', cut: true });
  const noStop = 'word '.repeat(60).trim();
  const s = shortText(noStop, 50);
  assert.ok(s.cut && s.text.endsWith('…') && s.text.length <= 51 && !s.text.includes('wor…'));
});
