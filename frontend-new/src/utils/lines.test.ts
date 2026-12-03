import assert from 'node:assert/strict';
import test from 'node:test';
import { asLine, countWords } from './lines.ts';

test('a row reads as a sentence: capital first, full stop last', () => {
  assert.equal(asLine('the IQAC\'s online appraisal system'), 'The IQAC\'s online appraisal system.');
  assert.equal(asLine('A defined route exists.'), 'A defined route exists.');
  assert.equal(asLine(''), '');
  assert.equal(asLine(null), '');
});

test('counts in words, as a person would say them', () => {
  assert.equal(countWords(4, 'suggested step'), 'four suggested steps');
  assert.equal(countWords(1, 'suggested step'), 'one suggested step');
  assert.equal(countWords(14, 'task'), '14 tasks');
});
