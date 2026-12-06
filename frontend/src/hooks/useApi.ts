import { useCallback, useEffect, useState } from "react";
import { api } from "../services/api";

export function useApi<T>(path: string, pollMs?: number) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reload = useCallback(() => api<T>(path).then((d) => { setData(d); setError(null); })
    .catch((e: Error) => setError(e.message)), [path]);
  useEffect(() => { void reload(); if (!pollMs) return; const t = setInterval(() => void reload(), pollMs); return () => clearInterval(t); }, [reload, pollMs]);
  return { data, error, reload };
}

export function useTheme() {
  const [dark, setDark] = useState(() => localStorage.getItem("theme") ? localStorage.getItem("theme") === "dark"
    : window.matchMedia("(prefers-color-scheme: dark)").matches);
  useEffect(() => { document.documentElement.classList.toggle("dark", dark); localStorage.setItem("theme", dark ? "dark" : "light"); }, [dark]);
  return { dark, toggle: () => setDark((d) => !d) };
}
