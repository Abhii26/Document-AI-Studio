import { useState } from "react";
import { motion } from "framer-motion";
import AppLayout from "./layouts/AppLayout";
import { useTheme } from "./hooks/useApi";
import type { Page } from "./types";
import Dashboard from "./pages/Dashboard";
import Upload from "./pages/Upload";
import Documents from "./pages/Documents";
import HistoryPage from "./pages/History";
import HardwarePage from "./pages/Hardware";
import Models from "./pages/Models";
import SettingsPage from "./pages/Settings";

export default function App() {
  const [page, setPage] = useState<Page>("dashboard");
  const { dark, toggle } = useTheme();
  const views: Record<Page, JSX.Element> = {
    dashboard: <Dashboard go={setPage} />, upload: <Upload go={setPage} />, documents: <Documents go={setPage} />,
    history: <HistoryPage />, hardware: <HardwarePage />, models: <Models />, settings: <SettingsPage dark={dark} toggle={toggle} />,
  };
  return (
    <AppLayout page={page} setPage={setPage} dark={dark} toggle={toggle}>
      <motion.div key={page} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.18 }}>
        {views[page]}</motion.div>
    </AppLayout>
  );
}
