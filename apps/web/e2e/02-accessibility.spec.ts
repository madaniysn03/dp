import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";
import { loadUser } from "./env";

/**
 * Accessibilité (CDC : WCAG 2.2 AA visé) — contrôles automatisés axe-core (règles WCAG 2.0/2.1/2.2 A et AA),
 * largeurs 360/768/1280/1440, clavier et focus. Ne remplace pas un audit manuel (lecteur d'écran, zoom 200 %).
 * S'exécute après 01-journeys : le compte de test possède alors l'espace de démonstration privé.
 */
const WIDTHS = [360, 768, 1280, 1440];
const PERIOD = "start=2026-10-24&end=2026-12-20";

async function login(page: Page) {
  const u = loadUser()!;
  await page.goto("/login");
  await page.getByLabel("Email professionnel").fill(u.email);
  await page.getByLabel("Mot de passe").fill(u.password);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await page.waitForURL(/\/app/);
}

async function audit(page: Page, label: string) {
  await page.waitForLoadState("networkidle");
  await expect(page.locator("[aria-busy=true], [role=status]:has-text('Chargement')")).toHaveCount(0);
  const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
  const issues = r.violations.map((v) => `${v.id} (${v.impact}) : ${v.nodes.slice(0, 3).map((n) => n.target.join(" ")).join(" | ")}`);
  expect(issues, label).toEqual([]);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow, `${label} : débordement horizontal`).toBeLessThanOrEqual(0);
  expect(await page.locator("h1").count(), `${label} : un seul h1`).toBe(1);
}

const PUBLIC = ["/", "/login", "/demo", `/demo/orders?${PERIOD}`, `/demo/products?${PERIOD}`, `/demo/delivery?${PERIOD}`, `/demo/cash?${PERIOD}`];
const PRIVATE = ["/app", "/app/orders", "/app/products", "/app/ads", "/app/delivery", "/app/cash", "/app/report", "/app/imports", "/app/settings"];

for (const width of WIDTHS) {
  test(`axe + mise en page — pages publiques — ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    for (const path of PUBLIC) {
      await page.goto(path);
      await audit(page, `${path} @${width}`);
    }
  });

  test(`axe + mise en page — espace connecté — ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await login(page);
    for (const path of PRIVATE) {
      await page.goto(`${path}?${PERIOD}`);
      await audit(page, `${path} @${width}`);
    }
  });
}

test("clavier : lien d'évitement, focus visible, navigation sans souris", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await login(page);
  await page.goto(`/app?${PERIOD}`);
  const skip = page.getByRole("link", { name: "Aller au contenu" });
  // En développement, le badge Next.js Dev Tools précède la page dans l'ordre de tabulation (absent en production).
  for (let i = 0; i < 3 && !(await skip.evaluate((el) => el === document.activeElement)); i++) await page.keyboard.press("Tab");
  await expect(skip).toBeFocused();
  await expect(skip).toBeInViewport();
  await page.keyboard.press("Enter");
  await expect(page.locator("main#contenu")).toBeFocused();
  // Chaque élément atteint au clavier a un indicateur de focus visible
  const seen = new Set<string>();
  for (let i = 0; i < 25; i++) {
    await page.keyboard.press("Tab");
    const info = await page.evaluate(() => {
      const el = document.activeElement as HTMLElement | null;
      if (!el || el === document.body) return null;
      const cs = getComputedStyle(el);
      const r = el.getBoundingClientRect();
      const key = `${el.tagName}:${el.textContent?.trim().slice(0, 30)}`;
      // Champ date : Chrome dessine son propre anneau sur le segment interne (shadow DOM), non lisible ici.
      const outline = (el instanceof HTMLInputElement && el.type === "date") || (cs.outlineStyle !== "none" && parseFloat(cs.outlineWidth) >= 2);
      // WCAG 2.5.8 : ≥ 24×24 px, ou lien intégré dans une phrase, ou cible espacée (cercle de 24 px centré
      // sur la cible sans intersection avec une autre cible).
      let target = Math.min(r.width, r.height) >= 24 || cs.display === "inline";
      if (!target) {
        const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
        const others = Array.from(document.querySelectorAll<HTMLElement>("a[href], button, input, select, textarea, summary, [tabindex='0']"))
          .filter((o) => o !== el && !o.contains(el) && !el.contains(o) && o.offsetParent !== null);
        target = others.every((o) => {
          const b = o.getBoundingClientRect();
          const dx = Math.max(b.left - cx, 0, cx - b.right), dy = Math.max(b.top - cy, 0, cy - b.bottom);
          return Math.hypot(dx, dy) >= 12;
        });
      }
      return { key, outline, target };
    });
    if (!info) continue;
    expect(info.outline, `focus visible sur ${info.key}`).toBe(true);
    expect(info.target, `taille ou espacement de cible (2.5.8) : ${info.key}`).toBe(true);
    seen.add(info.key);
  }
  expect(seen.size).toBeGreaterThan(5);
  // Navigation principale au clavier
  await page.getByRole("navigation", { name: "Navigation principale" }).getByRole("link", { name: "Commandes" }).focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/app\/orders/);
});
