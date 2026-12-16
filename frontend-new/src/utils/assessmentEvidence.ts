/**
 * Assessment Evidence (Run and publish › a run, 16 Dec 2026): the run's frozen requirement records and the excerpts
 * they cite, as readable cards. Pure functions over GET .../capability-runs/{run}/evidence; nothing here changes the
 * run's records, decisions or excerpts.
 */

export interface EvidenceCitation { source_id: string; quote: string }
export interface EvidenceRecord { condition_id: string; state: string; reason: string; citations: EvidenceCitation[] }
export interface EvidenceSource { id: string; document_id?: string; page_number?: number | string | null; [k: string]: unknown }
export interface EvidenceDocument { filename: string; category: string; mime_type: string; available: boolean; changed: boolean }
export interface EvidenceRequirement { text: string; level: string; indicator_code: string; indicator_name: string }
export interface EvidenceResponse {
  run_id: string;
  records: EvidenceRecord[];
  sources: EvidenceSource[];
  note: string;
  /** Added 16 Dec 2026; absent from an older server. */
  documents?: Record<string, EvidenceDocument>;
  requirements?: Record<string, EvidenceRequirement>;
}

/** The engine's own requirement states (met, not_met, unknown, conflicting); anything else is shown as it is. */
export const STATUS: Record<string, { label: string; tone: 'good' | 'warn' | 'bad' | 'neutral' }> = {
  met: { label: 'Met', tone: 'good' },
  not_met: { label: 'Not met', tone: 'bad' },
  conflicting: { label: 'Conflicting', tone: 'warn' },
  unknown: { label: 'Unknown', tone: 'neutral' },
};
const STATUS_ORDER = ['met', 'not_met', 'conflicting', 'unknown'];

export function statusOf(state: string) {
  return STATUS[state] || { label: state ? state.replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase()) : 'Unknown', tone: 'neutral' as const };
}

export interface EvidenceItem {
  n: number;
  quote: string;
  documentId: string;
  /** The frozen filename, or '' when nothing names it (never guessed). */
  filename: string;
  category: string;
  page: number | null;
  mime: string;
  available: boolean;
  changed: boolean;
}

export interface RequirementCard {
  id: string;
  title: string;
  indicator: string;
  state: string;
  explanation: string;
  evidence: EvidenceItem[];
}

const pageOf = (v: unknown): number | null => {
  const n = typeof v === 'number' ? v : typeof v === 'string' && v.trim() ? Number(v) : NaN;
  return Number.isInteger(n) && n > 0 ? n : null;
};

/** One card per requirement record of the run, in the run's order, each excerpt with its document and page. */
export function buildCards(data: EvidenceResponse): RequirementCard[] {
  const sources = new Map(data.sources.map((s) => [s.id, s]));
  return data.records.map((r) => {
    const req = data.requirements?.[r.condition_id];
    return {
      id: r.condition_id,
      title: req?.text || '',
      indicator: req ? [req.indicator_code, req.indicator_name].filter(Boolean).join(' · ') : '',
      state: r.state,
      explanation: r.reason || '',
      evidence: r.citations.map((c, i) => {
        const s = sources.get(c.source_id);
        const docId = String(s?.document_id || '');
        const doc = docId ? data.documents?.[docId] : undefined;
        return {
          n: i + 1, quote: c.quote, documentId: docId,
          filename: doc?.filename || (typeof s?.filename === 'string' ? s.filename : ''),
          category: doc?.category || '', page: pageOf(s?.page_number), mime: doc?.mime_type || '',
          available: !!doc?.available, changed: !!doc?.changed,
        };
      }),
    };
  });
}

export interface Filters { q: string; requirement: string; status: string; evidence: '' | 'with' | 'without' }
export const NO_FILTERS: Filters = { q: '', requirement: '', status: '', evidence: '' };

export function filterCards(cards: RequirementCard[], f: Filters): RequirementCard[] {
  const q = f.q.trim().toLowerCase();
  return cards.filter((c) => {
    if (f.requirement && c.id !== f.requirement) return false;
    if (f.status && c.state !== f.status) return false;
    if (f.evidence === 'with' && !c.evidence.length) return false;
    if (f.evidence === 'without' && c.evidence.length) return false;
    if (!q) return true;
    return c.id.toLowerCase().includes(q) || c.title.toLowerCase().includes(q) || c.indicator.toLowerCase().includes(q)
      || c.evidence.some((e) => e.filename.toLowerCase().includes(q) || e.quote.toLowerCase().includes(q));
  });
}

/** Counts over every requirement record of the run (the endpoint returns them all, unpaginated). */
export function summarize(cards: RequirementCard[]) {
  const byState = new Map<string, number>();
  for (const c of cards) byState.set(c.state, (byState.get(c.state) || 0) + 1);
  const docs = new Set(cards.flatMap((c) => c.evidence.map((e) => e.documentId || e.filename)).filter(Boolean));
  return {
    requirements: cards.length,
    cited: cards.filter((c) => c.evidence.length).length,
    states: STATUS_ORDER.filter((s) => byState.has(s)).map((s) => ({ state: s, count: byState.get(s)! }))
      .concat([...byState].filter(([s]) => !STATUS_ORDER.includes(s)).map(([state, count]) => ({ state, count }))),
    documents: docs.size,
  };
}

/** Browsers show these inline; anything else is offered as a download. */
export const previewable = (mime: string) => /^application\/pdf$|^image\/|^text\/plain$/.test(mime);
