import { expect, type Page, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { API, loadUser } from "./env";

/**
 * Les 10 parcours du CDC §13.3, enchaînés sur un même compte de test éphémère (ordre significatif).
 * Données : jeu fictif calculé à la main (e2e/fixtures/README.md).
 */
test.describe.configure({ mode: "serial" });

const FX = join(__dirname, "fixtures");
const STORE = "Boutique E2E";
const PERIOD = "start=2026-12-10&end=2026-12-11";
const user = () => {
  const u = loadUser();
  if (!u) throw new Error("compte E2E absent");
  return u;
};

async function login(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email professionnel").fill(user().email);
  await page.getByLabel("Mot de passe").fill(user().password);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await page.waitForURL(/\/(app|onboarding)/);
}

async function importFile(page: Page, type: RegExp, file: string, { expectSuccess = true } = {}) {
  await page.goto("/app/imports");
  await page.getByRole("radio", { name: type }).check();
  await page.getByLabel("Fichier CSV").setInputFiles(join(FX, file));
  await page.getByRole("button", { name: "Lire le fichier" }).click();
  await page.getByRole("button", { name: "Voir l'aperçu" }).click();
  if (!expectSuccess) return;
  await page.getByRole("button", { name: "Valider l'import" }).click();
  await expect(page.getByText("Import validé")).toBeVisible();
}

async function useStore(page: Page, name: string) {
  const sel = page.getByLabel("Boutique affichée");
  if (await sel.count()) {
    await sel.selectOption({ label: name });
    await page.waitForURL(/\/app$/);
  }
}

async function apiToken(page: Page): Promise<string> {
  return page.evaluate(() => {
    for (const k of Object.keys(localStorage)) {
      const v = localStorage.getItem(k);
      if (v && v.includes("access_token")) return JSON.parse(v).access_token as string;
    }
    throw new Error("session absente");
  });
}

function kpi(page: Page, label: string) {
  return page.locator("dl > div").filter({ has: page.getByText(label, { exact: true }) }).locator("dd").first();
}

let realStoreId = "";

test("1. Pilote → onboarding → données démo", async ({ page }) => {
  await login(page);
  await expect(page).toHaveURL(/\/onboarding/);
  await page.getByRole("button", { name: "Créer l'espace de démonstration" }).click();
  await expect(page.getByRole("note").filter({ hasText: "Espace de démonstration" })).toBeVisible({ timeout: 30_000 });
  await expect(kpi(page, "Contribution après publicité")).toContainText("DH");
  await expect(page.getByLabel("Boutique affichée")).toHaveCount(0); // une seule boutique pour l'instant
});

test("10. Fichier invalide → correction → succès (boutique réelle vierge)", async ({ page }) => {
  await login(page);
  await page.goto("/onboarding");
  await page.getByLabel("Nom de la boutique").fill(STORE);
  await page.getByLabel("Emballage (DH)").fill("5");
  await page.getByLabel("Commission fixe (DH)").fill("10");
  await page.getByLabel("Autres frais variables (DH)").fill("abc");
  await page.getByRole("button", { name: "Créer ma boutique" }).click();
  await expect(page.getByText(/montant|nombre/i).first()).toBeVisible(); // erreur de saisie affichée
  await page.getByLabel("Autres frais variables (DH)").fill("0");
  await page.getByRole("button", { name: "Créer ma boutique" }).click();
  await page.waitForURL(/\/app$/);
  await expect(page.getByText("Démarrage : 0/5 imports")).toBeVisible();

  await importFile(page, /^Commandes/, "commandes_invalide.csv", { expectSuccess: false });
  await expect(page.getByRole("button", { name: "Valider l'import" })).toBeDisabled();
  await expect(page.getByText("Corrigez le fichier")).toBeVisible();
  await page.getByRole("button", { name: "Abandonner" }).click();
  await importFile(page, /^Commandes/, "commandes.csv");
  await expect(page.getByText(/3 créée\(s\)/)).toBeVisible();
  realStoreId = await page.evaluate(() => localStorage.getItem("cod.activeStoreId") ?? "");
});

test("2. Imports coûts, publicité, livraison → complétude → résultat exact", async ({ page }) => {
  await login(page);
  await useStore(page, STORE);
  await importFile(page, /^Coûts produits/, "couts_produits.csv");
  await importFile(page, /^Dépenses publicitaires/, "depenses_publicitaires.csv");
  await importFile(page, /^Livraison/, "livraison.csv");
  // Le coût produit ne s'applique pas rétroactivement sans action explicite
  await page.goto(`/app/products?${PERIOD}`);
  await page.getByRole("link", { name: "E2E-S1" }).click();
  const apply = page.locator("form").filter({ has: page.getByRole("button", { name: "Voir l'impact" }) });
  await apply.getByLabel("Coût unitaire (DH)").fill("100");
  await apply.getByRole("button", { name: "Voir l'impact" }).click();
  await page.getByRole("button", { name: "Confirmer l'application" }).click();
  // Coût figé sur les 3 lignes ; consommé seulement pour les unités vendues ou perdues (E2E-2 refusée : 0).
  await expect(page.getByText("3 ligne(s) mise(s) à jour sur 3 commande(s).")).toBeVisible();

  await page.goto(`/app?${PERIOD}`);
  await page.getByRole("button", { name: "Oui, elles sont complètes" }).click();
  await expect(kpi(page, "Contribution avant publicité")).toContainText("365,00");
  await expect(kpi(page, "Dépenses publicitaires")).toContainText("50,00");
  await expect(kpi(page, "Contribution après publicité")).toContainText("315,00");
});

test("3. Filtrer période et produit → KPI, table et export", async ({ page }) => {
  await login(page);
  await useStore(page, STORE);
  await page.goto("/app?start=2026-12-10&end=2026-12-10");
  await expect(kpi(page, "Contribution avant publicité")).toContainText("110,00"); // 155 − 45
  await page.goto(`/app/products?${PERIOD}`);
  await page.getByRole("link", { name: "E2E-S1" }).click();
  await expect(page.getByRole("link", { name: "E2E-1" })).toBeVisible();
  await expect(page.getByRole("link", { name: "E2E-3" })).toBeVisible();
  await page.goto(`/app/orders?${PERIOD}&status=REFUSED`);
  await expect(page.getByRole("link", { name: /^E2E-/ })).toHaveCount(1);
  await page.goto(`/app/report?${PERIOD}`);
  const [dl] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Commandes CSV" }).click()]);
  const csv = readFileSync((await dl.path())!, "utf8");
  expect(csv).toContain("E2E-1");
  expect(csv).toMatch(/E2E-2;[^\n]*;-45\.00;/);
  expect(csv).not.toMatch(/@|\+212/); // aucune coordonnée client
});

test("4. Corriger une anomalie → mise à jour et audit", async ({ page }) => {
  await login(page);
  await useStore(page, STORE);
  await page.goto(`/app/orders?${PERIOD}`);
  await page.getByRole("link", { name: "E2E-2" }).click();
  await page.getByRole("button", { name: "Corriger" }).click();
  await page.getByLabel(/Unités perdues — E2E-S1/).fill("1");
  await page.getByLabel("Motif (facultatif)").fill("Colis perdu par le transporteur");
  await page.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByText("Corrections manuelles")).toBeVisible();
  await expect(page.getByText(/Quantité perdue .* Colis perdu par le transporteur/)).toBeVisible();
  await expect(page.getByText("−145,00").first()).toBeVisible();
  await page.goto(`/app?${PERIOD}`);
  await expect(kpi(page, "Contribution avant publicité")).toContainText("265,00");
  await expect(kpi(page, "Contribution après publicité")).toContainText("215,00");
});

