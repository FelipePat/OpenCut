import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { api, type ApiJob } from "./api";

export const queryKeys = {
  projects: ["projects"] as const,
  project: (projectId: string) => ["project", projectId] as const,
  jobs: (projectId?: string) => ["jobs", projectId ?? "all"] as const,
  rights: (projectId: string) => ["rights", projectId] as const,
  subtitles: (projectId: string, candidateId: string) =>
    ["subtitles", projectId, candidateId] as const,
  config: ["config"] as const,
  health: ["health"] as const,
};

export function useProjectsQuery() {
  return useQuery({
    queryKey: queryKeys.projects,
    queryFn: api.listProjects,
    refetchInterval: 5_000,
  });
}

export function useProjectDetail(projectId?: string) {
  return useQuery({
    queryKey: queryKeys.project(projectId ?? ""),
    queryFn: () => api.getProject(projectId as string),
    enabled: Boolean(projectId),
    refetchInterval: 4_000,
  });
}

export function useJobs(projectId?: string) {
  return useQuery({
    queryKey: queryKeys.jobs(projectId),
    queryFn: () => api.listJobs(projectId),
    refetchInterval: 2_500,
  });
}

export function useConfig() {
  return useQuery({
    queryKey: queryKeys.config,
    queryFn: api.config,
    staleTime: 60_000,
  });
}

export function useHealth() {
  return useQuery({
    queryKey: queryKeys.health,
    queryFn: api.health,
    refetchInterval: 10_000,
    retry: false,
  });
}

/**
 * Rights analysis writes the report artifact and caches it in project.json, so
 * it only runs when the user explicitly asks for it.
 */
export function useRightsReport(projectId?: string, enabled = false) {
  return useQuery({
    queryKey: queryKeys.rights(projectId ?? ""),
    queryFn: () => api.rightsReport(projectId as string),
    enabled: Boolean(projectId) && enabled,
    retry: false,
    staleTime: 30_000,
  });
}

/**
 * The local engine streams the project job list over SSE. We update the job
 * cache immediately and invalidate the project/project list so derived data
 * (candidates, renders, thumbnails) follows the job state.
 */
export function useProjectEvents(projectId?: string) {
  const queryClient = useQueryClient();

  useEffect(() => {
    if (!projectId || typeof EventSource === "undefined") return;
    const source = new EventSource(`/api/projects/${encodeURIComponent(projectId)}/events`);

    source.onmessage = (event) => {
      try {
        const jobs = JSON.parse(event.data) as ApiJob[];
        queryClient.setQueryData(queryKeys.jobs(projectId), jobs);
        void queryClient.invalidateQueries({ queryKey: queryKeys.project(projectId) });
        void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
      } catch {
        // Ignore malformed events; the polling fallback will catch up.
      }
    };

    return () => source.close();
  }, [projectId, queryClient]);
}
