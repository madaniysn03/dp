import clsx from "clsx";

const tones = {
  neutral: "bg-canvas text-ink-soft border-line",
  accent: "bg-accent-soft text-accent border-accent/20",
  positive: "bg-positive-soft text-positive border-positive/20",
  negative: "bg-negative-soft text-negative border-negative/20",
  warning: "bg-warning-soft text-warning border-warning/20",
};

export function Badge({ tone = "neutral", children }: { tone?: keyof typeof tones; children: React.ReactNode }) {
  return (
    <span className={clsx("inline-flex items-center rounded-md border px-1.5 py-0.5 text-xs font-medium", tones[tone])}>
      {children}
    </span>
  );
}
