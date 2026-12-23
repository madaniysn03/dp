import { describe, expect, it } from "vitest";
import { scopedHref } from "@/lib/scope";

describe("scopedHref", () => {
  it("laisse les liens inchangés dans l'espace connecté", () => {
    expect(scopedHref("/app", "/app/settings")).toBe("/app/settings");
  });
  it("réécrit les sections disponibles en démo publique", () => {
    expect(scopedHref("/demo", "/app")).toBe("/demo");
    expect(scopedHref("/demo", "/app?start=2026-01-01")).toBe("/demo?start=2026-01-01");
    expect(scopedHref("/demo", "/app/orders/abc")).toBe("/demo/orders/abc");
    expect(scopedHref("/demo", "/app/products?start=x")).toBe("/demo/products?start=x");
  });
  it("neutralise les sections absentes de la démo (pas de lien mort)", () => {
    expect(scopedHref("/demo", "/app/imports")).toBeNull();
    expect(scopedHref("/demo", "/app/settings")).toBeNull();
  });
  it("ne touche pas aux autres liens", () => {
    expect(scopedHref("/demo", "/applications")).toBe("/applications");
    expect(scopedHref("/demo", "/login")).toBe("/login");
  });
});
