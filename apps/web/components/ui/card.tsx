import clsx from "clsx";

export function Card({ className, children }: { className?: string; children: React.ReactNode }) {
  return (
    <section className={clsx("rounded-[--radius-card] border border-line bg-surface shadow-[--shadow-card]", className)}>
      {children}
    </section>
  );
}
