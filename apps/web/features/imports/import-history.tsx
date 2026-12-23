"use client";

import { Download } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { download } from "@/lib/api";
import { type Batch, TYPE_LABEL } from "./types";

const STATE: Record<string, { label: string; tone: "positive" | "neutral" | "warning" | "negative" | "accent" }> = {
  COMMITTED: { label: "Validé", tone: "positive" },
  PREVIEWED: { label: "Aperçu en attente", tone: "accent" },
  EXPIRED: { label: "Expiré", tone: "neutral" },
  CANCELLED: { label: "Abandonné", tone: "neutral" },
  FAILED: { label: "Échec", tone: "negative" },
};

function dateTime(iso: string) {
  return new Intl.DateTimeFormat("fr-MA", { dateStyle: "short", timeStyle: "short", timeZone: "Africa/Casablanca" }).format(new Date(iso));
}

export function ImportHistory({ storeId, batches }: { storeId: string; batches: Batch[] }) {
  if (batches.length === 0) {
    return <p className="rounded-lg border border-dashed border-line-strong p-6 text-center text-sm text-ink-muted">Aucun import pour l&apos;instant.</p>;
  }
  return (
    <div role="region" aria-label="Historique des imports (défilement horizontal)" tabIndex={0} className="overflow-x-auto rounded-[--radius-card] border border-line bg-surface">
      <table className="w-full min-w-[720px] text-sm">
        <caption className="sr-only">Historique des imports</caption>
        <thead className="bg-canvas text-left text-xs text-ink-muted">
          <tr>
            {["Date", "Type", "Libellé", "État", "Lignes", "Créées", "Mises à jour", "Rejetées", ""].map((h, i) => (
              <th key={i} scope="col" className="px-3 py-2 font-medium">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {batches.map((b) => {
            const st = STATE[b.state] ?? { label: b.state, tone: "neutral" as const };
            const s = b.summary ?? {};
            return (
              <tr key={b.id} className="border-t border-line">
                <td className="whitespace-nowrap px-3 py-2">{dateTime(b.completed_at ?? b.created_at)}</td>
                <td className="px-3 py-2">{TYPE_LABEL[b.type]}</td>
                <td className="max-w-48 truncate px-3 py-2 text-ink-soft">{b.source}</td>
                <td className="px-3 py-2"><Badge tone={st.tone}>{st.label}</Badge></td>
                <td className="tabular px-3 py-2">{b.row_count ?? "—"}</td>
                <td className="tabular px-3 py-2">{b.state === "COMMITTED" ? s.create : "—"}</td>
                <td className="tabular px-3 py-2">{b.state === "COMMITTED" ? s.update : "—"}</td>
                <td className="tabular px-3 py-2">{s.groups_rejected ?? "—"}</td>
                <td className="px-3 py-2 text-right">
                  {(s.errors ?? 0) + (s.warnings ?? 0) > 0 && (
                    <Button variant="ghost" className="h-8 px-2" onClick={() => download(`/stores/${storeId}/imports/${b.id}/errors.csv`, `erreurs-import-${b.id.slice(0, 8)}.csv`)} aria-label="Télécharger le rapport d'erreurs">
                      <Download className="size-4" aria-hidden />
                    </Button>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
