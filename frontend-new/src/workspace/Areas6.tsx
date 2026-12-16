/**
 * Results › Readiness areas in the merged website design (27 Nov 2026): Harsha's structure (search, a status filter,
 * open all, area › four topics › a drawer with the six practices) holding our content (plain names, whole numbers,
 * counts in words, practices that cite the document and page). Everything comes from the reports' own view
 * (presentation.for_screens).
 */
import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react';
import { Link } from 'react-router-dom';
import { pathOf } from '../navigation';
import { SCORE_SHORT } from '../utils/wording';
import type { ScreenCard, ScreenView } from '../types/capability';
import { Icon } from './Icon';
import { BarV5, Practice, round } from './V5';
import { inOrder, PillarBodyV6, PillarHeadV6 } from './V6';
import { StatusKey } from './StatusKey';
import { plainName } from './Medal';
import { countLine, countsInWords, levelOf } from '../utils/practices';
import { LEVELS, status } from '../utils/glossary';

export { countsInWords };

type Topic = ScreenCard['topics'][number];
type Status = 'all' | 'shown' | 'partly' | 'missing';
const FILTERS: { key: Status; label: string }[] = [
  { key: 'all', label: 'All' }, { key: 'shown', label: status('shown') }, { key: 'partly', label: status('partly') }, { key: 'missing', label: status('missing') },
];

const has = (text: string | undefined, q: string) => !!text && text.toLowerCase().includes(q);
const STATUS_WORD: Record<string, string> = { shown: status('shown'), partly: status('partly'), missing: status('missing') };

/** The searched word marked in a line (Results-8). */
function Mark({ text, q }: { text: string; q: string }) {
  if (!q) return <>{text}</>;
  const at = text.toLowerCase().indexOf(q);
  if (at < 0) return <>{text}</>;
  return <>{text.slice(0, at)}<mark>{text.slice(at, at + q.length)}</mark>{text.slice(at + q.length)}</>;
}

/** What a search and a status filter leave of an area: its topics, and in each the practices that matched. */
function visibleTopics(a: ScreenCard, q: string, status: Status) {
  return a.topics.filter((t) => {
    if (status !== 'all' && !t.practices.some((p) => p.status === status)) return false;
    if (!q) return true;
    return has(a.name, q) || has(t.name, q) || has(t.definition, q)
      || t.practices.some((p) => has(p.label_short, q) || has(p.looked_for, q) || has(p.found, q));
  });
}

