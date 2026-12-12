import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import { LoadingState } from "./components/ui";
import { AuthProvider, useAuth } from "./lib/auth";
import Assessments from "./pages/Assessments";
import AssessmentWorkspace from "./pages/AssessmentWorkspace";
import Dashboard from "./pages/Dashboard";
import EvidenceExplorer from "./pages/EvidenceExplorer";
import Login from "./pages/Login";
import Methods from "./pages/Methods";
import NewAssessment from "./pages/NewAssessment";
import NotFound from "./pages/NotFound";
import Reports from "./pages/Reports";

const GraphExplorer = lazy(() => import("./pages/GraphExplorer"));
const ScenarioLab = lazy(() => import("./pages/ScenarioLab"));
const ReportView = lazy(() => import("./pages/ReportView"));
const Validation = lazy(() => import("./pages/Validation"));

function Lazy({ children }: { children: React.ReactNode }) {
  return <Suspense fallback={<LoadingState label="Loading module" rows={5} />}>{children}</Suspense>;
}

function Shell() {
  const { loading, enabled, user } = useAuth();

  if (loading) {
    return (
      <div className="mx-auto max-w-[900px] px-6 py-16">
        <LoadingState label="Checking session" rows={3} />
      </div>
    );
  }

  if (enabled && !user) {
    return <Login />;
  }

  return (
    <Routes>
      <Route path="/" element={<Navigate to="/dashboard" replace />} />
      <Route element={<Layout />}>
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/assessments" element={<Assessments />} />
        <Route path="/assessments/new" element={<NewAssessment />} />
        <Route path="/assessments/:id" element={<AssessmentWorkspace />} />
        <Route
          path="/graph"
          element={
            <Lazy>
              <GraphExplorer />
            </Lazy>
          }
        />
        <Route
          path="/scenario-lab"
          element={
            <Lazy>
              <ScenarioLab />
            </Lazy>
          }
        />
        <Route path="/evidence" element={<EvidenceExplorer />} />
        <Route
          path="/validation"
          element={
            <Lazy>
              <Validation />
            </Lazy>
          }
        />
        <Route path="/reports" element={<Reports />} />
        <Route
          path="/reports/:id"
          element={
            <Lazy>
              <ReportView />
            </Lazy>
          }
        />
        <Route path="/methods" element={<Methods />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <Shell />
    </AuthProvider>
  );
}
