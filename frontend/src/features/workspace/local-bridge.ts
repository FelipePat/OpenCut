import type { AnalysisOptions } from "./model";
// Optional desktop bridge. The Python engine remains external and unmodified.
export interface DesktopBridge {
  selectVideo: () => Promise<string | null>;
  selectDirectory: () => Promise<string | null>;
  analyze: (input: {
    projectId: string;
    source: string;
    options: AnalysisOptions;
  }) => Promise<void>;
}
declare global {
  interface Window {
    openCutDesktop?: DesktopBridge;
  }
}
export function getDesktopBridge(): DesktopBridge | undefined {
  return typeof window === "undefined" ? undefined : window.openCutDesktop;
}
