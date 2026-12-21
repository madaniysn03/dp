"use client";

import { CalendarDays } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { periodFromParams, presets } from "@/lib/period";

/** Sélecteur de période (bornes inclusives, fuseau boutique). L'état vit dans l'URL. */
export function PeriodPicker({ timeZone }: { timeZone: string }) {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const current = periodFromParams(params, timeZone);
  const [draft, setDraft] = useState<{ start: string; end: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const list = presets(timeZone);
  const active = list.find((p) => p.range.start === current.start && p.range.end === current.end)?.id ?? "custom";

  function go(start: string, end: string) {
    const next = new URLSearchParams(params);
    next.set("start", start);
    next.set("end", end);
    next.delete("page");
    router.replace(`${pathname}?${next.toString()}`, { scroll: false });
  }

  const shown = draft ?? current;
  return (
    <div className="flex flex-wrap items-end gap-2" role="group" aria-label="Période">
      <label className="flex flex-col gap-1 text-xs text-ink-muted">
        <span className="inline-flex items-center gap-1"><CalendarDays className="size-3.5" aria-hidden /> Période</span>
        <select
          className="h-9 rounded-lg border border-line-strong bg-surface px-2 text-sm text-ink"
          value={active}
          onChange={(e) => {
            const p = list.find((x) => x.id === e.target.value);
            if (p) {
              setDraft(null);
              setError(null);
              go(p.range.start, p.range.end);
            } else setDraft(current);
          }}
        >
          {list.map((p) => (
            <option key={p.id} value={p.id}>{p.label}</option>
          ))}
          <option value="custom">Personnalisée</option>
        </select>
      </label>
      {(active === "custom" || draft) && (
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (!shown.start || !shown.end || shown.end < shown.start) {
              setError("La date de fin doit suivre la date de début.");
              return;
            }
            setError(null);
            setDraft(null);
            go(shown.start, shown.end);
          }}
        >
          <label className="flex flex-col gap-1 text-xs text-ink-muted">
            Du
            <input type="date" className="h-9 rounded-lg border border-line-strong bg-surface px-2 text-sm text-ink" value={shown.start} onChange={(e) => setDraft({ ...shown, start: e.target.value })} />
          </label>
          <label className="flex flex-col gap-1 text-xs text-ink-muted">
            Au (inclus)
            <input type="date" className="h-9 rounded-lg border border-line-strong bg-surface px-2 text-sm text-ink" value={shown.end} onChange={(e) => setDraft({ ...shown, end: e.target.value })} />
          </label>
          <button type="submit" className="h-9 rounded-lg border border-line-strong px-3 text-sm font-medium hover:bg-canvas">Appliquer</button>
          {error && <p role="alert" className="w-full text-xs text-negative">{error}</p>}
        </form>
      )}
    </div>
  );
}
