import clsx from "clsx";
import { AlertTriangle, CheckCircle2, Info, XCircle } from "lucide-react";

const variants = {
  info: { cls: "border-accent/30 bg-accent-soft text-ink", Icon: Info },
  success: { cls: "border-positive/30 bg-positive-soft text-ink", Icon: CheckCircle2 },
  warning: { cls: "border-warning/30 bg-warning-soft text-ink", Icon: AlertTriangle },
  error: { cls: "border-negative/30 bg-negative-soft text-ink", Icon: XCircle },
};

export function Alert({
  variant = "info",
  title,
  children,
  action,
}: {
  variant?: keyof typeof variants;
  title?: string;
  children?: React.ReactNode;
  action?: React.ReactNode;
}) {
  const { cls, Icon } = variants[variant];
  return (
    <div role={variant === "error" ? "alert" : "status"} className={clsx("flex gap-3 rounded-lg border p-3 text-sm", cls)}>
      <Icon className="mt-0.5 size-4 shrink-0" aria-hidden />
      <div className="flex-1">
        {title && <p className="font-medium">{title}</p>}
        {children && <div className="text-ink-soft">{children}</div>}
      </div>
      {action}
    </div>
  );
}
