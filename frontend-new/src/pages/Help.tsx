import { Link } from 'react-router-dom';
import { PageHeading } from '../components/ui';
import { pathOf } from '../navigation';
import type { PageKey } from '../utils/access';
import { LEVELS, status, STATUS_MEANINGS, TIERS } from '../utils/glossary';
import { FOLLOW_UP_ABOUT, HALF_PAIRS, PILLAR_SHARES, SCORE_BOX, SCORE_BOX_TITLE } from '../utils/wording';
import { Medal } from '../workspace/Medal';

/**
 * Help (3 Dec 2026): how the assessment works, for someone who has never seen it (Harsha: "someone who doesn't
 * understand our tool at all and how we do the audit can actually understand the results"). Replaces six cards of
 * placeholder text ("Conditions, scores, confidence and eligibility"). Every term the result pages use is explained
 * here once, in the words those pages use (the glossary).
 */
const STEPS: [string, string][] = [
  ['Set up', 'InGage sets up the institution and the people taking part.'],
  ['Documents', 'The institution sends its documents: the self-study report, annual quality reports, policies, minutes, syllabi and the like.'],
  ['Stage 1 result', 'InGage reads every page and looks for each requirement in the documents. The result shows what was found, area by area, with a rating, two reports and a plan, from the documents alone.'],
  ['Follow-up questions', `${FOLLOW_UP_ABOUT} An answer counts only when a document supports it.`],
  ['Final result', 'The same rating, reports and plan, confirmed by your answers.'],
];

/** Every tab a college can open, in a line each (Help-1, 4 Dec 2026). */
const TABS: [string, string][] = [
  ['Overview', 'The rating, the key findings, the nine areas and the three priorities, on one page.'],
  ['Institution', "Your institution's profile, and the people from your institution who can sign in."],
  ['Documents', 'The documents you sent, with a search across them.'],
  ['Assessment', 'The follow-up questions, your answers, and a way to send a document we missed.'],
  ['Results', 'Each area and its four indicators, each requirement with what was found and on which page, and the two reports as PDF files.'],
  ['Plan', 'Your plan for every area on the time scale you choose, the same tasks to assign and track in Goals and tasks, and a check of a plan of your own.'],
];

const LINKS: [string, string, PageKey][] = [
  ['Your documents', 'Send documents and see what was read from them.', 'uploads'],
  ['Follow-up questions', 'Answer the questions, with a document for each answer.', 'questionnaire'],
  ['Your plan', 'Choose a time scale and see the work, area by area.', 'plan'],
  ['People', 'Who in your institution can see and do what.', 'team'],
];

export function Help() {
  return (
    <>
      <PageHeading page="help" />
      <div className="help-page">
        <section className="surface surface-pad">
          <h2>How this assessment works</h2>
          <ol className="help-steps">
            {STEPS.map(([name, text]) => <li key={name}><strong>{name}.</strong> {text}</li>)}
          </ol>
        </section>

        <section className="surface surface-pad">
          <h2>What is assessed</h2>
          <p>Nine <strong>areas</strong> of AI readiness, such as leadership, responsible use, teaching and data. Each
            area has four <strong>indicators</strong>, and each indicator six <strong>requirements</strong>: 216 in
            all. A requirement is one thing an AI-ready institution does and can show on paper, for example "A person or
            office is responsible for personal or sensitive data the institution holds."</p>
          <p>A requirement counts only where a document shows it. Something the institution does but has not written down,
            or has not sent, is not counted.</p>
        </section>

        <section className="surface surface-pad">
          <h2>The three results a requirement can have</h2>
          <dl className="help-terms">
            {(['shown', 'partly', 'missing'] as const).map((k) => (
              <div key={k}><dt>{status(k)}</dt><dd>{STATUS_MEANINGS[k]}</dd></div>
            ))}
          </dl>
        </section>

        <section className="surface surface-pad">
          <h2>The three levels in each indicator</h2>
          <p>Each indicator's six requirements come in pairs, at three levels. The plan starts with the earliest level not
            yet in place.</p>
          <dl className="help-terms">
            {LEVELS.map((l) => <div key={l.key}><dt>{l.name}</dt><dd>Two requirements that show {l.gloss}.</dd></div>)}
          </dl>
        </section>

        <section className="surface surface-pad">
          {/* The scoring box, word for word from the how-the-score-works note (Global-1, -2; Help-1). */}
          <h2 id="score">{SCORE_BOX_TITLE}</h2>
          <ul className="help-score">{SCORE_BOX.map((line) => <li key={line}>{line}</li>)}</ul>
          <table className="help-shares">
            <thead><tr><th scope="col">Area</th><th scope="col">Share of the overall score</th></tr></thead>
            <tbody>{PILLAR_SHARES.map(([p, share]) => <tr key={p}><td>{p}</td><td>{share}</td></tr>)}</tbody>
          </table>
          <p className="muted">{HALF_PAIRS}</p>
          <h2 style={{ marginTop: 22 }}>The rating tiers</h2>
          <p>The overall score places the institution in one of five medal levels.</p>
          <dl className="help-terms help-medals">
            {TIERS.map((t, i) => (
              <div key={t.name}><Medal name={t.name} size={44} /><div><dt>{t.name} <small>{t.plain} · {t.from} to {TIERS[i + 1] ? TIERS[i + 1].from - 1 : 100}</small></dt>
                <dd>{t.meaning}</dd></div></div>
            ))}
          </dl>
        </section>

        <section className="surface surface-pad">
          <h2>The plan, and how its work comes to count</h2>
          <p>The plan sets out the work in every area, on three time scales. The institution chooses one; the choice
            decides which tasks Goals and tasks tracks, and stays fixed until the next assessment.</p>
          <p>Completing a task does not change the score. Each step names a record to keep: when the next assessment
            reads those records, the requirements they show count.</p>
        </section>

        <section className="surface surface-pad">
          <h2>Where to find each part</h2>
          <dl className="help-terms">
            {TABS.map(([name, text]) => <div key={name}><dt>{name}</dt><dd>{text}</dd></div>)}
          </dl>
        </section>

        <section className="surface surface-pad">
          <h2>What happens next, and when</h2>
          <p>The follow-up questions appear under Assessment once they have been prepared from your Stage 1 result.
            Answer what you can, with a document for each answer. When you have finished, the final result is prepared
            from your answers and the documents you sent, and appears on the Overview.</p>
          <p>The next assessment reads your documents afresh, including the records your plan's tasks produce. InGage
            starts it with you; six to twelve months after this one is a sensible interval.</p>
        </section>

        <section className="surface surface-pad">
          <h2>Who can see your institution's information</h2>
          <p>Only the people from your institution added under Institution › People, and the InGage team running the
            assessment. No other institution can see your documents, answers or result.</p>
        </section>

        <div className="feature-grid help-links">
          {LINKS.map(([title, text, page]) => (
            <Link key={title} to={pathOf(page)} className="feature-card">
              <h3>{title}</h3><p>{text}</p>
              <div className="feature-meta"><span /><b>Open →</b></div>
            </Link>
          ))}
        </div>
      </div>
    </>
  );
}
