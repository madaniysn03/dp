import clsx from "clsx";
import { AlertTriangle } from "lucide-react";
import { REASON_LABEL } from "@/lib/labels";
import { formatMoney, formatPercentFromRatio, formatDecimal } from "@/lib/format";
import type { Metric } from "@/lib/types";

export type MetricKind = "money" | "ratio" | "multiple" | "count";

export function formatValue(v: string | null, kind: MetricKind): string {
  if (kind === "money") return formatMoney(v);
  if (kind === "ratio") return formatPercentFromRatio(v);
  if (kind === "multiple") return v === null ? "—" : `${formatDecimal(v, 2)}×`;
  return v ?? "—";
}

function isNegative(v: string | null) {
  return v !== null && v.startsWith("-") && !/^-0*(\.0*)?$/.test(v);
}

/** Tuile d'indicateur. Inconnu ≠ 0 : une valeur incomplète affiche « — » et, si disponible, un provisoire partiel. */
export function KpiTile({
  label,
  metric,
  kind = "money",
  hint,
  previous,
  signed = false,
}: {
  label: string;
  metric: Metric;
  kind?: MetricKind;
  hint?: string;
  previous?: Metric | null;
  signed?: boolean;
}) {
  const unavailable = metric.value === null;
  const partial = !unavailable && !metric.complete;
  return (
    <div className="flex flex-col gap-1 rounded-[--radius-card] border border-line bg-surface p-4">
      <dt className="text-xs font-medium text-ink-muted">{label}</dt>
      <dd className="flex flex-col gap-1">
        <span
          className={clsx(
            "tabular text-xl font-semibold",
            unavailable && "text-ink-muted",
            signed && isNegative(metric.value) && "text-negative",
          )}
        >
          {formatValue(metric.value, kind)}
        </span>
        {unavailable && (
          <span className="flex items-start gap-1 text-xs text-warning">
            <AlertTriangle className="mt-0.5 size-3 shrink-0" aria-hidden />
            <span>
              Résultat complet indisponible{metric.reason ? ` — ${REASON_LABEL[metric.reason] ?? metric.reason}` : ""}
              {metric.known_subtotal !== null && kind === "money" && (
                <span className="block text-ink-muted">Provisoire partiel : {formatMoney(metric.known_subtotal)}</span>
              )}
            </span>
          </span>
        )}
        {partial && (
          <span className="text-xs text-warning">Partiel — {REASON_LABEL[metric.reason ?? ""] ?? "données incomplètes"}</span>
        )}
        {previous && <Delta current={metric} previous={previous} kind={kind} />}
        {hint && <span className="text-xs text-ink-muted">{hint}</span>}
      </dd>
    </div>
  );
}

/** Variation vs période précédente — seulement si les deux valeurs sont complètes. */
function Delta({ current, previous, kind }: { current: Metric; previous: Metric; kind: MetricKind }) {
  if (!current.complete || !previous.complete || current.value === null || previous.value === null) {
    return <span className="text-xs text-ink-muted">Comparaison indisponible</span>;
  }
  return <span className="text-xs text-ink-muted">Période précédente : {formatValue(previous.value, kind)}</span>;
}

export function MoneyText({ value, signed }: { value: string | null; signed?: boolean }) {
  return (
    <span className={clsx("tabular", value === null && "text-ink-muted", signed && isNegative(value) && "text-negative")}>
      {formatMoney(value)}
    </span>
  );
}
