import assert from 'node:assert/strict';
import { test } from 'node:test';
import { academicYear, cleanSprintName, nameTaken, newSprintNote } from './newSprint.ts';

test('the academic year starts in June', () => {
  assert.equal(academicYear(new Date(2026, 11, 19)), '2026-27');
  assert.equal(academicYear(new Date(2027, 4, 31)), '2026-27');
  assert.equal(academicYear(new Date(2027, 5, 1)), '2027-28');
  assert.equal(academicYear(new Date(2099, 6, 1)), '2099-00');
});

test('the note says how many sprints exist and that the new one starts empty', () => {
  assert.match(newSprintNote('Hindustan', 1), /^Hindustan already has 1 sprint\. The new sprint is independent/);
  assert.match(newSprintNote('Hindustan', 3), /already has 3 sprints\./);
  assert.match(newSprintNote('New College', 0), /^New College has no sprints yet\./);
  assert.match(newSprintNote('X', 1), /only results you publish/);
});

test('a name is compared trimmed and without case, as the server compares it', () => {
  assert.equal(cleanSprintName('  Full   corpus v2 '), 'Full corpus v2');
  assert.equal(nameTaken(' full CORPUS ', ['Full corpus']), true);
  assert.equal(nameTaken('Full corpus v2', ['Full corpus']), false);
  assert.equal(nameTaken('', ['']), false);
});
