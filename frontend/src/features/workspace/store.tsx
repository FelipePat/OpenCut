import { useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "./api";
import { mapProjectSummary, type Project } from "./model";
import { queryKeys, useProjectsQuery } from "./queries";

export interface Settings {
  language: string;
  autoCrop: boolean;
}

const STORAGE_KEY = "opencut-workspace-v2";
const defaults: Settings = {
  language: "auto",
  autoCrop: true,
};

function loadSettings(): Settings {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved) {
      const parsed = JSON.parse(saved) as Partial<Settings>;
      return {
        language: typeof parsed.language === "string" ? parsed.language : defaults.language,
        autoCrop: typeof parsed.autoCrop === "boolean" ? parsed.autoCrop : defaults.autoCrop,
      };
    }
  } catch {
    // A corrupt preference should not block the workspace.
  }
  return defaults;
}

interface Workspace {
  projects: Project[];
  settings: Settings;
  ready: boolean;
  connected: boolean;
  error: string | null;
  refresh: () => Promise<void>;
  deleteProject: (id: string) => Promise<void>;
  updateSettings: (settings: Settings) => void;
}

const Context = createContext<Workspace | null>(null);

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const projectsQuery = useProjectsQuery();
  const [settings, setSettings] = useState<Settings>(loadSettings);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (!projectsQuery.isLoading) setReady(true);
  }, [projectsQuery.isLoading]);

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(settings));
  }, [settings]);

  const projects = useMemo(
    () => (projectsQuery.data ?? []).map(mapProjectSummary),
    [projectsQuery.data],
  );

  const error = projectsQuery.error instanceof Error ? projectsQuery.error.message : null;

  async function deleteProject(id: string) {
    await api.deleteProject(id);
    await queryClient.invalidateQueries({ queryKey: queryKeys.projects });
  }

  async function refresh() {
    await projectsQuery.refetch();
  }

  return (
    <Context.Provider
      value={{
        projects,
        settings,
        ready,
        connected: !projectsQuery.isError,
        error,
        refresh,
        deleteProject,
        updateSettings: setSettings,
      }}
    >
      {children}
    </Context.Provider>
  );
}

export function useWorkspace() {
  const context = useContext(Context);
  if (!context) throw new Error("useWorkspace must be used inside WorkspaceProvider");
  return context;
}
