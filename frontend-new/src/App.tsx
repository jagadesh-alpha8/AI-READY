import type { ReactNode } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { SprintProvider } from './context/SprintContext';
import { WorkspaceShell } from './workspace/WorkspaceShell';
import { Empty, Loading, PageLink } from './components/ui';
import { DEMO_MODE } from './config/env';
import { pageGate, type PageKey } from './utils/access';
import { pathOf, PATHS } from './navigation';
import { useLocation } from 'react-router-dom';

import { Login } from './pages/Login';
import { ActivateAccount, ResetPassword } from './pages/AccountLinks';
import { Onboarding } from './pages/Onboarding';
import { Profile } from './pages/Profile';
import { SprintSetup } from './pages/SprintSetup';
import { DataRequests } from './pages/DataRequests';
import { AssignedRequests } from './pages/AssignedRequests';
import { Uploads } from './pages/Uploads';
import { EvidenceIntelligence } from './pages/EvidenceIntelligence';
import { EvidenceReview } from './pages/EvidenceReview';
import { Assessment } from './pages/Assessment';
import { BenchmarkComparison } from './pages/BenchmarkComparison';
import { GapAnalysis } from './pages/GapAnalysis';
import { TransformationPlan } from './pages/TransformationPlan';
import { GoalsTasks } from './pages/GoalsTasks';
import { Reports } from './pages/Reports';
import { Advisor } from './pages/Advisor';
import { Compliance } from './pages/Compliance';
import { Team } from './pages/Team';
import { Settings } from './pages/Settings';
import { Help } from './pages/Help';
import { BackendStatus } from './pages/BackendStatus';
import { SetupGuide } from './pages/SetupGuide';
import { ProcessingControl } from './pages/ProcessingControl';
import { Verification } from './pages/Verification';
import { AIQIFTagging } from './pages/AIQIFTagging';
import { BaselineApproval } from './pages/BaselineApproval';
import { Questionnaire, SendMissed } from './pages/Questionnaire';
import { RecommendedActions } from './pages/RecommendedActions';
import { PlanComparison } from './pages/PlanComparison';
import { Institutions } from './pages/Institutions';
import { AssessmentSetup } from './pages/AssessmentSetup';
import { BenchmarkLibrary } from './pages/BenchmarkLibrary';
import { ReadinessAreas } from './workspace/ReadinessAreas';
import { OverviewPage } from './workspace/OverviewPage';
import { ResultsSummary } from './workspace/ResultsSummary';
import { PathwayPage } from './workspace/PathwayPage';
import { AssessmentPage } from './workspace/AssessmentPage';
import { PacePage } from './workspace/PacePage';
import { AnswersPage } from './workspace/AnswersPage';

const PAGES: Record<PageKey, () => JSX.Element> = {
  overview: OverviewPage,
  onboarding: Onboarding,
  profile: Profile,
  sprint: SprintSetup,
  requests: DataRequests,
  uploads: Uploads,
  evidence: EvidenceIntelligence,
  review: EvidenceReview,
  assessment: DEMO_MODE ? AssessmentPage : Assessment,
  benchmark: BenchmarkComparison,
  gaps: GapAnalysis,
  cri: ResultsSummary,
  pathway: PathwayPage,
  plan: DEMO_MODE ? PacePage : TransformationPlan,
  goals: GoalsTasks,
  reports: Reports,
  copilot: Advisor,
  compliance: Compliance,
  team: Team,
  benchmarkstudio: BenchmarkLibrary,
  admin: Settings,
  help: Help,
  apistatus: BackendStatus,
  guide: SetupGuide,
  processing: ProcessingControl,
  verification: Verification,
  aiqif: AIQIFTagging,
  baseline: BaselineApproval,
  questionnaire: Questionnaire,
  answers: AnswersPage,
  missed: SendMissed,
  assigned: AssignedRequests,
  // Steps is the top of Your plan since 4 Dec 2026 (Q5): its address opens the plan.
  actions: DEMO_MODE ? StepsMoved : RecommendedActions,
  plancompare: PlanComparison,
  institutions: Institutions,
  assessmentsetup: AssessmentSetup,
  areas: ReadinessAreas,
};

function Protected({ page, children }: { page: PageKey; children: ReactNode }) {
  const { user, loading } = useAuth();
  // The page's rule (utils/access.ts PAGE_ROLES) decides before the page renders, so a typed address, a reload or a
  // link all get the same answer, and a page's own requests never start for a role that cannot see it.
  const gate = pageGate(user, loading, page, DEMO_MODE);
  if (gate === 'loading') return <div className="fullscreen"><Loading label="Signing in…" /></div>;
  if (gate === 'login') return <Navigate to="/login" replace />;
  return (
    <WorkspaceShell page={page}>
      {gate === 'show' ? children : (
        <Empty title="No access" action={<PageLink to="overview">Back to overview</PageLink>}>
          Your role does not include this screen.
        </Empty>
      )}
    </WorkspaceShell>
  );
}

function StepsMoved() {
  return <Navigate to={pathOf('plan')} replace />;
}

function OldAddress({ to }: { to: string }) {
  const { search, hash } = useLocation();
  return <Navigate to={`${to}${search}${hash}`} replace />;
}

function LoginRoute() {
  const { user, loading } = useAuth();
  if (loading) return <div className="fullscreen"><Loading /></div>;
  return user ? <Navigate to="/" replace /> : <Login />;
}

export function App() {
  return (
    <AuthProvider>
      <SprintProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginRoute />} />
            {/* Public pages the backend's emails link to (not in the menu). */}
            <Route path="/reset-password" element={<ResetPassword />} />
            <Route path="/activate-account" element={<ActivateAccount />} />
            {(Object.keys(PAGES) as PageKey[]).map((key) => {
              const Page = PAGES[key];
              return <Route key={key} path={pathOf(key)} element={<Protected page={key}><Page /></Protected>} />;
            })}
            {/* The old addresses (before 4 Dec 2026) open the same pages, with their query kept. */}
            {(Object.keys(PATHS) as PageKey[]).filter((key) => PATHS[key] !== `/${key}` && key !== 'overview').map((key) => (
              <Route key={`old-${key}`} path={`/${key}`} element={<OldAddress to={pathOf(key)} />} />
            ))}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </SprintProvider>
    </AuthProvider>
  );
}
