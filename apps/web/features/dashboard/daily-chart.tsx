"use client";

import { useState } from "react";
import { formatMoney } from "@/lib/format";
import { formatDay } from "@/lib/period";
import type { Metric } from "@/lib/types";

export type DailyPoint = { day: string; orders: number; realized_revenue: Metric; contribution_before_ads: Metric; ad_spend: string };

const W = 720;
const H = 200;
const PAD = { top: 12, right: 8, bottom: 24, left: 8 };

/**
 * Contribution avant publicité par jour de création (une seule série, polarité ±).
 * Jour incomplet : barre hachurée sur le provisoire partiel, jamais présentée comme une valeur sûre.
 */
export function DailyChart({ points }: { points: DailyPoint[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const vals = points.map((p) => Number(p.contribution_before_ads.value ?? p.contribution_before_ads.known_subtotal ?? 0));
  const max = Math.max(0, ...vals);
  const min = Math.min(0, ...vals);
  const span = max - min || 1;
  const innerH = H - PAD.top - PAD.bottom;
  const y = (v: number) => PAD.top + ((max - v) / span) * innerH;
  const zero = y(0);
  const slot = (W - PAD.left - PAD.right) / Math.max(points.length, 1);
  const barW = Math.max(2, Math.min(24, slot - 2));
  const hp = hover !== null ? points[hover] : null;

  return (
    <figure className="flex flex-col gap-2">
      <div className="relative">
        <svg viewBox={`0 0 ${W} ${H}`} className="h-52 w-full" role="img" aria-label="Contribution avant publicité par jour" onMouseLeave={() => setHover(null)}>
          <defs>
            <pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
              <rect width="6" height="6" fill="var(--color-surface)" />
              <line x1="0" y1="0" x2="0" y2="6" stroke="var(--color-ink-muted)" strokeWidth="2" />
            </pattern>
          </defs>
          <line x1={PAD.left} x2={W - PAD.right} y1={zero} y2={zero} stroke="var(--color-line-strong)" strokeWidth="1" />
          {points.map((p, i) => {
            const v = vals[i];
            const incomplete = p.contribution_before_ads.value === null;
            const cx = PAD.left + slot * i + slot / 2;
            const top = Math.min(y(v), zero);
            const h = Math.max(Math.abs(y(v) - zero), v === 0 ? 0 : 1);
            const r = Math.min(4, barW / 2, h);
            const neg = v < 0;
            // Extrémité arrondie côté donnée, ancrée sur la ligne de base
            const d = neg
              ? `M${cx - barW / 2},${top} h${barW} v${h - r} q0,${r} ${-r},${r} h${-(barW - 2 * r)} q${-r},0 ${-r},${-r} z`
              : `M${cx - barW / 2},${top + h} v${-(h - r)} q0,${-r} ${r},${-r} h${barW - 2 * r} q${r},0 ${r},${r} v${h - r} z`;
            return (
              <g key={p.day}>
                {h > 0 && (
                  <path
                    d={d}
                    fill={incomplete ? "url(#hatch)" : neg ? "var(--color-negative)" : "var(--color-accent)"}
                    stroke={incomplete ? "var(--color-ink-muted)" : "none"}
                    strokeWidth={incomplete ? 1 : 0}
                    opacity={hover === null || hover === i ? 1 : 0.45}
                  />
                )}
                <rect x={PAD.left + slot * i} y={0} width={slot} height={H} fill="transparent" onMouseEnter={() => setHover(i)} />
              </g>
            );
          })}
          <text x={PAD.left} y={H - 6} fontSize="11" fill="var(--color-ink-muted)">{points[0] ? formatDay(points[0].day) : ""}</text>
          <text x={W - PAD.right} y={H - 6} fontSize="11" textAnchor="end" fill="var(--color-ink-muted)">
            {points.length ? formatDay(points[points.length - 1].day) : ""}
          </text>
        </svg>
        {hp && hover !== null && (
          <div
            className="pointer-events-none absolute top-0 z-10 w-56 rounded-lg border border-line bg-surface p-2 text-xs shadow-lg"
            style={{ left: `clamp(0px, calc(${((hover + 0.5) / points.length) * 100}% - 112px), calc(100% - 224px))` }}
          >
            <p className="font-medium">{formatDay(hp.day)} · {hp.orders} commande{hp.orders > 1 ? "s" : ""}</p>
            <p className="tabular mt-1">
              Contribution : {hp.contribution_before_ads.value !== null ? formatMoney(hp.contribution_before_ads.value) : `incomplète (partiel ${formatMoney(hp.contribution_before_ads.known_subtotal)})`}
            </p>
            <p className="tabular text-ink-muted">Pub du jour : {formatMoney(hp.ad_spend)}</p>
          </div>
        )}
      </div>
      <figcaption className="flex flex-wrap gap-4 text-xs text-ink-muted">
        <span className="inline-flex items-center gap-1.5"><span className="inline-block size-3 rounded-sm bg-accent" /> Positive</span>
        <span className="inline-flex items-center gap-1.5"><span className="inline-block size-3 rounded-sm bg-negative" /> Négative</span>
        <span className="inline-flex items-center gap-1.5"><svg className="size-3"><rect width="12" height="12" fill="url(#hatch)" stroke="var(--color-ink-muted)" /></svg> Incomplète (provisoire partiel)</span>
      </figcaption>
      <details className="text-sm">
        <summary className="cursor-pointer py-1 text-xs font-medium text-accent">Voir les données en tableau</summary>
        <div className="mt-2 max-h-64 overflow-auto rounded-lg border border-line">
          <table className="w-full text-xs">
            <thead className="sticky top-0 bg-canvas text-left text-ink-muted">
              <tr>
                <th scope="col" className="px-2 py-1.5 font-medium">Jour</th>
                <th scope="col" className="px-2 py-1.5 text-right font-medium">Commandes</th>
                <th scope="col" className="px-2 py-1.5 text-right font-medium">CA réalisé</th>
                <th scope="col" className="px-2 py-1.5 text-right font-medium">Contribution avant pub</th>
                <th scope="col" className="px-2 py-1.5 text-right font-medium">Pub du jour</th>
              </tr>
            </thead>
            <tbody>
              {points.map((p) => (
                <tr key={p.day} className="border-t border-line">
                  <td className="px-2 py-1.5">{formatDay(p.day)}</td>
                  <td className="tabular px-2 py-1.5 text-right">{p.orders}</td>
                  <td className="tabular px-2 py-1.5 text-right">{formatMoney(p.realized_revenue.value)}</td>
                  <td className="tabular px-2 py-1.5 text-right">{formatMoney(p.contribution_before_ads.value)}</td>
                  <td className="tabular px-2 py-1.5 text-right">{formatMoney(p.ad_spend)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  );
}
