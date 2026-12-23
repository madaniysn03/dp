"use client";

import clsx from "clsx";
import { FlaskConical, LayoutDashboard, Package, ShoppingBag, Truck, Wallet } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { createContext, useContext, useEffect, useState } from "react";
import { Brand } from "@/components/app/brand";
import { ErrorBlock, LoadingBlock } from "@/components/ui/states";
import { api, ApiError } from "@/lib/api";
import { PUBLIC_DEMO_SCOPE, ScopeProvider } from "@/lib/scope";
import type { Store } from "@/lib/types";
import { SkipLink } from "@/components/ui/skip-link";

type DemoInfo = { store: Store; range: { start: string | null; end: string | null }; label: string };

const DemoContext = createContext<DemoInfo | null>(null);

export function useDemoStore(): Store {
  const ctx = useContext(DemoContext);
  if (!ctx) throw new Error("useDemoStore hors de la démonstration");
  return ctx.store;
}

const NAV = [
  { href: "/demo", label: "Vue d'ensemble", icon: LayoutDashboard },
  { href: "/demo/orders", label: "Commandes", icon: ShoppingBag },
  { href: "/demo/products", label: "Produits", icon: Package },
  { href: "/demo/delivery", label: "Livraison", icon: Truck },
  { href: "/demo/cash", label: "Trésorerie", icon: Wallet },
];

/** Démonstration publique : sans session, lecture seule, données fictives uniquement. */
export function DemoArea({ children }: { children: React.ReactNode }) {
  const [info, setInfo] = useState<DemoInfo | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [nonce, setNonce] = useState(0);
  const pathname = usePathname();
  const params = useSearchParams();
  const router = useRouter();

  useEffect(() => {
    api<DemoInfo>("", { publicDemo: true }).then(setInfo, (e: unknown) =>
      setError(e instanceof ApiError ? e.message : "Démonstration indisponible."),
    );
  }, [nonce]);

  // Le jeu fictif couvre une période fixe : on l'affiche par défaut (sinon « 30 derniers jours » serait vide).
  const needsRange = Boolean(info?.range.start && info.range.end && !params.get("start"));
  useEffect(() => {
    if (!needsRange || !info?.range.start || !info.range.end) return;
    const next = new URLSearchParams(params);
    next.set("start", info.range.start);
    next.set("end", info.range.end);
    router.replace(`${pathname}?${next}`, { scroll: false });
  }, [needsRange, info, params, pathname, router]);

  const q = info?.range.start ? `?start=${params.get("start") ?? info.range.start}&end=${params.get("end") ?? info.range.end}` : "";

  return (
    <div className="flex min-h-screen flex-col">
      <SkipLink />
      <div role="note" className="flex flex-wrap items-center justify-center gap-x-3 gap-y-1 bg-ink px-4 py-2 text-center text-sm text-white">
        <FlaskConical className="size-4 shrink-0" aria-hidden />
        <span><strong>Démonstration</strong> — boutique, produits, commandes et transporteurs entièrement fictifs. Lecture seule.</span>
        <Link href="/#acces-pilote" className="font-medium underline underline-offset-2">Demander un accès pilote</Link>
      </div>
      <header className="flex flex-wrap items-center gap-x-6 gap-y-2 border-b border-line bg-surface px-4 py-3 lg:px-8">
        <Link href="/" aria-label="COD Profit Tracker, accueil"><Brand /></Link>
        <nav aria-label="Démonstration" className="-mx-1 flex max-w-full gap-1 overflow-x-auto">
          {NAV.map(({ href, label, icon: Icon }) => {
            const active = pathname === href || (href !== "/demo" && pathname.startsWith(`${href}/`));
            return (
              <Link key={href} href={`${href}${q}`} aria-current={active ? "page" : undefined}
                className={clsx("flex shrink-0 items-center gap-2 rounded-lg px-3 py-1.5 text-sm font-medium",
                  active ? "bg-accent-soft text-accent" : "text-ink-soft hover:bg-canvas hover:text-ink")}>
                <Icon className="size-4" aria-hidden />{label}
              </Link>
            );
          })}
        </nav>
        <Link href="/login" className="ml-auto text-sm font-medium text-accent hover:underline">Se connecter</Link>
      </header>
      <main id="contenu" tabIndex={-1} className="flex-1 px-4 py-6 outline-none lg:px-8">
        {error && <div className="mx-auto max-w-xl"><ErrorBlock message={error} onRetry={() => { setError(null); setNonce((n) => n + 1); }} /></div>}
        {!info && !error && <LoadingBlock rows={4} />}
        {info && !needsRange && (
          <DemoContext.Provider value={info}>
            <ScopeProvider value={PUBLIC_DEMO_SCOPE}>{children}</ScopeProvider>
          </DemoContext.Provider>
        )}
      </main>
    </div>
  );
}
