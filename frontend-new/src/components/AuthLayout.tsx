import type { ReactNode } from 'react';
import ingageLogo from '../assets/ingage-logo-mark.png';
import { PILLARS as PILLAR_NAMES } from '../utils/glossary';

/**
 * The signed-out pages (sign in, password reset, account activation): the journey on the left, the page's card
 * on the right. Content describes what the product does; nothing here is a figure the platform cannot show.
 */
const STEPS = [
  ['Set up', 'The institution and the people taking part'],
  ['Documents', 'Send the documents the assessment reads'],
  // Sign-in-2 (4 Dec 2026): the Stage 1 result already has a rating, two reports and a plan.
  ['Stage 1 result', 'Your rating, reports and plan, from the documents alone'],
  ['Follow-up questions', 'Answer, with a document for each answer'],
  ['Final result', 'The same, confirmed by your answers'],
] as const;

/** The nine pillars, as the result and the reports name them (glossary_v1.json): one vocabulary from sign-in on
 * (3 Dec 2026: the sign-in page had the earlier "AI-QIF" pillar names, "CRI" and "maturity level"). */
const PILLARS = Object.values(PILLAR_NAMES);

export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="auth-page">
      <div className="auth-grid">
        <section className="auth-intro" aria-labelledby="auth-heading">
          <img className="auth-logo" src={ingageLogo} alt="InGage" />
          <span className="eyebrow">AI readiness assessment</span>
          <h1 id="auth-heading">How ready is your institution for AI?</h1>
          <p className="auth-lead">InGage reads your institution's documents, rates its AI readiness in nine pillars, and
            sets out a plan to reach the next rating tier.</p>

          <ol className="auth-steps" aria-label="The journey">
            {STEPS.map(([name, text], i) => (
              <li key={name}>
                <b aria-hidden="true">{i + 1}</b>
                <span>{name}</span>
                <small>{text}</small>
              </li>
            ))}
          </ol>

          <div className="auth-pillars">
            <span className="eyebrow">The nine pillars</span>
            <ul>{PILLARS.map((p) => <li key={p}>{p}</li>)}</ul>
          </div>
          <p className="auth-foot">AI-READY by InGage.</p>
        </section>

        <section className="auth-card-col">{children}</section>
      </div>
    </div>
  );
}

/** The white card on the right, shared by every signed-out page. */
export function AuthCard({ title, lead, children, note }: { title: string; lead: string; children: ReactNode; note?: ReactNode }) {
  return (
    <div className="auth-card">
      <h2>{title}</h2>
      <p className="auth-card-lead">{lead}</p>
      {children}
      {note && (
        <p className="auth-note">
          <svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true" focusable="false">
            <path fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"
              d="M6 11h12v9H6zM8 11V8a4 4 0 0 1 8 0v3" />
          </svg>
          {note}
        </p>
      )}
    </div>
  );
}

/** Arrow used on the primary button of each card. */
export function ArrowRight() {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" focusable="false">
      <path fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" d="M5 12h14M13 6l6 6-6 6" />
    </svg>
  );
}