test("5. Import de versements → solde affiché, résultat inchangé", async ({ page }) => {
  await login(page);
  await useStore(page, STORE);
  await importFile(page, /^Versements/, "versements.csv");
  await importFile(page, /^Allocations de versements/, "allocations_versements.csv");
  await page.goto(`/app/cash?${PERIOD}`);
  const row = page.getByRole("row").filter({ has: page.getByRole("link", { name: "E2E-1" }) });
  await expect(row).toContainText("Rapproché");
  await expect(row).toContainText("270,00");
  await page.goto(`/app?${PERIOD}`);
  await expect(kpi(page, "Contribution avant publicité")).toContainText("265,00");
  await expect(kpi(page, "Contribution après publicité")).toContainText("215,00");
});

test("6. Recharger et se reconnecter → données persistées", async ({ page }) => {
  await login(page);
  await useStore(page, STORE);
  await page.goto(`/app?${PERIOD}`);
  await page.reload();
  await expect(kpi(page, "Contribution après publicité")).toContainText("215,00");
  await page.getByRole("button", { name: "Déconnexion" }).click();
  await page.waitForURL(/\/login/);
  await page.goto("/app");
  await page.waitForURL(/\/login/); // session détruite
  await login(page);
  await useStore(page, STORE);
  await page.goto(`/app?${PERIOD}`);
  await expect(kpi(page, "Contribution après publicité")).toContainText("215,00");
});

