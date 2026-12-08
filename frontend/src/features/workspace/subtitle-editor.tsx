import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { LoaderCircle, RotateCcw, Save } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { api, type ApiSubtitleCue, type ApiSubtitleOverride } from "./api";
import { queryKeys } from "./queries";

function errorText(error: unknown, fallback: string) {
  return error instanceof Error ? error.message : fallback;
}

/** Mantém só linhas alteradas e não vazias; voltar ao original remove o override. */
export function buildSubtitleOverrides(
  cues: ApiSubtitleCue[],
  drafts: Record<string, string>,
): ApiSubtitleOverride[] {
  return cues
    .map((cue) => ({
      source_start: cue.source_start,
      text: (drafts[String(cue.source_start)] ?? cue.edited_text).trim(),
      original: cue.text,
    }))
    .filter((cue) => cue.text && cue.text !== cue.original)
    .map(({ source_start, text }) => ({ source_start, text }));
}

export function SubtitleEditor({
  projectId,
  candidateId,
}: {
  projectId: string;
  candidateId: string;
}) {
  const queryClient = useQueryClient();
  const preview = useQuery({
    queryKey: queryKeys.subtitles(projectId, candidateId),
    queryFn: () => api.getCandidateSubtitles(projectId, candidateId),
    enabled: Boolean(projectId && candidateId),
    retry: false,
  });
  const [drafts, setDrafts] = useState<Record<string, string>>({});

  useEffect(() => {
    if (!preview.data) return;
    setDrafts(
      Object.fromEntries(
        preview.data.cues.map((cue) => [String(cue.source_start), cue.edited_text]),
      ),
    );
  }, [preview.data]);

  const overrides = buildSubtitleOverrides(preview.data?.cues ?? [], drafts);

  const save = useMutation({
    mutationFn: () => api.updateCandidateSubtitles(projectId, candidateId, overrides),
    onSuccess: async (data) => {
      queryClient.setQueryData(queryKeys.subtitles(projectId, candidateId), data);
      await queryClient.invalidateQueries({ queryKey: queryKeys.project(projectId) });
      toast.success("Legendas salvas.");
    },
    onError: (error) => toast.error(errorText(error, "Não foi possível salvar as legendas.")),
  });

  if (preview.isLoading) {
    return (
      <p className="flex items-center gap-2 text-xs text-muted-foreground">
        <LoaderCircle className="animate-spin" size={14} />
        Carregando legendas…
      </p>
    );
  }

  if (preview.error) {
    return (
      <p className="text-xs text-destructive">
        {errorText(preview.error, "Não foi possível carregar as legendas.")}
      </p>
    );
  }

  const cues = preview.data?.cues ?? [];
  if (!cues.length) {
    return <p className="text-xs text-muted-foreground">Nenhuma legenda encontrada para este corte.</p>;
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
        <span>
          {cues.length} linhas · {preview.data?.words_per_line} palavras por linha
        </span>
        <span>O preview não aplica jump cuts; o texto vale para as linhas do render.</span>
      </div>
      <div className="max-h-72 space-y-2 overflow-auto pr-1">
        {cues.map((cue) => {
          const key = String(cue.source_start);
          const value = drafts[key] ?? cue.edited_text;
          const changed = value.trim() !== cue.text;
          return (
            <div key={key} className="grid grid-cols-[88px_minmax(0,1fr)_auto] items-center gap-2">
              <span className="text-[10px] tabular-nums text-muted-foreground">
                {cue.start.toFixed(2)}–{cue.end.toFixed(2)}s
              </span>
              <input
                aria-label={`Legenda em ${cue.start.toFixed(2)}s`}
                value={value}
                onChange={(event) =>
                  setDrafts((current) => ({ ...current, [key]: event.target.value }))
                }
              />
              <Button
                variant="ghost"
                size="icon"
                title="Desfazer edição"
                aria-label="Desfazer edição"
                disabled={!changed}
                onClick={() =>
                  setDrafts((current) => ({ ...current, [key]: cue.text }))
                }
              >
                <RotateCcw />
              </Button>
            </div>
          );
        })}
      </div>
      <Button variant="secondary" onClick={() => save.mutate()} disabled={save.isPending}>
        {save.isPending ? <LoaderCircle className="animate-spin" /> : <Save />}
        Salvar legendas
      </Button>
    </div>
  );
}
