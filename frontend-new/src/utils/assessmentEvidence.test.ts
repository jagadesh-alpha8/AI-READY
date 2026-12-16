import assert from 'node:assert/strict';
import test from 'node:test';
import { buildCards, filterCards, NO_FILTERS, previewable, statusOf, summarize, type EvidenceResponse } from './assessmentEvidence.ts';

const data: EvidenceResponse = {
  run_id: 'r1', note: '',
  records: [
    { condition_id: 'AIQIF-C1.1.F1', state: 'met', reason: 'The plan names an AI priority.', citations: [
      { source_id: 's1', quote: 'The Strategic Plan 2024 names AI as a priority.' },
      { source_id: 's2', quote: 'Board approved the plan.' }] },
    { condition_id: 'AIQIF-C1.1.A1', state: 'unknown', reason: 'Only digital systems are described.', citations: [
      { source_id: 's3', quote: 'ESE was conducted online.' }] },
    { condition_id: 'AIQIF-C2.1.F1', state: 'not_met', reason: '', citations: [] },
  ],
  sources: [
    { id: 's1', document_id: 'd1', page_number: 12 },
    { id: 's2', document_id: 'd1', page_number: '18' },
    { id: 's3', document_id: 'd2', page_number: null },
  ],
  documents: {
    d1: { filename: 'Strategic plan.pdf', category: 'Strategic plan', mime_type: 'application/pdf', available: true, changed: false },
    d2: { filename: 'Exam report.docx', category: '', mime_type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', available: false, changed: false },
  },
  requirements: {
    'AIQIF-C1.1.F1': { text: 'An approved plan identifies an AI priority.', level: 'F', indicator_code: 'AIQIF-C1.1', indicator_name: 'Digital and AI Strategy Readiness' },
    'AIQIF-C1.1.A1': { text: 'An AI initiative is in operation.', level: 'A', indicator_code: 'AIQIF-C1.1', indicator_name: 'Digital and AI Strategy Readiness' },
  },
};

test('cards: rubric title, document name and page instead of ids; missing values are not invented', () => {
  const [a, b, c] = buildCards(data);
  assert.equal(a.title, 'An approved plan identifies an AI priority.');
  assert.deepEqual(a.evidence.map((e) => [e.n, e.filename, e.page]), [[1, 'Strategic plan.pdf', 12], [2, 'Strategic plan.pdf', 18]]);
  assert.equal(b.evidence[0].page, null);
  assert.equal(b.evidence[0].available, false);
  assert.equal(c.title, '');            // no rubric text: none made up
  assert.equal(c.evidence.length, 0);
  assert.equal(a.evidence[0].quote, data.records[0].citations[0].quote);   // excerpt verbatim
});

test('statuses: the engine states only, Unknown never becomes Not met', () => {
  assert.deepEqual([statusOf('met'), statusOf('not_met'), statusOf('unknown'), statusOf('conflicting')].map((s) => s.label), ['Met', 'Not met', 'Unknown', 'Conflicting']);
  assert.equal(statusOf('unknown').tone, 'neutral');
  assert.equal(statusOf('something_new').label, 'Something new');
});

test('filters and search work together', () => {
  const cards = buildCards(data);
  const ids = (f: Partial<typeof NO_FILTERS>) => filterCards(cards, { ...NO_FILTERS, ...f }).map((c) => c.id);
  assert.deepEqual(ids({}), ['AIQIF-C1.1.F1', 'AIQIF-C1.1.A1', 'AIQIF-C2.1.F1']);
  assert.deepEqual(ids({ q: 'c1.1.a1' }), ['AIQIF-C1.1.A1']);
  assert.deepEqual(ids({ q: 'strategic plan.pdf' }), ['AIQIF-C1.1.F1']);
  assert.deepEqual(ids({ q: 'conducted online' }), ['AIQIF-C1.1.A1']);
  assert.deepEqual(ids({ q: 'initiative' }), ['AIQIF-C1.1.A1']);
  assert.deepEqual(ids({ status: 'met' }), ['AIQIF-C1.1.F1']);
  assert.deepEqual(ids({ evidence: 'without' }), ['AIQIF-C2.1.F1']);
  assert.deepEqual(ids({ evidence: 'with', status: 'unknown' }), ['AIQIF-C1.1.A1']);
  assert.deepEqual(ids({ requirement: 'AIQIF-C1.1.F1', q: 'online' }), []);
});

test('summary: from the data, distinct documents counted once', () => {
  const s = summarize(buildCards(data));
  assert.equal(s.requirements, 3);
  assert.equal(s.cited, 2);
  assert.equal(s.documents, 2);
  assert.deepEqual(s.states, [{ state: 'met', count: 1 }, { state: 'not_met', count: 1 }, { state: 'unknown', count: 1 }]);
});

test('older server without names: falls back without guessing', () => {
  const cards = buildCards({ ...data, documents: undefined, requirements: undefined });
  assert.equal(cards[0].evidence[0].filename, '');
  assert.equal(cards[0].title, '');
  assert.ok(previewable('application/pdf') && !previewable('application/msword'));
});
