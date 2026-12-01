import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { demoProjects, type Project } from "./model";
export interface Settings {
  outputDirectory: string;
  language: string;
  autoCrop: boolean;
  subtitles: boolean;
}
const defaults: Settings = {
  outputDirectory: "C:\\Users\\User\\Videos\\OpenCut",
  language: "Auto-detect",
  autoCrop: true,
  subtitles: true,
};
interface Workspace {
  projects: Project[];
  settings: Settings;
  ready: boolean;
  addProject: (p: Project) => void;
  deleteProject: (id: string) => void;
  updateSettings: (s: Settings) => void;
}
const Context = createContext<Workspace | null>(null);
export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [projects, setProjects] = useState<Project[]>(demoProjects);
  const [settings, setSettings] = useState(defaults);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    try {
      const saved = localStorage.getItem("opencut-workspace-v1");
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed.projects)) setProjects(parsed.projects);
        if (parsed.settings) setSettings({ ...defaults, ...parsed.settings });
      }
    } catch {
      /* Keep defaults when storage is corrupt or unavailable. */
    }
    setReady(true);
  }, []);
  useEffect(() => {
    if (ready) {
      try {
        localStorage.setItem("opencut-workspace-v1", JSON.stringify({ projects, settings }));
      } catch {
        /* The workspace remains usable when storage is unavailable. */
      }
    }
  }, [projects, settings, ready]);
  return (
    <Context.Provider
      value={{
        projects,
        settings,
        ready,
        addProject: (p) => setProjects((prev) => [p, ...prev]),
        deleteProject: (id) => setProjects((prev) => prev.filter((p) => p.id !== id)),
        updateSettings: setSettings,
      }}
    >
      {children}
    </Context.Provider>
  );
}
export function useWorkspace() {
  const context = useContext(Context);
  if (!context) throw new Error("WorkspaceProvider is required");
  return context;
}
