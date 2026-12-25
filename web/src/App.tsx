import AppLayout from "@/components/layout/AppLayout";
import DatasetsPage from "@/pages/DatasetsPage";
import GeneratePage from "@/pages/GeneratePage";
import SettingsPage from "@/pages/SettingsPage";
import TrainingPage from "@/pages/TrainingPage";
import { HashRouter, Navigate, Route, Routes } from "react-router-dom";

export default function App() {
  return (
    <HashRouter>
      <Routes>
        <Route element={<AppLayout />}>
          <Route path="/datasets" element={<DatasetsPage />} />
          <Route path="/training" element={<TrainingPage />} />
          <Route path="/generate" element={<GeneratePage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/datasets" replace />} />
        </Route>
      </Routes>
    </HashRouter>
  );
}
