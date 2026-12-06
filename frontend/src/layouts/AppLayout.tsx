import { ReactNode, useState } from "react";
import { LayoutDashboard, FilePlus2, Files, History, Cpu, Boxes, Settings, Moon, Sun, Menu, ScanText } from "lucide-react";
import type { Page } from "../types";

const NAV: { id: Page; label: string; icon: typeof Files }[] = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard }, { id: "upload", label: "New OCR", icon: FilePlus2 },
  { id: "documents", label: "Documents", icon: Files }, { id: "history", label: "Processing History", icon: History },
  { id: "hardware", label: "Hardware & Runtime", icon: Cpu }, { id: "models", label: "Model Manager", icon: Boxes },
  { id: "settings", label: "Settings", icon: Settings },
];

export default function AppLayout({ page, setPage, dark, toggle, children }:
  { page: Page; setPage: (p: Page) => void; dark: boolean; toggle: () => void; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="min-h-screen lg:flex">
      <aside className={`${open ? "block" : "hidden"} fixed inset-y-0 left-0 z-20 w-64 border-r border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900 lg:static lg:block`}>
        <div className="mb-6 flex items-center gap-2 px-2">
          <div className="rounded-xl bg-gradient-to-br from-indigo-600 to-violet-600 p-2 text-white"><ScanText size={20} /></div>
          <div><div className="text-sm font-semibold leading-tight">Document AI Studio</div>
            <div className="text-[11px] text-slate-500">100% local</div></div>
        </div>
        <nav className="space-y-1">
          {NAV.map(({ id, label, icon: Icon }) => (
            <button key={id} onClick={() => { setPage(id); setOpen(false); }}
              className={`flex w-full items-center gap-3 rounded-xl px-3 py-2 text-sm transition ${page === id
                ? "bg-indigo-50 font-medium text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300"
                : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"}`}>
              <Icon size={18} />{label}</button>))}
        </nav>
        <button onClick={toggle} className="btn-ghost absolute bottom-4 left-4 right-4">
          {dark ? <Sun size={16} /> : <Moon size={16} />}{dark ? "Light theme" : "Dark theme"}</button>
      </aside>
      <div className="flex-1">
        <header className="flex items-center gap-3 border-b border-slate-200 p-3 dark:border-slate-800 lg:hidden">
          <button className="btn-ghost" aria-label="Menu" onClick={() => setOpen((o) => !o)}><Menu size={18} /></button>
          <span className="text-sm font-semibold">Document AI Studio</span></header>
        <main className="mx-auto max-w-6xl p-4 sm:p-8">{children}</main>
      </div>
    </div>
  );
}
