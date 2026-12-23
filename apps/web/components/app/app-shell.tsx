"use client";

import clsx from "clsx";
import { FileText, FileUp, LayoutDashboard, LogOut, Megaphone, Menu, Package, Settings, ShoppingBag, Truck, Wallet, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import { Brand } from "@/components/app/brand";
import { useAuth } from "@/components/app/auth-provider";
import { DemoBanner, StoreSwitcher } from "@/components/app/store-switcher";
import { SkipLink } from "@/components/ui/skip-link";

/** Navigation : seules les sections réellement livrées sont listées (pas de lien inerte). */
const NAV = [
  { href: "/app", label: "Vue d'ensemble", icon: LayoutDashboard },
  { href: "/app/orders", label: "Commandes", icon: ShoppingBag },
  { href: "/app/products", label: "Produits", icon: Package },
  { href: "/app/ads", label: "Publicité", icon: Megaphone },
  { href: "/app/delivery", label: "Livraison", icon: Truck },
  { href: "/app/cash", label: "Trésorerie", icon: Wallet },
  { href: "/app/report", label: "Rapport", icon: FileText },
  { href: "/app/imports", label: "Imports", icon: FileUp },
  { href: "/app/settings", label: "Paramètres", icon: Settings },
];

export function AppShell({ email, children }: { email: string | null; children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { signOut } = useAuth();
  const [open, setOpen] = useState(false);

  const nav = (
    <nav aria-label="Navigation principale" className="flex flex-1 flex-col gap-1 p-3">
      {NAV.map(({ href, label, icon: Icon }) => {
        const active = pathname === href || (href !== "/app" && pathname.startsWith(`${href}/`));
        return (
          <Link
            key={href}
            href={href}
            onClick={() => setOpen(false)}
            aria-current={active ? "page" : undefined}
            className={clsx(
              "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium",
              active ? "bg-accent-soft text-accent" : "text-ink-soft hover:bg-canvas hover:text-ink",
            )}
          >
            <Icon className="size-4" aria-hidden />
            {label}
          </Link>
        );
      })}
    </nav>
  );

  async function logout() {
    await signOut();
    router.replace("/login");
  }

  return (
    <div className="flex min-h-screen">
      <SkipLink />
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r border-line bg-surface lg:flex print:hidden">
        <div className="flex h-14 items-center border-b border-line px-4">
          <Brand />
        </div>
        {nav}
      </aside>

      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Menu">
          <button className="absolute inset-0 bg-ink/30" aria-label="Fermer le menu" onClick={() => setOpen(false)} />
          <aside className="relative flex h-full w-64 flex-col bg-surface shadow-xl">
            <div className="flex h-14 items-center justify-between border-b border-line px-4">
              <Brand />
              <button onClick={() => setOpen(false)} className="rounded-md p-2 hover:bg-canvas" aria-label="Fermer le menu">
                <X className="size-5" aria-hidden />
              </button>
            </div>
            {nav}
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 print:hidden items-center gap-3 border-b border-line bg-surface/95 px-4 backdrop-blur lg:px-6">
          <button
            className="rounded-md p-2 hover:bg-canvas lg:hidden"
            onClick={() => setOpen(true)}
            aria-label="Ouvrir le menu"
            aria-expanded={open}
          >
            <Menu className="size-5" aria-hidden />
          </button>
          <StoreSwitcher />
          <div className="ml-auto flex items-center gap-3">
            <span className="hidden truncate text-sm text-ink-muted sm:inline">{email}</span>
            <button
              onClick={logout}
              className="inline-flex items-center gap-2 rounded-lg px-3 py-2 text-sm text-ink-soft hover:bg-canvas hover:text-ink"
            >
              <LogOut className="size-4" aria-hidden />
              <span>Déconnexion</span>
            </button>
          </div>
        </header>
        <DemoBanner />
        <main id="contenu" tabIndex={-1} className="flex-1 px-4 py-6 outline-none lg:px-8 print:p-0">{children}</main>
      </div>
    </div>
  );
}
