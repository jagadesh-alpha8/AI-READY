import { useMemo, useRef, useState } from 'react';
import { Empty, Loading, Panel, Pill } from './ui';
import { useResource } from '../hooks/useResource';
import { getRunEvidence } from '../services/capability';
import { downloadDocument, openDocument } from '../services/documents';
import {
  buildCards, filterCards, NO_FILTERS, previewable, statusOf, summarize,
  type EvidenceItem, type EvidenceResponse, type Filters, type RequirementCard,
} from '../utils/assessmentEvidence';
import './AssessmentEvidence.css';

/*
 * Assessment Evidence (was "Frozen source excerpts", 16 Dec 2026): what one run read, requirement by requirement. Every
 * record, explanation and excerpt is the run's own frozen copy (GET .../evidence); nothing is re-read, rewritten or
 * re-scored here. The original files open through the authenticated document download, only when asked for.
 */

const PAGE = 50;   // cards drawn at a time; "Show more" adds the next ones

export function AssessmentEvidence({ sprintId, runId }: { sprintId: string; runId: string }) {
  // Remounted per run (key), so one run's evidence never shows under another.
  return <Body key={sprintId + ':' + runId} sprintId={sprintId} runId={runId} />;
}

function Body({ sprintId, runId }: { sprintId: string; runId: string }) {
  const evidence = useResource<EvidenceResponse>(() => getRunEvidence(sprintId, runId), `assessment-evidence:${runId}`);
  const denied = (evidence.error as { response?: { status?: number } } | null)?.response?.status === 403;
  const cards = useMemo(() => (evidence.data ? buildCards(evidence.data) : []), [evidence.data]);
  const summary = useMemo(() => summarize(cards), [cards]);
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const shown = useMemo(() => filterCards(cards, filters), [cards, filters]);
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [limit, setLimit] = useState(PAGE);
  const set = (patch: Partial<Filters>) => { setFilters((f) => ({ ...f, ...patch })); setLimit(PAGE); };
  const toggle = (id: string) => setOpen((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  const filtered = filters.q || filters.requirement || filters.status || filters.evidence;

  return (
    <Panel title="Assessment evidence" sub="Review the document evidence used during the assessment and understand how each requirement was evaluated.">
      {evidence.loading && !evidence.data ? <Loading label="Loading the assessment evidence…" />
        : evidence.error ? <div className="state state-error" role="alert">
          <strong>{denied ? 'You do not have access to this evidence.' : 'The assessment evidence could not be loaded.'}</strong>
          {!denied && <button type="button" className="secondary-button" onClick={() => void evidence.refetch()}>Try again</button>}
        </div>
          : !cards.length ? <Empty title="No assessment evidence">This run recorded no requirements.</Empty> : (
            <div className="ae">
              <div className="ae-summary" aria-label="Summary of this run">
                <div className="ae-stat"><b>{summary.requirements}</b><span>Requirements assessed</span><small>{summary.cited} with cited evidence</small></div>
                {summary.states.map((s) => (
                  <div className="ae-stat" key={s.state}><b>{s.count}</b><span><Pill tone={statusOf(s.state).tone} label={statusOf(s.state).label} /></span></div>
                ))}
                <div className="ae-stat"><b>{summary.documents}</b><span>Evidence sources</span><small>distinct documents cited</small></div>
              </div>

              <div className="ae-filters">
                <label className="field ae-search"><span>Search</span>
                  <input type="search" value={filters.q} placeholder="Requirement, document or text" onChange={(e) => set({ q: e.target.value })} /></label>
                <label className="field"><span>Requirement</span>
                  <select value={filters.requirement} onChange={(e) => set({ requirement: e.target.value })}>
                    <option value="">All requirements</option>
                    {cards.map((c) => <option key={c.id} value={c.id}>{c.id}{c.title ? ` – ${c.title.slice(0, 70)}${c.title.length > 70 ? '…' : ''}` : ''}</option>)}
                  </select></label>
                <label className="field"><span>Status</span>
                  <select value={filters.status} onChange={(e) => set({ status: e.target.value })}>
                    <option value="">All statuses</option>
                    {summary.states.map((s) => <option key={s.state} value={s.state}>{statusOf(s.state).label}</option>)}
                  </select></label>
                <label className="field"><span>Evidence</span>
                  <select value={filters.evidence} onChange={(e) => set({ evidence: e.target.value as Filters['evidence'] })}>
                    <option value="">All requirements</option>
                    <option value="with">With evidence</option>
                    <option value="without">Without evidence</option>
                  </select></label>
                <button type="button" className="secondary-button" disabled={!filtered} onClick={() => set(NO_FILTERS)}>Clear filters</button>
              </div>

              <div className="ae-toolbar">
                <span className="muted" role="status">{shown.length === cards.length ? `${cards.length} requirements` : `${shown.length} of ${cards.length} requirements`}</span>
                <div className="ws-row">
                  <button type="button" className="secondary-button" disabled={!shown.length} onClick={() => setOpen((prev) => new Set([...prev, ...shown.slice(0, limit).map((c) => c.id)]))}>Expand all</button>
                  <button type="button" className="secondary-button" disabled={!open.size} onClick={() => setOpen(new Set())}>Collapse all</button>
                </div>
              </div>

              {!shown.length ? <Empty title="No matching requirements">Try other words or clear the filters.</Empty> : (
                <>
                  <ul className="ae-list">
                    {shown.slice(0, limit).map((c) => <Requirement key={c.id} card={c} open={open.has(c.id)} onToggle={() => toggle(c.id)} />)}
                  </ul>
                  {shown.length > limit && (
                    <button type="button" className="secondary-button ae-more" onClick={() => setLimit(limit + PAGE)}>Show {Math.min(PAGE, shown.length - limit)} more of {shown.length - limit}</button>
                  )}
                </>
              )}
            </div>
          )}
    </Panel>
  );
}

function Requirement({ card, open, onToggle }: { card: RequirementCard; open: boolean; onToggle: () => void }) {
  const st = statusOf(card.state);
  const body = `ae-body-${card.id}`;
  return (
    <li className={`ae-card${open ? ' open' : ''}`}>
      <button type="button" className="ae-head" aria-expanded={open} aria-controls={body} onClick={onToggle}>
        <span className="ae-head-text">
          <span className="ae-id">{card.id}</span>
          <span className="ae-title">{card.title || 'Requirement text not available'}</span>
          {card.indicator && <small className="ae-indicator">{card.indicator}</small>}
        </span>
        <span className="ae-head-meta">
          <Pill tone={st.tone} label={st.label} />
          <small>{card.evidence.length === 1 ? '1 excerpt' : `${card.evidence.length} excerpts`}</small>
          <span className="ae-chevron" aria-hidden>▾</span>
        </span>
      </button>
      {open && (
        <div className="ae-detail" id={body}>
          <section className="ae-explanation">
            <h4>Assessment explanation</h4>
            {card.explanation ? <p>{card.explanation}</p> : <p className="muted">No explanation was recorded for this requirement.</p>}
          </section>
          <section>
            <h4>Supporting evidence</h4>
            {!card.evidence.length ? <p className="muted">This requirement cites no document excerpt.</p>
              : <ol className="ae-evidence">{card.evidence.map((e) => <Excerpt key={e.n} item={e} />)}</ol>}
          </section>
        </div>
      )}
    </li>
  );
}

function Excerpt({ item }: { item: EvidenceItem }) {
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const sending = useRef(false);
  const act = async (kind: 'view' | 'download') => {
    if (sending.current) return;
    sending.current = true; setBusy(kind); setError('');
    try {
      if (kind === 'view') await openDocument(item.documentId, item.mime, item.page);
      else await downloadDocument(item.documentId, item.filename || 'document');
    } catch (e) {
      const status = (e as { response?: { status?: number } })?.response?.status;
      setError(e instanceof Error && e.message === 'preview-blocked' ? 'Allow pop-ups to preview this file, or use Download document.'
        : status === 403 ? 'You do not have access to this document.'
        : status === 404 ? 'The original document is no longer available. The excerpt above is what the assessment read.'
          : `The document could not be ${kind === 'view' ? 'opened' : 'downloaded'}. Please try again.`);
    } finally { sending.current = false; setBusy(''); }
  };
  const canFile = !!item.documentId && item.available;
  return (
    <li className="ae-excerpt">
      <div className="ae-excerpt-head">
        <b>Evidence {item.n}</b>
        <span className="ae-doc" title={item.filename || undefined}>{item.filename || 'Document name not recorded'}</span>
        <span className="muted">{item.page ? `Page ${item.page}` : 'Page not recorded'}</span>
        {item.category && <span className="muted">{item.category}</span>}
      </div>
      <blockquote className="ae-quote">{item.quote}</blockquote>
      {item.changed && <p className="ae-note">This document's file has changed since the assessment; the excerpt above is the version the assessment read.</p>}
      {!canFile ? <p className="ae-note">Document unavailable. The excerpt above is kept with the assessment.</p> : (
        <div className="ws-row ae-actions">
          {previewable(item.mime) && (
            <button type="button" className="secondary-button" disabled={!!busy} onClick={() => void act('view')}>
              {busy === 'view' ? 'Opening…' : item.page && /pdf/.test(item.mime) ? `View original (page ${item.page})` : 'View original document'}</button>
          )}
          <button type="button" className="secondary-button" disabled={!!busy} onClick={() => void act('download')}>{busy === 'download' ? 'Downloading…' : 'Download document'}</button>
          {!previewable(item.mime) && <small className="muted">This file type can't be previewed in the browser.</small>}
        </div>
      )}
      {error && <p role="alert" className="ae-error">{error}</p>}
    </li>
  );
}