export function AreasV6({ v, area, topic, followUps, onArea, onTopic }: {
  v: ScreenView; area: string; topic: string;
  /** For a practice not found at Stage 1: the address of its open follow-up question, by practice id. */
  followUps: Map<string, string>;
  onArea: (code: string) => void; onTopic: (code: string) => void;
}) {
  const [query, setQuery] = useState('');
  const [status, setStatus] = useState<Status>('all');
  const [allOpen, setAllOpen] = useState(false);
  const [open, setOpen] = useState<Set<string>>(() => new Set(area ? [area] : []));
  useEffect(() => { if (area) setOpen((o) => new Set(o).add(area)); }, [area]);
  const q = query.trim().toLowerCase();
  const filtering = !!q || status !== 'all';
  // v6 (1 Dec 2026): the pillars in their order, 1 to 9, as the reports number them.
  const v6 = v.cards.some((c) => c.number);
  const shown = (v6 ? inOrder(v.cards) : v.cards).map((a) => ({ a, topics: visibleTopics(a, q, status) })).filter((x) => !filtering || x.topics.length);
  const topics = useMemo(() => (v6 ? inOrder(v.cards) : v.cards).flatMap((a) => a.topics.map((t) => ({ a, t }))), [v.cards, v6]);
  const at = topics.findIndex((x) => x.t.code === topic);
  const isOpen = (code: string) => allOpen || filtering || open.has(code);
  const toggle = (code: string) => {
    if (allOpen) { setAllOpen(false); setOpen(new Set(v.cards.map((c) => c.code).filter((c) => c !== code))); return; }
    const next = new Set(open);
    if (next.has(code)) next.delete(code); else { next.add(code); onArea(code); }
    setOpen(next);
  };

  // The whole result in one line above the pillars (Results-1, 4 Dec 2026).
  const every = v.cards.flatMap((c) => c.topics.flatMap((t) => t.practices));
  const n = (st: string) => every.filter((p) => p.status === st).length;
  // A status filter lists the requirements themselves (Results-7); a search shows the requirements it matched (Results-8).
  const matches = (t: Topic) => t.practices.filter((p) => (status === 'all' || p.status === status)
    && (!q || has(p.label_short, q) || has(p.looked_for, q) || has(p.found, q) || has(t.name, q) || has(t.definition, q)));
  const matchCount = shown.reduce((m, x) => m + x.topics.reduce((k, t) => k + matches(t).length, 0), 0);
  return (
    <div className="v6-areas">
      <p className="v6-overall"><strong>{v.confirmed_whole} out of 100 · {v.level.name}{plainName(v.level.name) ? ` (${plainName(v.level.name)})` : ''}</strong>
        <span> · of {every.length} requirements, {countLine(n('shown'), n('partly'), n('missing'))}</span></p>
      {/* The scoring box's short form, with the full box in Help (Global-1). */}
      <p className="v6-score-short">{SCORE_SHORT} <Link to={`${pathOf('help')}#score`}>How the score works</Link></p>
      <StatusKey />
      <div className="v6-tools">
        <label className="search-box v6-search"><Icon name="search" />
          <span className="ws-sr">Search requirements</span>
          <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search requirements, e.g. “privacy”" />
        </label>
        <div className="v6-chips" role="group" aria-label="Show requirements">
          {FILTERS.map((f) => (
            <button key={f.key} type="button" aria-pressed={status === f.key} className={status === f.key ? 'on' : ''} onClick={() => setStatus(f.key)}>{f.label}</button>
          ))}
        </div>
        {!filtering && (
          <button type="button" className="text-btn" onClick={() => { setAllOpen(!allOpen); if (allOpen) setOpen(new Set()); }}>
            {allOpen ? 'Close all' : 'Open all'}
          </button>
        )}
      </div>
      {filtering && (
        <p className="muted v6-count" role="status">
          {matchCount} requirement{matchCount === 1 ? '' : 's'}{status !== 'all' ? ` ${FILTERS.find((f) => f.key === status)!.label.toLowerCase()}` : ''}{q ? ` matching “${query.trim()}”` : ''}.
          {' '}<button type="button" className="text-btn" onClick={() => { setQuery(''); setStatus('all'); }}>Show all requirements</button>
        </p>
      )}
      {shown.filter(({ topics: ts }) => !filtering || ts.some((t) => matches(t).length)).map(({ a, topics: ts }) => (
        <section key={a.code} id={a.code} className={`v6-area${isOpen(a.code) ? ' open' : ''}`}>
          {v6 ? (
            <button type="button" className="v6-area-head v6-head" aria-expanded={isOpen(a.code)} onClick={() => toggle(a.code)}>
              <PillarHeadV6 a={a} stage1={v.stage1} /><i aria-hidden="true">{isOpen(a.code) ? '−' : '+'}</i>
            </button>
          ) : (
          <button type="button" className="v6-area-head" aria-expanded={isOpen(a.code)} onClick={() => toggle(a.code)}>
            <span className="t"><strong>{a.name}</strong><span>{a.definition}</span></span>
            <span className="r">
              <BarV5 score={a.score} />
              <b>{round(a.score)}</b>
              <span className="lvl">{plainName(a.level) || a.level}</span><i aria-hidden="true">{isOpen(a.code) ? '−' : '+'}</i>
            </span>
          </button>
          )}
          {isOpen(a.code) && (
            <div className="v6-area-body">
              {/* The pillar's conclusion leads its card (explanations-0.7); older text had a short fact here. */}
              {v6 && !filtering ? <PillarBodyV6 a={a} /> : filtering
                ? (a.card.lead && <h3 className="v6-hl">{a.card.lead}</h3>)
                : a.card.lead
                  ? <p className="v6-verdict"><strong>{a.card.lead}</strong>{a.card.verdict ? ` ${a.card.verdict}` : ''}</p>
                  : a.card.verdict && <p className="v6-verdict">{a.card.verdict}</p>}
              {filtering ? (
                <div className="v6-matches">
                  {ts.map((t) => {
                    const ps = matches(t);
                    if (!ps.length) return null;
                    return (
                      <div key={t.code} className="v6-match-topic">
                        <h3 className="v6-sub">{t.number ? `${t.number} ` : ''}{t.name}
                          <button type="button" className="text-btn" onClick={() => onTopic(t.code)}>Open the indicator</button></h3>
                        <ul>{ps.map((p) => (
                          <li key={p.id}><Mark text={p.label_short} q={q} /> <span className={`v5-st ${p.status}`}>{STATUS_WORD[p.status]}</span>
                            {q && !has(p.label_short, q) && has(p.looked_for, q) && <small className="muted"> <Mark text={p.looked_for} q={q} /></small>}</li>
                        ))}</ul>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <>
                  <h3 className="v6-sub">The four indicators in this area</h3>
                  <ul className="v6-topics">
                    {ts.map((t) => (
                      <li key={t.code}>
                        <span className="t"><strong>{t.number ? `${t.number} ` : ''}{t.name}</strong>{t.definition && <span>{t.definition}</span>}</span>
                        <span className="c">{countsInWords(t.practices)}</span>
                        <button type="button" className="text-btn" onClick={() => onTopic(t.code)}
                          aria-label={`See the six requirements in ${t.name}`}>See the six requirements</button>
                      </li>
                    ))}
                  </ul>
                </>
              )}
              {a.step && !filtering && !v6 && (
                <div className="v6-next">{a.step.kind && <span className="v5-kind dark">{a.step.kind}</span>}<strong>Next step: {a.step.title}</strong></div>
              )}
            </div>
          )}
        </section>
      ))}
      {!matchCount && filtering && <p className="muted">Nothing matches. Try another word, or press “Show all requirements”.</p>}
      {at >= 0 && (
        <TopicDrawer key={topics[at].t.code} a={topics[at].a} t={topics[at].t} n={at + 1} total={topics.length} stage1={v.stage1}
          followUps={followUps} onClose={() => onTopic('')}
          onPrev={at > 0 ? () => onTopic(topics[at - 1].t.code) : undefined}
          onNext={at < topics.length - 1 ? () => onTopic(topics[at + 1].t.code) : undefined} />
      )}
    </div>
  );
}

/** One topic's six practices over the list: focus moves in, Tab stays inside, Escape closes, focus goes back. */
function TopicDrawer({ a, t, n, total, stage1, followUps, onClose, onPrev, onNext }: {
  a: ScreenCard; t: Topic; n: number; total: number; stage1: boolean; followUps: Map<string, string>;
  onClose: () => void; onPrev?: () => void; onNext?: () => void;
}) {
  const panel = useRef<HTMLDivElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    heading.current?.focus();
    const prior = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { document.body.style.overflow = prior; if (opener && document.body.contains(opener)) opener.focus(); };
  }, []);
  const onKey = (e: KeyboardEvent) => {
    if (e.key === 'Escape') { e.stopPropagation(); onClose(); return; }
    if (e.key !== 'Tab' || !panel.current) return;
    const items = panel.current.querySelectorAll<HTMLElement>('a[href], button:not([disabled]), [tabindex="0"]');
    if (!items.length) return;
    const first = items[0], last = items[items.length - 1];
    if (e.shiftKey && (document.activeElement === first || document.activeElement === heading.current)) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  };
  const summary = t.verdict || t.line;
  return (
    <>
      <div className="drawer-bg" onClick={onClose} aria-hidden="true" />
      <div className="drawer v6-drawer" role="dialog" aria-modal="true" aria-labelledby={`dr-${t.code}`} ref={panel} onKeyDown={onKey}>
        {/* Two thin bars stay fixed and everything else scrolls (Widths-5, spec 5.3): the top bar shows the pillar, then
            the indicator once its name has scrolled out of sight. */}
        <div className="drawer-top v6-dbar">
          <span className={`v6-dbar-t${scrolled ? ' on' : ''}`}>{scrolled ? `${t.number ? `${t.number} ` : ''}${t.name}` : `Area ${a.number ?? ''} · ${a.name}`}</span>
          <button type="button" className="text-btn v6-close" onClick={onClose} aria-label="Close">Close</button>
        </div>
        <div className="drawer-body" onScroll={(e) => setScrolled((e.currentTarget.scrollTop || 0) > (heading.current?.offsetTop || 0) + (heading.current?.offsetHeight || 0) - 8)}>
          <div className="v6-dhead">
            <small className="muted">Area {a.number ?? ''} · {a.name}</small>
            <h2 id={`dr-${t.code}`} ref={heading} tabIndex={-1}>{t.number ? `${t.number} ` : ''}{t.name}</h2>
            {t.definition && <p className="muted">{t.definition}</p>}
            {/* The indicator's score, once (Q7, 4 Dec 2026); the reports print it too. */}
            {t.score != null && <p className="v6-dscore"><strong>{Math.round(t.score)} out of 100</strong></p>}
            <p className="v6-dcount"><CountMarks practices={t.practices} /></p>
            {summary && <p className="v6-dsum">{summary}</p>}
          </div>
          {/* The six requirements under the three levels the plan uses (Plan-7, 4 Dec 2026), so a reader meets the
              levels here first; an id without a level keeps the plain list. */}
          {t.practices.every((p) => levelOf(p.id)) ? LEVELS.map((l) => {
            const ps = t.practices.filter((p) => levelOf(p.id) === l.key);
            if (!ps.length) return null;
            return (
              <section key={l.key} className="v6-level">
                <h3 className="v6-level-h">{l.name} <small>{l.gloss}</small></h3>
                {ps.map((p) => <Practice key={p.id} p={p} stage1={stage1} followUp={stage1 && p.status === 'missing' ? followUps.get(p.id) : undefined} />)}
              </section>
            );
          }) : t.practices.map((p) => (
            <Practice key={p.id} p={p} stage1={stage1} followUp={stage1 && p.status === 'missing' ? followUps.get(p.id) : undefined} />
          ))}
        </div>
        <div className="drawer-bottom v6-dnav">
          <button type="button" className="text-btn" disabled={!onPrev} onClick={onPrev}>Previous</button>
          <span className="muted">{n} of {total}</span>
          <button type="button" className="text-btn" disabled={!onNext} onClick={onNext}>Next</button>
        </div>
      </div>
    </>
  );
}

/** The counts with their marks, in one pattern (Results-10): "1 in place · 4 partly in place · 1 not found". */
function CountMarks({ practices }: { practices: Topic['practices'] }) {
  const n = (st: string) => practices.filter((p) => p.status === st).length;
  return (
    <>{(['shown', 'partly', 'missing'] as const).map((k, i) => (
      <span key={k} className="v6-cm">{i > 0 && ' · '}<i className={`v5-mk ${k}`} aria-hidden="true" />{n(k)} {STATUS_WORD[k].toLowerCase()}</span>
    ))}</>
  );
}

/** The address of each practice's open follow-up question (questions carry the same practice ids). */
export function followUpLinks(questions: { id: string; condition_ids: string[]; status: string; response?: unknown }[] | undefined) {
  const m = new Map<string, string>();
  for (const q of questions || []) {
    if (q.status !== 'open' || q.response) continue;
    for (const id of q.condition_ids) if (!m.has(id)) m.set(id, `${pathOf('questionnaire')}?question=${q.id}`);
  }
  return m;
}
