import clsx from "clsx";
import { useId } from "react";

type Props = React.SelectHTMLAttributes<HTMLSelectElement> & { label: string; error?: string; hint?: string; hideLabel?: boolean };

export function Select({ label, error, hint, hideLabel, className, id, children, ...rest }: Props) {
  const autoId = useId();
  const sid = id ?? autoId;
  return (
    <div className={clsx("flex flex-col gap-1.5", className)}>
      <label htmlFor={sid} className={clsx("text-sm font-medium text-ink", hideLabel && "sr-only")}>
        {label}
      </label>
      <select
        id={sid}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${sid}-error` : hint ? `${sid}-hint` : undefined}
        className={clsx(
          "h-10 rounded-lg border bg-surface px-3 text-sm text-ink",
          error ? "border-negative" : "border-line-strong focus:border-accent",
        )}
        {...rest}
      >
        {children}
      </select>
      {hint && !error && <p id={`${sid}-hint`} className="text-xs text-ink-muted">{hint}</p>}
      {error && <p id={`${sid}-error`} className="text-xs text-negative">{error}</p>}
    </div>
  );
}
