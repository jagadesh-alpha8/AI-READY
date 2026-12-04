/**
 * The website's pieces in the v6 layout (mock v6, approved 1 Dec 2026), drawn from the same view as the reports
 * (presentation.for_screens): the title, the score on the five-tier scale, the key findings, the nine pillars numbered
 * 1 to 9, the path to the next rating tier, the pillar block and the step paragraph. Interface text (headings,
 * buttons) may address the reader; any block that shows a finding is the report's, in the third person.
 */
import { Link } from 'react-router-dom';
import { pathOf, resultsLink } from '../navigation';
import type { ScreenCard, ScreenStep, ScreenView } from '../types/capability';
import { label } from '../utils/glossary';
import { asName } from '../utils/lines';
import { countLine, plainSource } from '../utils/practices';

export const round = (n: number | null | undefined) => Math.round(n ?? 0);
const clamp = (n: number) => Math.max(0, Math.min(100, n));
const cap = (s: string) => (s ? s[0].toUpperCase() + s.slice(1) : s);
const stop = (s: string) => (s && !/[.!?]$/.test(s.trim()) ? `${s.trim()}.` : s);

/** The nine pillars in their order, 1 to 9 (an older result without numbers keeps its own order). */
export function inOrder(cards: ScreenCard[]) {
  return cards.some((c) => c.number) ? [...cards].sort((a, b) => (a.number ?? 0) - (b.number ?? 0)) : cards;
}

/** A bar on the 0-100 scale: evidenced in dark green; what follow-up can add as a hollow end (Stage 1 only). */
export function BarV6({ score, extra = 0 }: { score: number; extra?: number }) {
  const s = clamp(score);
  const w = Math.max(0, Math.min(100 - s, extra));
  return (
    <div className="v6-bar" aria-hidden="true">
      <b style={{ width: `${s}%` }} />
      {w >= 0.5 && <i style={{ left: `${s}%`, width: `${w}%` }} />}
    </div>
  );
}

/** Five marks for the rating tier, the current one and those below filled. */
export function TierMarks({ index }: { index: number }) {
  return <span className="v6-marks" aria-hidden="true">{[0, 1, 2, 3, 4].map((i) => <i key={i} className={i <= index ? 'on' : ''} />)}</span>;
}

/** The pillar's practices at a glance: evidenced, partly evidenced, not evidenced. */
export function PracticeStrip({ a }: { a: ScreenCard }) {
  if (a.in_place === undefined) return null;
  const total = a.requirements ?? 24;
  const partly = a.partly ?? 0;
  const none = a.not_evidenced ?? Math.max(0, total - a.in_place - partly);
  return (
    <div className="v6-strip">
      <span className="ticks" aria-hidden="true">
        {Array.from({ length: a.in_place }, (_, i) => <i key={`e${i}`} className="e" />)}
        {Array.from({ length: partly }, (_, i) => <i key={`p${i}`} className="p" />)}
        {Array.from({ length: none }, (_, i) => <i key={`n${i}`} />)}
      </span>
      <span>Of {total} requirements: {countLine(a.in_place, partly, none)}</span>
    </div>
  );
}

/** Where the score's marker sits on the 0-100 axis: at the score, but never on a tier line itself, so the reader can
 * see which band it is in (Overview-4, 4 Dec 2026). */
export function markerAt(v: Pick<ScreenView, 'confirmed_whole' | 'levels' | 'level_index'>): number {
  const tier = v.levels[v.level_index];
  const from = tier?.from ?? 0;
  const to = tier?.to ?? 100;
  return clamp(Math.min(Math.max(v.confirmed_whole, from + 1), to - 0.5));
}

/** Q1 (4 Dec 2026): at Stage 1, a sentence beside the rating when the score is within two points of a tier line, since
 * the follow-up answers can move it either way. Null otherwise, and always null for a final result. */
export function boundaryLine(v: Pick<ScreenView, 'stage1' | 'confirmed_whole' | 'levels' | 'level_index'>): string | null {
  if (!v.stage1) return null;
  const s = v.confirmed_whole;
  const tier = v.levels[v.level_index];
  const below = v.levels[v.level_index - 1];
  const above = v.levels[v.level_index + 1];
  if (!tier) return null;
  if (below && s - tier.from <= 2) {
    return `${s} is ${s === tier.from ? 'the first point' : 'just inside'} of ${tier.name}, close to the line with ${below.name}. The follow-up answers can move the score either way, so the final result settles the tier.`;
  }
  if (above && above.from - s <= 2) {
    return `${s} is close to the next rating tier, ${above.name}, which begins at ${above.from}. The final result settles the tier.`;
  }
  return null;
}

/** The governing sentence as the page's title. */
export function TitleV6({ v, kicker }: { v: ScreenView; kicker: string }) {
  return (
    <header className="v6-title">
      <div className="v6-kicker">{kicker}</div>
      <h2>{v.title || v.executive?.governing || `Rated ${v.level.name}, at ${v.confirmed_whole} out of 100.`}</h2>
    </header>
  );
}

