import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import AnalysisDetail from "./pages/AnalysisDetail";
import Analyses from "./pages/Analyses";
import Assistant from "./pages/Assistant";
import Dashboard from "./pages/Dashboard";
import Evidence from "./pages/Evidence";
import Graph from "./pages/Graph";
import Methods from "./pages/Methods";
import NewAnalysis from "./pages/NewAnalysis";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<Dashboard />} />
        <Route path="/analyses" element={<Analyses />} />
        <Route path="/analyses/new" element={<NewAnalysis />} />
        <Route path="/analyses/:id" element={<AnalysisDetail />} />
        <Route path="/evidence" element={<Evidence />} />
        <Route path="/graph" element={<Graph />} />
        <Route path="/assistant" element={<Assistant />} />
        <Route path="/methods" element={<Methods />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
