/**
 * The website's pieces in the approved v5 design (26 Nov 2026), drawn from the same view as the reports
 * (presentation.for_screens), so the screens and the PDFs can't drift apart: the result, the chart, the next level,
 * Where to start, an area card and an area's practices. The main button is chosen by the state (audit finding 11).
 */
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { pathOf, resultsLink } from '../navigation';
import type { ScreenPractice, ScreenStep, ScreenView } from '../types/capability';
import { label, status } from '../utils/glossary';
import { plainSource } from '../utils/practices';

const STAR = 'M12 2.6l2.9 6.1 6.6.9-4.8 4.6 1.2 6.6L12 17.6 6.1 20.8l1.2-6.6L2.5 9.6l6.6-.9z';

export function StarsV5({ stars, size = 20 }: { stars: number; size?: number }) {
  return (
    <span className="v5-stars" role="img" aria-label={`${stars} of 5 stars`}>
      {[0, 1, 2, 3, 4].map((i) => (
        <svg key={i} width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">
          <path d={STAR} fill={i < stars ? '#b9a23c' : 'none'} stroke={i < stars ? '#b9a23c' : '#b7c0b9'} strokeWidth="1.6" strokeLinejoin="round" />
        </svg>
      ))}
    </span>
  );
}

export const round = (n: number | null | undefined) => Math.round(n ?? 0);
const clamp = (n: number) => Math.max(0, Math.min(100, n));

/** A bar on the 0-100 scale with the four level lines; `extra` (to be confirmed) as a lighter part. */
export function BarV5({ score, extra = 0, big = false }: { score: number; extra?: number; big?: boolean }) {
  const s = clamp(score);
  const w = Math.max(0, Math.min(100 - s, extra));
  return (
    <div className={`v5-bar${big ? ' big' : ''}`}>
      {w >= 0.5 && <b className="wait" style={{ width: `${s + w}%` }} />}
      <b style={{ width: `${s}%` }} />
      {[20, 40, 60, 80].map((x) => <i key={x} style={{ left: `${x}%` }} />)}
    </div>
  );
}

export function HowToRead({ v, page = 'page' }: { v: ScreenView; page?: string }) {
  return (
    <section className="v5-howto" aria-label={`How to read this ${page}`}>
      <h2>How to read this {page}</h2>
      <p>We read the {v.documents.toLocaleString('en-IN')} documents you sent against {v.requirements} requirements in nine areas of AI readiness.
        Every score is out of 100 and counts only what those documents show: something you do but have not written down appears as missing.
        {v.stage1 && v.held_whole > 0 && ' The lighter part of a bar is still to be confirmed by your follow-up answers and the documents that support them.'}</p>
    </section>
  );
}

export function ResultV5({ v, tag }: { v: ScreenView; tag?: string }) {
  const held = v.stage1 && v.held_whole > 0;
  return (
    <section className="v5-result" aria-label="Your result">
      <div className="v5-result-l">
        {tag && <span className="v5-tag">{tag}</span>}
        <div className="v5-lname">{v.level.name}</div>
        <StarsV5 stars={v.level.stars} />
        <div className="v5-outof"><b>{v.confirmed_whole}</b> out of 100{held ? ', confirmed' : ''}</div>
      </div>
      <div className="v5-result-r">
        <p className="v5-means">{v.level.meaning}</p>
        {v.executive ? (
          <div className="v5-summ">
            <h3>{label('key_findings')}</h3>
            <ol>{v.executive.findings.map((f) => <li key={f}>{f}</li>)}</ol>
          </div>
        ) : (
          <div className="v5-summ">
            {v.summary_lines.map((s) => (
              <div key={s.label}><span className="k">{s.label}</span><span><strong>{s.area}.</strong>{s.fact ? ` ${s.fact}` : ''}</span></div>
            ))}
          </div>
        )}
      </div>
      {v.executive && <p className="v5-gov">{v.executive.governing}</p>}
    </section>
  );
}

