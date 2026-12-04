import { Link } from 'react-router-dom';
import { PageHeading } from '../components/ui';
import { pathOf } from '../navigation';
import type { PageKey } from '../utils/access';
import { LEVELS, status, STATUS_MEANINGS, TIERS } from '../utils/glossary';

/**
 * Help (3 Dec 2026): how the assessment works, for someone who has never seen it (Harsha: "someone who doesn't
 * understand our tool at all and how we do the audit can actually understand the results"). Replaces six cards of
 * placeholder text ("Conditions, scores, confidence and eligibility"). Every term the result pages use is explained
 * here once, in the words those pages use (the glossary).
 */
const STEPS: [string, string][] = [
  ['Set up', 'InGage sets up the institution and the people taking part.'],
  ['Documents', 'The institution sends its documents: the self-study report, annual quality reports, policies, minutes, syllabi and the like.'],
  ['Stage 1 result', 'InGage reads every page and looks for each requirement in the documents. The result shows what was found, pillar by pillar.'],
  ['Follow-up questions', 'Questions about what the documents did not show clearly. An answer counts only when a document supports it, and an answer can lower a score as well as raise it.'],
  ['Final result', 'The rating, the two reports and the plan, once the questions are closed.'],
];

const LINKS: [string, string, PageKey][] = [
  ['Your documents', 'Send documents and see what was read from them.', 'uploads'],
  ['Follow-up questions', 'Answer the questions, with a document for each answer.', 'questionnaire'],
  ['The plan', 'Choose a time scale and see the work, pillar by pillar.', 'plan'],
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
          <p>Nine <strong>pillars</strong> of AI readiness, such as leadership, responsible use, teaching and data. Each
            pillar has four <strong>indicators</strong>, and each indicator six <strong>requirements</strong>: 216 in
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
          <h2>The score and the rating tiers</h2>
          <p>Each pillar is scored out of 100 from its requirements; the overall score combines the nine pillars. The score
            places the institution in one of five rating tiers.</p>
          <dl className="help-terms">
            {TIERS.map((t, i) => (
              <div key={t.name}><dt>{t.name} ({t.from} to {TIERS[i + 1] ? TIERS[i + 1].from - 1 : 100})</dt><dd>{t.meaning}</dd></div>
            ))}
          </dl>
        </section>

        <section className="surface surface-pad">
          <h2>The plan, and how its work comes to count</h2>
          <p>The plan sets out the work in every pillar, on three time scales. The institution chooses one; the choice
            decides which tasks Goals and tasks tracks, and stays fixed until the next assessment.</p>
          <p>Completing a task does not change the score. Each step names a record to keep: when the next assessment
            reads those records, the requirements they show count.</p>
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