/** The score, and the five rating tiers as the axis of its bar, each with its definition. */
export function ScaleV6({ v }: { v: ScreenView }) {
  const held = v.stage1 && v.held_whole > 0;
  const boundary = boundaryLine(v);
  return (
    <section className="v6-rating" aria-label="The rating">
      <div className="num">
        <div className="big">{v.confirmed_whole}<small>out of 100</small></div>
        <div className="tier">{v.level.name}</div>
        {boundary && <p className="more v6-boundary">{boundary}</p>}
        <p className="more">{held ? `Answers to the follow-up questions, with a document for each, can add up to ${v.held_whole} point${v.held_whole === 1 ? '' : 's'}.`
          : v.stage1 ? 'Stage 1 result, from the documents alone.' : 'Final result, after the follow-up questions.'}</p>
      </div>
      <div className="v6-scale">
        <div className="axis"><b style={{ width: `${clamp(v.score)}%` }} />{held && <i style={{ left: `${clamp(v.score)}%`, width: `${clamp(v.held_points)}%` }} />}
          {/* The number on the marker, inside its own band even on a boundary (Overview-4). */}
          <span className="v6-marker" style={{ left: `${markerAt(v)}%` }}>{v.confirmed_whole}</span></div>
        <div className="cells">
          {v.levels.map((l, i) => (
            <div key={l.name} className={`cell${i === v.level_index ? ' on' : ''}`}>
              <div className="n">{l.name}</div><div className="r">{l.from} to {l.to ?? 100}</div><p>{l.meaning}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

export function FindingsV6({ v }: { v: ScreenView }) {
  const e = v.executive;
  const findings = e?.finding_refs?.length ? e.finding_refs : (e?.findings || []).map((text) => ({ text, pillars: '' }));
  if (!findings.length) return null;
  return (
    <section className="v6-findings" aria-label={label('key_findings')}>
      <div className="v6-kicker">{label('key_findings')}</div>
      <div className="row">
        {findings.map((f, i) => (
          <div key={i} className="finding"><b>{i + 1}</b><p>{f.text}</p>{f.pillars && <small>{f.pillars}</small>}</div>
        ))}
      </div>
    </section>
  );
}

/** The nine pillars, numbered, on one 0-100 scale with the tiers as columns. A screen has no exhibit numbers (those are
 * the PDF's), and no per-pillar follow-up figures: what follow-up can add is said once, beside the overall score
 * (3 Dec 2026, Harsha: "why does it say +3 for each pillar?"). */
export function PillarChartV6({ v, link = true }: { v: ScreenView; link?: boolean }) {
  return (
    <section className="v6-exhibit" aria-label="The nine pillars">
      <div className="v6-kicker">The nine pillars</div>
      <div className="v6-ex-h"><span className="t">{v.tier_spread || 'The nine pillars'}</span>
        {link && <Link className="text-btn" to={pathOf('areas')}>Open the pillars</Link>}</div>
      <div className="v6-chart">
        <div className="crow head"><span className="no" /><span className="nm">Pillar</span>
          <span className="bars">{v.levels.map((l) => <span key={l.name}>{l.name}</span>)}</span><span className="sc">Score</span><span className="tr">Rating tier</span></div>
        {inOrder(v.cards).map((a) => (
          <Link key={a.code} className="crow" to={resultsLink(a.code)}>
            <span className="no">{a.number}</span><span className="nm">{a.name}</span>
            <span className="bars"><BarV6 score={a.score} /></span>
            <span className="sc">{round(a.score)}</span>
            <span className="tr">{a.level}</span>
          </Link>
        ))}
      </div>
      <p className="v6-src">Each score is out of 100 and counts what the documents show.{v.stage1 && v.held_whole > 0
        ? ' At Stage 1, part of the credit for each requirement in place is held until the follow-up answers confirm it, so a pillar with every requirement in place scores below 100 until then.' : ''} Select a pillar to see what was found.</p>
    </section>
  );
}

/** A step's "Done when" lines: one per practice (the server's done_when list), else the older joined line. */
export function doneLines(s: Pick<ScreenStep, 'done_when' | 'done_when_text'>): string[] {
  const lines = (s.done_when || []).filter(Boolean);
  return lines.length ? lines : (s.done_when_text ? [s.done_when_text] : []);
}

/** A step on a screen (3 Dec 2026): the action as its title, then labelled rows: what it builds on, who should lead
 * it, and when it is done. A screen is used, not read: never the report's paragraph with "Lead:" inside it.
 * showTitle false: the title is printed by the caller (a priority's first step). */
export function StepRows({ s, showTitle = true }: { s: ScreenStep; showTitle?: boolean }) {
  const builds = s.builds_on && !s.start ? s.builds_on : '';
  return (
    <div className="v6-step">
      {showTitle && <p className="v6-step-title">{stop(cap(s.title))}</p>}
      <dl className="v6-step-rows">
        {builds && <div className="row"><dt>Builds on</dt><dd>{asName(builds)}</dd></div>}
        {s.lead && <div className="row"><dt>Suggested lead</dt><dd>{asName(s.lead)}</dd></div>}
        {/* One "Done when" row, a line per requirement (4 Dec 2026), not the label repeated on every line. */}
        {doneLines(s).length > 0 && <div className="row"><dt>Done when</dt><dd>{doneLines(s).length === 1 ? stop(cap(doneLines(s)[0]))
          : <ul className="done-list">{doneLines(s).map((line, i) => <li key={i}><span>{stop(cap(line))}</span></li>)}</ul>}</dd></div>}
      </dl>
    </div>
  );
}

const numberOf = (v: ScreenView, code: string) => v.cards.find((c) => c.code === code)?.number ?? '';

/** The path to the next rating tier: the three priorities beside the first step on each, then the other pillars' steps. */
export function PathV6({ v, full = false }: { v: ScreenView; full?: boolean }) {
  const e = v.executive;
  if (!v.level.next || !e?.priorities.length) return null;
  const first = new Set(e.priorities.filter((p) => p.step).map((p) => p.area_code));
  const others = inOrder(v.cards).filter((a) => a.step && !first.has(a.code));
  return (
    <section className="v6-path" aria-label={label('path_to_next')}>
      <h2 className="v6-h">{label('priorities_title', { count: v.priorities_lead || `${['No', 'One', 'Two', 'Three'][e.priorities.length] ?? 'The'} priorit${e.priorities.length === 1 ? 'y comes' : 'ies come'}`, word: v.word_title || v.institution_word })}</h2>
      <p className="muted">{label('priorities_lede', { tier: v.level.next, start: e.next_from ?? '' })}</p>
      <div className="v6-prio">
        {e.priorities.map((p, i) => (
          <div key={i} className="prow">
            <b className="n">{i + 1}</b>
            <div className="p">{p.title ? <><p>{p.title}</p><p className="gap">{p.text}</p></> : <p>{p.text}</p>}{/* Each priority opens its pillar (Overview-6). */}
              <small><Link to={resultsLink(p.area_code)}>Pillar {p.number || numberOf(v, p.area_code)} · {p.area}</Link></small></div>
            <div className="s">{p.step && <>
              <div className="v6-kicker g">First step</div>
              <p><strong>{stop(cap(p.step.title))}</strong></p>
              {full ? <StepRows s={p.step} showTitle={false} /> : p.step.lead && <small>Suggested lead: {asName(p.step.lead)}</small>}
            </>}</div>
          </div>
        ))}
      </div>
      <p className="muted v6-note">{label('foundations_line', { word: v.word_title || v.institution_word, score: e.basics_whole })}</p>
      {!full && <p className="v6-plan-link"><Link className="btn" to={pathOf('plan')}>See the full plan</Link></p>}
      {others.length > 0 && (
        <>
          <div className="v6-kicker">{label('other_steps')}</div>
          <div className="v6-others">
            {others.map((a) => (
              <div key={a.code} className="orow"><b>{a.number}</b><span className="nm">{a.name}</span>
                <span className="st">{full && a.step ? <StepRows s={a.step} /> : a.step?.title}</span></div>
            ))}
          </div>
        </>
      )}
    </section>
  );
}

/** One pillar as the leadership report prints it: number, name, practices, score and tier, its conclusion, verdict,
 * strengths beside gaps, and the recommended next step. */
export function PillarHeadV6({ a }: { a: ScreenCard; stage1?: boolean }) {
  return (
    <div className="v6-phead">
      <b className="gut">{a.number}</b>
      <div className="pt"><strong>{a.name}</strong><span className="df">{a.definition}</span><PracticeStrip a={a} /></div>
      <div className="pr"><div className="sc">{round(a.score)}<small>out of 100</small></div>
        <div className="tn"><TierMarks index={a.level_index} /><span>{a.level}</span></div></div>
    </div>
  );
}

export function PillarBodyV6({ a }: { a: ScreenCard }) {
  const c = a.card;
  return (
    <div className="v6-pbody">
      {c.lead && <h3 className="v6-hl">{c.lead}</h3>}
      {c.verdict && <p className="v6-vd">{c.verdict}</p>}
      <div className="v6-sg">
        <div><div className="v6-kicker">{c.strengths_title}</div>
          {c.strengths.length ? <ul>{c.strengths.map((x, i) => <li key={i}>{x.text}{x.source && <cite> {plainSource(x.source)}</cite>}</li>)}</ul>
            : <p className="muted">Nothing yet in the documents submitted.</p>}</div>
        <div><div className="v6-kicker">{label('gaps')}</div>
          {c.gaps.length ? <ul>{c.gaps.map((g, i) => <li key={i}>{g}</li>)}</ul> : <p className="muted">Every requirement in this pillar is in place.</p>}</div>
      </div>
      {a.step && <div className="v6-rec"><div className="v6-kicker g">{label('recommended_step')}</div><StepRows s={a.step} /></div>}
    </div>
  );
}