test("7. Démo publique : aucune donnée privée", async ({ page, request }) => {
  const calls: string[] = [];
  page.on("request", (r) => { if (r.url().startsWith(API)) calls.push(r.url()); });
  await page.goto("/demo");
  await expect(page.getByRole("note").filter({ hasText: "entièrement fictifs" })).toBeVisible();
  await expect(kpi(page, "Contribution après publicité")).toContainText("DH");
  await page.getByRole("link", { name: "Commandes" }).first().click();
  await expect(page.getByRole("link", { name: /^DEMO-/ }).first()).toBeVisible();
  const body = await page.locator("body").innerText();
  expect(body).not.toContain("E2E-");
  expect(body).not.toContain(STORE);
  expect(calls.length).toBeGreaterThan(0);
  expect(calls.every((u) => u.startsWith(`${API}/public/demo`))).toBe(true);
  expect(await page.getByRole("button", { name: /Corriger|Supprimer|Valider/ }).count()).toBe(0);
  // L'identifiant d'une boutique privée n'ouvre rien par la route publique
  expect((await request.get(`${API}/public/demo/stores/${realStoreId}/dashboard`)).status()).toBe(404);
  expect((await request.get(`${API}/stores/${realStoreId}/dashboard`)).status()).toBe(401);
});

test("8. Mobile, clavier, états d'erreur", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/login");
  await page.getByLabel("Email professionnel").fill(user().email);
  await page.getByLabel("Mot de passe").fill("mauvais-mot-de-passe");
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page.getByRole("alert")).toBeVisible();
  await login(page);
  await useStore(page, STORE);
  for (const path of ["/app", "/app/orders", "/app/products", "/app/cash", "/app/delivery", "/app/imports", "/app/settings", "/"]) {
    await page.goto(path.startsWith("/app") ? `${path}?${PERIOD}` : path);
    await page.waitForLoadState("networkidle");
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow, path).toBeLessThanOrEqual(0);
  }
  // Menu mobile au clavier : ouverture, focus visible, fermeture par Échap ou bouton
  await page.goto("/app");
  const open = page.getByRole("button", { name: "Ouvrir le menu" });
  await open.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Menu" });
  await expect(dialog).toBeVisible();
  await page.keyboard.press("Tab");
  const outline = await page.evaluate(() => getComputedStyle(document.activeElement as Element).outlineStyle);
  expect(outline).not.toBe("none");
  await dialog.getByRole("link", { name: "Commandes" }).click();
  await expect(page).toHaveURL(/\/app\/orders/);
  await expect(dialog).toBeHidden();
  // Erreur réseau : message lisible et bouton Réessayer
  await page.route(`${API}/stores/*/dashboard*`, (r) => r.abort());
  await page.goto("/app");
  await expect(page.getByRole("button", { name: "Réessayer" })).toBeVisible();
});

test("9. Supprimer une boutique de test → aucune donnée accessible", async ({ page }) => {
  await login(page);
  await useStore(page, STORE);
  const token = await apiToken(page);
  await page.goto("/app/settings");
  const confirm = page.getByLabel(`Saisissez « ${STORE} » pour confirmer`);
  await expect(page.getByRole("button", { name: "Supprimer la boutique" })).toBeDisabled();
  await confirm.fill(STORE);
  await page.getByRole("button", { name: "Supprimer la boutique" }).click();
  await page.waitForURL(/\/app$/);
  await expect(page.getByRole("note").filter({ hasText: "Espace de démonstration" })).toBeVisible(); // il reste la démo
  const h = { Authorization: `Bearer ${token}` };
  for (const path of ["", "/dashboard", "/orders", "/products", "/cash", "/imports", "/exports/orders.csv"]) {
    const r = await page.request.get(`${API}/stores/${realStoreId}${path}`, { headers: h });
    expect(r.status(), path).toBe(404);
  }
  const stores = (await (await page.request.get(`${API}/stores`, { headers: h })).json()) as { name: string }[];
  expect(stores.map((s) => s.name)).not.toContain(STORE);
});
