import mountains from "@/assets/mountains.webp";
import podcast from "@/assets/podcast.webp";
import city from "@/assets/city.webp";
import coast from "@/assets/coast.webp";

export type ProjectStatus = "Ready" | "Analyzing" | "Draft";
export interface AnalysisOptions {
  outputDirectory: string;
  language: string;
  autoCrop: boolean;
  subtitles: boolean;
}
export interface Project {
  id: string;
  name: string;
  image: string;
  source: string;
  created: string;
  duration: string;
  cuts: number;
  status: ProjectStatus;
  demo: boolean;
  options?: AnalysisOptions;
}
export const demoProjects: Project[] = [
  {
    id: "alpine",
    name: "Beyond the mountains",
    image: mountains,
    source: "dolomites_adventure.mp4",
    created: "2026-12-01",
    duration: "12:48",
    cuts: 8,
    status: "Ready",
    demo: true,
  },
  {
    id: "podcast",
    name: "The Creative Podcast · Ep. 24",
    image: podcast,
    source: "creative_podcast_ep24.mp4",
    created: "2026-12-01",
    duration: "48:32",
    cuts: 12,
    status: "Ready",
    demo: true,
  },
  {
    id: "city",
    name: "Tokyo after hours",
    image: city,
    source: "tokyo_nightwalk.mp4",
    created: "2026-11-30",
    duration: "08:16",
    cuts: 6,
    status: "Analyzing",
    demo: true,
  },
  {
    id: "coast",
    name: "A quieter kind of adventure",
    image: coast,
    source: "coast_journey.mp4",
    created: "2026-11-29",
    duration: "16:04",
    cuts: 9,
    status: "Ready",
    demo: true,
  },
];
export function filterProjects(projects: Project[], query: string, status: string, sort: string) {
  return projects
    .filter(
      (p) =>
        p.name.toLowerCase().includes(query.toLowerCase()) &&
        (status === "All statuses" || p.status === status),
    )
    .sort((a, b) =>
      sort === "Name" ? a.name.localeCompare(b.name) : b.created.localeCompare(a.created),
    );
}
export function validateSource(source: string, isUrl: boolean): string | null {
  if (!source.trim()) return "Select a video or enter a video URL.";
  if (isUrl) {
    try {
      const url = new URL(source);
      if (!["https:", "http:"].includes(url.protocol))
        return "Use a valid HTTP or HTTPS video URL.";
    } catch {
      return "Use a valid HTTP or HTTPS video URL.";
    }
  } else if (!/\.(mp4|mov|mkv|webm|avi)$/i.test(source))
    return "Choose an MP4, MOV, MKV, WebM or AVI video.";
  return null;
}
export const analysisSteps = [
  "Importing video",
  "Extracting audio",
  "Transcribing",
  "AI analysis",
  "Finding cuts",
  "Auto-crop",
  "Preparing for rendering",
];