export function ChartV5({ v, areasLink = true }: { v: ScreenView; areasLink?: boolean }) {
  const held = v.stage1 && v.held_whole > 0;
  const toNext = v.level.next ? (v.level.points_to_next <= 2 ? label('close_to_next', { tier: v.level.next })
    : label('points_to_next', { points: v.level.points_to_next, tier: v.level.next })) : '';
  return (
    <section className="surface surface-pad v5-chart" aria-label="Where you stand">
      <div className="section-head">
        <div><h2>Where you stand, overall and in each of the nine areas</h2>
          <p>{held ? 'The lighter part of the overall bar is what the follow-up answers can add.' : 'One star for every 20 points.'}</p></div>
        {areasLink && <Link className="text-btn" to={pathOf('areas')}>Open the areas</Link>}
      </div>
      <div className="v5-gx">
        <div className="v5-gx-row head"><div className="l" /><div className="b bands">
          {v.levels.map((l, i) => <div key={l.name} className={i === v.level_index ? 'on' : ''}><strong>{l.name}</strong><span>{l.from} to {l.to ?? 100}</span></div>)}
        </div><div className="n" /></div>
        <div className="v5-gx-row all">
          <div className="l"><strong>Overall</strong><span>All nine areas together</span></div>
          <div className="b"><BarV5 score={v.score} extra={held ? v.held_points : 0} big />
            <div className="v5-note">{held ? `About ${v.held_whole} point${v.held_whole === 1 ? '' : 's'} held for your follow-up answers` : toNext}</div></div>
          <div className="n">{v.confirmed_whole}{held && <span className="plus">+{v.held_whole}</span>}</div>
        </div>
        {v.cards.map((a) => (
          <div className="v5-gx-row" key={a.code}>
            <div className="l"><strong>{a.name}</strong><span>{a.definition}</span></div>
            <div className="b"><BarV5 score={a.score} /></div>
            <div className="n">{round(a.score)}</div>
          </div>
        ))}
      </div>
    </section>
  );
}

export function NextLevelV5({ v }: { v: ScreenView }) {
  if (!v.level.next) return null;
  const e = v.executive;
  if (e && e.priorities.length && e.next_tier) {
    return (
      <section className="v5-road">
        <h2>{label('path_to_next', { tier: v.level.next })}</h2>
        <p>{label('next_tier_line', { tier: e.next_tier, start: e.next_from ?? '', word: v.institution_word })}</p>
        <ol className="v5-prio">{e.priorities.map((p) => <li key={p.text}>{p.text}</li>)}</ol>
        <p className="muted">{label('foundations_line', { word: v.institution_word, score: e.basics_whole })}</p>
      </section>
    );
  }
  return (
    <section className="v5-road">
      <h2>{label('path_to_next', { tier: v.level.next })}</h2>
      {/* The v6 wording (1 Dec 2026), as the reports print it, for a result without the executive summary. */}
      <p>{label('foundations_line', { word: v.word_title || v.institution_word, score: v.basics.whole })}
        {v.basics.reaches_next ? ` That is ${v.basics.level}.`
          : ` To reach ${v.level.next}, the requirements that show them in use are needed as well.`}
        {' '}The foundational requirements are the first two in each indicator: those that show a thing has been set up.</p>
    </section>
  );
}

