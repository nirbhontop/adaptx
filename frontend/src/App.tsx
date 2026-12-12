import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import AnalysisDetail from "./pages/AnalysisDetail";
import Analyses from "./pages/Analyses";
import Assistant from "./pages/Assistant";
import Dashboard from "./pages/Dashboard";
import Evidence from "./pages/Evidence";
import Graph from "./pages/Graph";
import Landing from "./pages/Landing";
import Methods from "./pages/Methods";
import NewAnalysis from "./pages/NewAnalysis";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route element={<Layout />}>
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/analyses" element={<Analyses />} />
        <Route path="/analyses/new" element={<NewAnalysis />} />
        <Route path="/analyses/:id" element={<AnalysisDetail />} />
        <Route path="/evidence" element={<Evidence />} />
        <Route path="/graph" element={<Graph />} />
        <Route path="/assistant" element={<Assistant />} />
        <Route path="/methods" element={<Methods />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
