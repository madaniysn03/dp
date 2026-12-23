"use client";

import Link from "next/link";
import { createContext, useContext } from "react";

/**
 * Portée d'affichage : espace connecté (`/app`) ou démonstration publique (`/demo`, sans session, lecture seule).
 * En démo publique, les appels passent par `/public/demo/...` (mêmes calculs côté API) et aucune action
 * d'écriture n'est affichée.
 */
export type Scope = { base: "/app" | "/demo"; publicDemo: boolean; readOnly: boolean };

const ScopeContext = createContext<Scope>({ base: "/app", publicDemo: false, readOnly: false });
export const PUBLIC_DEMO_SCOPE: Scope = { base: "/demo", publicDemo: true, readOnly: true };

export function ScopeProvider({ value, children }: { value: Scope; children: React.ReactNode }) {
  return <ScopeContext.Provider value={value}>{children}</ScopeContext.Provider>;
}

export function useScope(): Scope {
  return useContext(ScopeContext);
}

/** Sections disponibles dans la démonstration publique. */
const DEMO_SECTIONS = ["", "/orders", "/products", "/delivery", "/cash"];

/**
 * Lien interne : en démo publique, `/app/...` devient `/demo/...` ; une section absente de la démo
 * (imports, paramètres…) est rendue comme simple texte, jamais comme un lien mort.
 */
export function scopedHref(base: Scope["base"], href: string): string | null {
  if (base === "/app" || !/^\/app(?=$|[/?#])/.test(href)) return href;
  const rest = href.slice(4);
  const section = rest.match(/^\/[^/?#]*/)?.[0] ?? "";
  return DEMO_SECTIONS.includes(section) ? base + rest : null;
}

export function ScopedLink({ href, children, ...props }: React.ComponentProps<typeof Link> & { href: string }) {
  const { base } = useScope();
  const target = scopedHref(base, href);
  if (target === null) return <span>{children}</span>;
  return <Link href={target} {...props}>{children}</Link>;
}