export function WhereToStartV5({ v }: { v: ScreenView }) {
  // With the executive summary, the first step on each priority (30 Nov 2026); else the weakest areas' steps.
  const fromSummary = (v.executive?.priorities || []).filter((p) => p.step)
    .map((p) => ({ ...(p.step as ScreenStep), area: p.area, area_code: p.area_code }));
  if (fromSummary.length) {
    return (
      <section className="v5-start">
        <h2>{label('where_to_start')}</h2>
        <div className="v5-start-grid">
          {fromSummary.map((s, i) => (
            <Link key={`${s.area_code}-${i}`} className="v5-start-card" to={resultsLink(s.area_code || "")}>
              <div className="v5-start-top"><b>{i + 1}</b>{s.kind && <span className="v5-kind">{s.kind}</span>}</div>
              <strong>{s.title}</strong>
              {s.builds_on && <p>Builds on {s.builds_on.replace(/^Nothing/, 'nothing')}.</p>}
              <span className="v5-area">{s.area}</span>
            </Link>
          ))}
        </div>
      </section>
    );
  }
  if (!v.start_here.length) return null;
  return (
    <section className="v5-start">
      <h2>{label('where_to_start')}</h2>
      <p className="muted">{label('where_to_start_note')}</p>
      <div className="v5-start-grid">
        {v.start_here.map((s, i) => (
          <Link key={s.area_code} className="v5-start-card" to={resultsLink(s.area_code || "")}>
            <div className="v5-start-top"><b>{i + 1}</b>{s.kind && <span className="v5-kind">{s.kind}</span>}</div>
            <strong>{s.title}</strong>
            {s.builds_on && <p>Builds on {s.builds_on.replace(/^Nothing/, 'nothing')}.</p>}
            <span className="v5-area">{s.area}</span>
          </Link>
        ))}
      </div>
    </section>
  );
}

export function StepV5({ s, stage1 }: { s: ScreenStep; stage1: boolean }) {
  return (
    <div className="v5-step">
      <div className="v5-step-t">{s.kind && <span className="v5-kind dark">{s.kind}</span>}<strong>{s.title}</strong></div>
      <dl>
        {s.builds_on && <div><dt>Builds on</dt><dd>{s.builds_on}{s.start && stage1 ? '. If you already have this, send the document with your follow-up answers.' : ''}</dd></div>}
        {s.lead && <div><dt>Lead</dt><dd>{s.lead}</dd></div>}
        <div><dt>Done when</dt><dd>{s.done_when_text}</dd></div>
      </dl>
    </div>
  );
}

const STATUS: Record<string, string> = { shown: status('shown'), partly: status('partly'), missing: status('missing') };

export function Practice({ p, stage1, followUp }: { p: ScreenPractice; stage1: boolean; followUp?: string }) {
  // The page cites the documents as the detailed report does (26 Nov); the passage behind a finding is one click away.
  const [passage, setPassage] = useState(false);
  const where = plainSource(p.evidence_in?.length ? p.evidence_in.join('; ') : p.source);
  // Several pages can be cited and one passage shown: the button names the page it shows (Results-13).
  const quoteFrom = plainSource(p.source);
  const several = !!p.quote && !!quoteFrom && where !== quoteFrom;
  return (
    <div className="v5-prow">
      <i className={`v5-mk ${p.status}`} aria-hidden="true" />
      <div>
        <div className="v5-ps"><strong>{p.label_short}</strong><span className={`v5-st ${p.status}`}>{p.label === 'Not started' ? 'Not started' : STATUS[p.status]}</span></div>
        <p><em>Expected standard</em> {p.looked_for}</p>
        {p.found && <p><em>Finding</em> {p.found}</p>}
        {/* Results-2 (4 Dec 2026): for a requirement partly in place the writer gives only what is missing. */}
        {p.why && <p><em>What is missing</em> {p.why}</p>}
        {where && (
          <p className="v5-ev"><em>Source</em> {where}
            {p.quote && <button type="button" className="text-btn v5-passage" aria-expanded={passage} onClick={() => setPassage(!passage)}>
              {passage ? 'Hide the passage' : several ? `Show the passage from ${quoteFrom}` : 'Show the passage'}</button>}
          </p>
        )}
        {passage && p.quote && <p className="v5-q">“{p.quote}” <small>{quoteFrom}</small></p>}
        {p.status === 'missing' && p.records && <p><em>Records that would show it</em> {p.records}</p>}
        {followUp && <p><Link className="text-btn v5-fu" to={followUp}>Answer this in the follow-up questions</Link></p>}
        {stage1 && p.follow_up && <p><em>To be confirmed</em> {p.follow_up}</p>}
        {p.status !== 'shown' && (p.next_step || p.done_when) && <p><em>Recommended</em> {p.next_step || `Complete when ${p.done_when.charAt(0).toLowerCase()}${p.done_when.slice(1)}`}</p>}
      </div>
    </div>
  );
}
