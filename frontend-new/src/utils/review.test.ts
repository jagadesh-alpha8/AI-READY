import { test } from 'node:test';
import assert from 'node:assert/strict';

import { bulkBlock, decidedBy, factDecidedBy, isAutomatic, isHighRisk, REVIEW_FILTERS } from './review.ts';

// Flow audit, Section C (16 Dec 2026).

test('the review filters are To check (the default, first), Confirmed, Corrected and Rejected, as API statuses', () => {
  assert.deepEqual(REVIEW_FILTERS.map((f) => [f.key, f.label]),
    [['extracted', 'To check'], ['confirmed', 'Confirmed'], ['corrected', 'Corrected'], ['rejected', 'Rejected']]);
});

test('high risk only when the API says so', () => {
  assert.equal(isHighRisk({ verification: { risk_level: 'high' } }), true);
  for (const v of [{ risk_level: 'low' }, { risk_level: 'medium' }, {}, null, undefined]) assert.equal(isHighRisk({ verification: v }), false);
  assert.equal(isHighRisk({}), false);
});

test('who decided comes from the recorded decision source, never from a name', () => {
  // A rule decision with a person's name on the row is still the rules'.
  assert.equal(decidedBy({ decision_source: 'rule', user_name: 'Asha Rao' }), 'the verification rules');
  assert.equal(decidedBy({ decision_source: 'precedent', user_name: 'Asha Rao' }), 'the system, following an earlier reviewer decision');
  assert.equal(decidedBy({ decision_source: 'person', user_name: 'Asha Rao' }), 'Asha Rao');
  assert.equal(decidedBy({ decision_source: '', user_name: 'Asha Rao' }), 'Asha Rao');
  assert.equal(decidedBy({ decision_source: '', user_name: '' }), 'a reviewer (name not recorded)');
  assert.equal(isAutomatic({ decision_source: 'rule' }), true);
  assert.equal(isAutomatic({ decision_source: 'precedent' }), true);
  assert.equal(isAutomatic({ decision_source: 'person' }), false);
  assert.equal(isAutomatic({}), false);
});

test('bulk confirm leaves out high-risk, unquoted and low-confidence facts (workflow audit, finding 9)', () => {
  const ok = { verification: { risk_level: 'low' }, source_snippet: 'The IQAC met on 3 May.', confidence_score: 0.9 };
  assert.equal(bulkBlock(ok), null);
  assert.match(bulkBlock({ ...ok, verification: { risk_level: 'high' } }) || '', /High risk/);
  assert.match(bulkBlock({ ...ok, source_snippet: '  ' }) || '', /No source quote/);
  assert.match(bulkBlock({ ...ok, confidence_score: 0.5 }) || '', /Low confidence/);
  assert.equal(bulkBlock({ ...ok, confidence_score: 0.7 }), null);
});

test('a fact decided by the rules is never shown as approved by the system account (workflow audit, finding 11)', () => {
  assert.equal(factDecidedBy({ decided_by: { source: 'rule', name: '' } }), 'the verification rules');
  assert.equal(factDecidedBy({ decided_by: { source: 'precedent', name: '' } }), 'the system, following an earlier reviewer decision');
  assert.equal(factDecidedBy({ decided_by: { source: 'person', name: 'Priya' } }), 'Priya');
  assert.equal(factDecidedBy({ decided_by: null }), '');
});
