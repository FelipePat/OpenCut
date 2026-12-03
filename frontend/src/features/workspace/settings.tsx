import { useState } from "react";
import { Save, Cpu, HardDrive, CircleAlert, RefreshCw, FolderOpen, Captions } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { toast } from "sonner";
import { useWorkspace } from "./store";
import { languageOptions } from "./model";
import { PageHeading } from "./shared";
import { useConfig, useHealth } from "./queries";

export function Settings() {
  const { settings, updateSettings } = useWorkspace();
  const [draft, setDraft] = useState(settings);
  const health = useHealth();
  const config = useConfig();
  const connected = health.isSuccess && !health.isError;
  const engineError =
    health.error instanceof Error
      ? health.error.message
      : config.error instanceof Error
        ? config.error.message
        : null;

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
            The React workspace talks to the local FastAPI engine over <code>/api</code>. No cloud
            service is involved.
          </p>
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-border bg-card p-4">
            <div>
              <p className="text-sm font-medium">Python processing engine</p>
              <p className="mt-1.5 text-xs text-muted-foreground">
                {health.isLoading
                  ? "Checking the local API..."
                  : connected
                    ? "Connected through the local HTTP API"
                    : "Local API unavailable"}
              </p>
            </div>
            <span
              className={`flex items-center gap-2 text-xs ${connected ? "text-success" : "text-destructive"}`}
            >
              <span
                className={`size-1.5 rounded-full ${connected ? "bg-success" : "bg-destructive"}`}
              />
              {connected ? "Online" : "Offline"}
            </span>
          </div>
          {engineError && (
            <p className="mt-4 flex items-start gap-2 text-xs leading-relaxed text-destructive">
              <CircleAlert size={14} className="mt-0.5 shrink-0" />
              {engineError}
            </p>
          )}
          <div className="mt-4 flex flex-wrap gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                void health.refetch();
                void config.refetch();
              }}
            >
              <RefreshCw />
              Check connection
            </Button>
            <span className="flex items-center rounded border border-border px-2 text-[10px] text-muted-foreground">
              API base · /api
            </span>
          </div>
        </section>
        <section className="mb-8 border-b border-border pb-8">
          <h2 className="mb-6 flex items-center gap-2 text-base font-medium">
            <FolderOpen size={18} className="text-primary" />
            Engine workspace
          </h2>
          <div className="space-y-4 text-xs">
            <div className="flex flex-wrap justify-between gap-2">
              <span className="text-muted-foreground">Projects directory</span>
              <span className="max-w-lg break-all text-right">
                {config.data?.workspaces_dir ?? "—"}
              </span>
            </div>
            <div className="flex flex-wrap justify-between gap-2">
              <span className="text-muted-foreground">Templates directory</span>
              <span className="max-w-lg break-all text-right">
                {config.data?.templates_dir ?? "—"}
              </span>
            </div>
            <div className="flex justify-between gap-2">
              <span className="text-muted-foreground">LLM provider</span>
              <span>{config.data?.llm_provider ?? "—"}</span>
            </div>
            <div className="flex justify-between gap-2">
              <span className="text-muted-foreground">Pre-score</span>
              <span>{config.data?.prescore_enabled ? "Enabled" : "Disabled"}</span>
            </div>
            <div className="flex justify-between gap-2">
              <span className="text-muted-foreground">Audio normalization</span>
              <span>{config.data?.audio_normalize_enabled ? "Enabled" : "Disabled"}</span>
            </div>
            <div className="flex justify-between gap-2">
              <span className="text-muted-foreground">Compliance checks</span>
              <span>{config.data?.compliance_enabled ? "Enabled" : "Disabled"}</span>
            </div>
          </div>
          <div className="mt-5 flex items-center gap-2 text-xs text-success">
            <HardDrive size={14} />
            Project files and exports stay on this device.
          </div>
        </section>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            updateSettings(draft);
            toast.success("Preferences saved on this device");
          }}
        >
          <section>
            <h2 className="mb-6 text-base font-medium">New project defaults</h2>
            <div className="field">
              <label htmlFor="default-language">Video language</label>
              <select
                id="default-language"
                value={draft.language}
                onChange={(e) => setDraft({ ...draft, language: e.target.value })}
              >
                {languageOptions.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-center justify-between border-t border-border py-5">
              <div>
                <p className="text-sm">Automatic framing</p>
                <p className="mt-1 text-xs text-muted-foreground">
                  Enable auto-crop for new projects by default
                </p>
              </div>
              <Switch
                checked={draft.autoCrop}
                onCheckedChange={(value) => setDraft({ ...draft, autoCrop: value })}
                aria-label="Default auto-crop"
              />
            </div>
            <div className="flex items-center justify-between gap-4 border-t border-border py-5">
              <div>
                <p className="flex items-center gap-2 text-sm">
                  <Captions size={14} />
                  Subtitles
                </p>
                <p className="mt-1 text-xs text-muted-foreground">
                  Burned in automatically by the render service. This is not configurable yet.
                </p>
              </div>
              <span className="rounded bg-secondary px-2 py-1 text-[10px] text-muted-foreground">
                Always on
              </span>
            </div>
          </section>
          <div className="mt-5 flex justify-end border-t border-border pt-6">
            <Button type="submit">
              <Save />
              Save preferences
            </Button>
          </div>
        </form>
      </div>
    </>
  );
}
