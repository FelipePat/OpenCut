import { useState } from "react";
import { Save, Cpu, FolderOpen, HardDrive, CircleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { toast } from "sonner";
import { useWorkspace } from "./store";
import { getDesktopBridge } from "./local-bridge";
import { PageHeading } from "./shared";
export function Settings() {
  const { settings, updateSettings } = useWorkspace();
  const [draft, setDraft] = useState(settings);
  const [error, setError] = useState("");
  return (
    <>
      <PageHeading
        title="Settings"
        description="A workspace that works the way you do."
        action={false}
      />
      <div className="max-w-3xl">
        <section className="mb-8 border-b border-border pb-8">
          <h2 className="mb-2 flex items-center gap-2 text-base font-medium">
            <Cpu size={18} className="text-primary" />
            Local engine
          </h2>
          <p className="mb-6 text-xs text-muted-foreground">
            Connect to the original OpenCut Python engine from your Windows application.
          </p>
          <div className="flex items-center justify-between rounded-md border border-border bg-card p-4">
            <div>
              <p className="text-sm font-medium">Python processing engine</p>
              <p className="mt-1.5 text-xs text-muted-foreground">
                {getDesktopBridge() ? "Desktop bridge available" : "Desktop bridge not detected"}
              </p>
            </div>
            <span className="flex items-center gap-2 text-xs text-warning">
              <span className="size-1.5 rounded-full bg-warning" />
              Offline
            </span>
          </div>
          <p className="mt-4 flex items-start gap-2 text-xs leading-relaxed text-muted-foreground">
            <CircleAlert size={14} className="mt-0.5 shrink-0" />
            This frontend does not replace the Python engine. Processing, transcription and
            rendering are unavailable until integration.
          </p>
        </section>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!draft.outputDirectory.trim()) {
              setError("Enter an output directory.");
              return;
            }
            updateSettings(draft);
            setError("");
            toast.success("Settings saved on this device");
          }}
        >
          <section className="mb-8 border-b border-border pb-8">
            <h2 className="mb-6 flex items-center gap-2 text-base font-medium">
              <FolderOpen size={18} className="text-primary" />
              Files & storage
            </h2>
            <div className="field">
              <label htmlFor="default-output">Default output directory</label>
              <input
                id="default-output"
                value={draft.outputDirectory}
                onChange={(e) => setDraft({ ...draft, outputDirectory: e.target.value })}
              />
              <p className="text-xs text-muted-foreground">
                Used as the default for new projects and rendered clips.
              </p>
            </div>
            <div className="flex items-center gap-2 text-xs text-success">
              <HardDrive size={14} />
              All project data is stored on this device.
            </div>
          </section>
          <section>
            <h2 className="mb-6 text-base font-medium">Analysis defaults</h2>
            <div className="field">
              <label htmlFor="default-language">Video language</label>
              <select
                id="default-language"
                value={draft.language}
                onChange={(e) => setDraft({ ...draft, language: e.target.value })}
              >
                {["Auto-detect", "Portuguese", "English", "Spanish"].map((l) => (
                  <option key={l}>{l}</option>
                ))}
              </select>
            </div>
            <div className="flex items-center justify-between border-t border-border py-5">
              <div>
                <p className="text-sm">Automatic framing</p>
                <p className="mt-1 text-xs text-muted-foreground">
                  Auto-crop clips around the main speaker
                </p>
              </div>
              <Switch
                checked={draft.autoCrop}
                onCheckedChange={(v) => setDraft({ ...draft, autoCrop: v })}
                aria-label="Default auto-crop"
              />
            </div>
            <div className="flex items-center justify-between border-t border-border py-5">
              <div>
                <p className="text-sm">Generate subtitles</p>
                <p className="mt-1 text-xs text-muted-foreground">
                  Create captions from the video transcript
                </p>
              </div>
              <Switch
                checked={draft.subtitles}
                onCheckedChange={(v) => setDraft({ ...draft, subtitles: v })}
                aria-label="Default subtitles"
              />
            </div>
          </section>
          {error && (
            <p role="alert" className="my-4 text-sm text-destructive">
              {error}
            </p>
          )}
          <div className="mt-5 flex justify-end border-t border-border pt-6">
            <Button type="submit">
              <Save />
              Save changes
            </Button>
          </div>
        </form>
      </div>
    </>
  );
}
