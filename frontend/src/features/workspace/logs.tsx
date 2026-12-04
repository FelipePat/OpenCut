import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { ScrollText } from "lucide-react";
import { api } from "./api";
import { PageHeading } from "./shared";

export function Logs() {
  const logsQuery = useQuery({
    queryKey: ["logs"],
    queryFn: () => api.listLogs(),
    refetchInterval: 5000,
  });
  const [selected, setSelected] = useState<{ project_id: string; name: string } | null>(null);

  const contentQuery = useQuery({
    queryKey: ["log", selected?.project_id, selected?.name],
    queryFn: () => api.getLog(selected!.project_id, selected!.name),
    enabled: !!selected,
    refetchInterval: selected ? 3000 : false,
  });

  const logs = logsQuery.data?.logs ?? [];

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <PageHeading
        title="Logs"
        description="Logs persistentes de jobs e etapas (workspaces/<id>/logs). Use para analisar erros (transcrição, FFmpeg, ingestão, LLM)."
        action={false}
      />

      <div className="grid gap-5 md:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
        <div className="space-y-2">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <ScrollText size={16} /> {logs.length} log(s)
            <button
              className="ml-auto rounded border px-2 py-0.5 text-xs"
              onClick={() => logsQuery.refetch()}
            >
              Atualizar
            </button>
          </div>
          {logsQuery.isLoading ? (
            <div className="text-sm text-muted-foreground">Carregando…</div>
          ) : logs.length === 0 ? (
            <div className="text-sm text-muted-foreground">Nenhum log ainda.</div>
          ) : (
            <ul className="space-y-1">
              {logs.map((l) => {
                const active = selected?.project_id === l.project_id && selected?.name === l.name;
                return (
                  <li key={`${l.project_id}/${l.name}`}>
                    <button
                      className={
                        "w-full rounded px-2 py-1.5 text-left text-xs hover:bg-muted " +
                        (active ? "bg-muted font-medium" : "")
                      }
                      onClick={() => setSelected({ project_id: l.project_id, name: l.name })}
                    >
                      <div className="truncate font-medium">{l.name}</div>
                      <div className="truncate text-muted-foreground">{l.project_id}</div>
                      <div className="text-muted-foreground">{(l.size / 1024).toFixed(1)} KiB</div>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <div className="min-h-[300px]">
          {!selected ? (
            <div className="rounded border p-4 text-sm text-muted-foreground">
              Selecione um log.
            </div>
          ) : contentQuery.isLoading ? (
            <div className="rounded border p-4 text-sm text-muted-foreground">Carregando log…</div>
          ) : (
            <div className="space-y-2">
              <div className="text-xs text-muted-foreground">
                {selected.project_id}/{selected.name}
                {contentQuery.data?.truncated ? " (tail truncado)" : ""}
              </div>
              <pre className="max-h-[60vh] overflow-auto rounded border bg-background p-3 text-xs leading-relaxed">
                {contentQuery.data?.text || ""}
              </pre>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
