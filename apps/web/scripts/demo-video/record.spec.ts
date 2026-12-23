import { type CDPSession, type Page, test } from "@playwright/test";
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";

/**
 * Scénario de la vidéo de démo (docs/demo-guide.md), joué sur la démo publique FICTIVE.
 * Capture les images via le protocole Chrome (Page.startScreencast) : aucun outil externe.
 * Sorties : OUT/frames/*.jpg + OUT/frames.json (horodatage) + OUT/captions.json, encodés ensuite par encode.swift.
 */
const OUT = process.env.DEMO_OUT ?? join(__dirname, "out");
const VOICE_DIR = join(__dirname, "voice");
const NARRATION = JSON.parse(readFileSync(join(__dirname, "narration.json"), "utf8")) as { lines: { id: string; text: string }[] };
const TEXT = Object.fromEntries(NARRATION.lines.map((l) => [l.id, l.text]));
// Durée de chaque phrase de la voix off (voice/durations.json, produit par tts.py + durations.swift) ; sans voix : sous-titres.
const DURATIONS: Record<string, number> = existsSync(join(VOICE_DIR, "durations.json"))
  ? JSON.parse(readFileSync(join(VOICE_DIR, "durations.json"), "utf8")) : {};
const WITH_VOICE = Object.keys(DURATIONS).length > 0 && process.env.DEMO_SUBTITLES !== "1";
const GAP = 0.5; // silence minimal entre deux phrases
const API = "http://localhost:8000/api/v1";

type Cap = { id: string; start: number; end: number; text: string };
const captions: Cap[] = [];
let t0 = 0;
const now = () => (Date.now() - t0) / 1000;

const OVERLAY = `
(() => {
  const css = \`
    nextjs-portal, [data-nextjs-toast], #__next-build-watcher { display: none !important; }
    html { scroll-behavior: smooth; }
    #demo-cap { position: fixed; left: 50%; bottom: 28px; transform: translateX(-50%); z-index: 2147483647;
      max-width: 1040px; padding: 12px 22px; border-radius: 12px; background: rgba(23,32,51,.92); color: #fff;
      font: 500 21px/1.35 Inter, system-ui, sans-serif; text-align: center; box-shadow: 0 6px 24px rgba(0,0,0,.25);
      transition: opacity .25s; }
    #demo-cap:empty { opacity: 0; }
    #demo-card { position: fixed; inset: 0; z-index: 2147483647; display: flex; flex-direction: column; align-items: center;
      justify-content: center; gap: 14px; background: #136b73; color: #fff; font-family: Inter, system-ui, sans-serif; text-align: center; }
    #demo-card h1 { font-size: 52px; font-weight: 700; margin: 0; }
    #demo-card p { font-size: 24px; margin: 0; opacity: .92; max-width: 900px; }
    #demo-card small { font-size: 17px; opacity: .8; margin-top: 18px; }
    .demo-hl { outline: 3px solid #f5b301 !important; outline-offset: 4px !important; border-radius: 8px; transition: outline .2s; }
  \`;
  const mount = () => {
    if (document.getElementById("demo-cap")) return;
    const s = document.createElement("style"); s.textContent = css; document.documentElement.appendChild(s);
    const c = document.createElement("div"); c.id = "demo-cap"; c.setAttribute("aria-live", "polite");
    c.textContent = sessionStorage.getItem("demo-cap") ?? "";
    document.documentElement.appendChild(c);
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mount); else mount();
  window.__setCap = (t) => { sessionStorage.setItem("demo-cap", t); mount(); document.getElementById("demo-cap").textContent = t; };
})();`;

let current: Cap | null = null;
/** Passe à la phrase `id` : attend d'abord que la précédente ait eu le temps d'être dite en entier. */
async function say(page: Page, id: string | null) {
  if (current) {
    const min = (DURATIONS[current.id] ?? 0) + GAP;
    const left = current.start + min - now();
    if (left > 0) await page.waitForTimeout(left * 1000);
    current.end = now();
  }
  current = id ? { id, start: now(), end: 0, text: TEXT[id] } : null;
  if (current) captions.push(current);
  if (!WITH_VOICE) await page.evaluate((t) => (window as unknown as { __setCap: (t: string) => void }).__setCap(t), current?.text ?? "");
}

async function showCard(page: Page, html: string) {
  await page.evaluate((h) => {
    document.getElementById("demo-card")?.remove();
    const d = document.createElement("div"); d.id = "demo-card"; d.innerHTML = h; document.documentElement.appendChild(d);
  }, html);
}

async function scrollTo(page: Page, selector: string, pause = 1800) {
  await page.locator(selector).first().evaluate((el) => el.scrollIntoView({ behavior: "smooth", block: "center" }));
  await page.waitForTimeout(pause);
}

async function scrollBy(page: Page, dy: number, pause: number) {
  await page.evaluate((y) => window.scrollBy({ top: y, behavior: "smooth" }), dy);
  await page.waitForTimeout(pause);
}

async function highlight(page: Page, locator: ReturnType<Page["locator"]>, ms = 1400) {
  await locator.scrollIntoViewIfNeeded();
  await locator.evaluate((el) => el.classList.add("demo-hl"));
  await page.waitForTimeout(ms);
  await locator.evaluate((el) => el.classList.remove("demo-hl")).catch(() => {});
}

async function settle(page: Page) {
  await page.waitForLoadState("networkidle");
  await page.waitForTimeout(600);
}

test("vidéo de démonstration", async ({ page, request }) => {
  rmSync(OUT, { recursive: true, force: true });
  mkdirSync(join(OUT, "frames"), { recursive: true });
  const demo = (await (await request.get(`${API}/public/demo`)).json()) as { range: { start: string; end: string } };
  const P = `start=${demo.range.start}&end=${demo.range.end}`;

  await page.addInitScript(OVERLAY);
  // Préchargement (compilation des pages en développement) hors enregistrement
  for (const p of ["/", "/demo", `/demo/orders?${P}`, `/demo/products?${P}`, `/demo/delivery?${P}`, `/demo/cash?${P}`]) {
    await page.goto(p);
    await settle(page);
  }
  await page.goto("/");
  await settle(page);
  await page.evaluate(() => sessionStorage.setItem("demo-cap", ""));
  const TITLE = "<h1>COD Profit Tracker</h1><p>La rentabilité réelle de vos ventes en paiement à la livraison</p><small>Démonstration — données entièrement fictives</small>";
  await showCard(page, TITLE); // visible dès la première image
  await page.waitForTimeout(300);

  // ── Capture ─────────────────────────────────────────────
  const cdp: CDPSession = await page.context().newCDPSession(page);
  const frames: { file: string; t: number }[] = [];
  let n = 0;
  cdp.on("Page.screencastFrame", async (f) => {
    const file = `f${String(n++).padStart(5, "0")}.jpg`;
    writeFileSync(join(OUT, "frames", file), Buffer.from(f.data, "base64"));
    frames.push({ file, t: now() });
    await cdp.send("Page.screencastFrameAck", { sessionId: f.sessionId }).catch(() => {});
  });
  t0 = Date.now();
  await cdp.send("Page.startScreencast", { format: "jpeg", quality: 88, maxWidth: 1280, maxHeight: 720, everyNthFrame: 1 });

  // 1. Titre
  await say(page, "intro");
  await say(page, null); // carte affichée pendant toute la phrase
  await page.evaluate(() => document.getElementById("demo-card")?.remove());

  // 2. Problème
  await say(page, "problem1");
  await page.waitForTimeout(3500);
  await say(page, "problem2");
  await scrollBy(page, 560, 3500);

  // 3. Tableau de bord de la démo
  await page.goto(`/demo?${P}`);
  await settle(page);
  await say(page, "dash1");
  await highlight(page, page.locator("dl > div").filter({ hasText: "CA net réalisé" }).first(), 2200);
  await highlight(page, page.locator("dl > div").filter({ hasText: "Contribution après publicité" }).first(), 2600);
  await say(page, "dash2");
  await highlight(page, page.getByText("Données à compléter").first().locator("xpath=ancestor::*[@role='alert' or @role='status' or self::section][1]"), 3200).catch(async () => page.waitForTimeout(3200));
  await say(page, "dash3");
  await scrollTo(page, "#kpi-rates", 3800);
  await say(page, "dash4");
  await scrollTo(page, "text=Coûts directs", 4200);

  // 4. Commandes refusées
  await say(page, "orders1");
  await page.goto(`/demo/orders?${P}&status=REFUSED`);
  await settle(page);
  await page.waitForTimeout(2200);
  const first = page.getByRole("link", { name: /^DEMO-/ }).first();
  await highlight(page, first, 1200);
  await first.click();
  await settle(page);
  await page.waitForTimeout(2500);
  await say(page, "orders2");
  await scrollBy(page, 460, 4600);

  // 5. Produits
  await say(page, "products");
  await page.goto(`/demo/products?${P}`);
  await settle(page);
  await page.waitForTimeout(4800);

  // 6. Livraison
  await say(page, "delivery");
  await page.goto(`/demo/delivery?${P}`);
  await settle(page);
  await page.waitForTimeout(3000);
  await scrollTo(page, "#queue-title", 3000);

  // 7. Trésorerie
  await say(page, "cash");
  await page.goto(`/demo/cash?${P}`);
  await settle(page);
  await page.waitForTimeout(3500);
  await scrollTo(page, "#rec-title", 3500);

  // 8. Appel à l'action
  await say(page, "cta");
  await page.goto("/#acces-pilote");
  await settle(page);
  await page.waitForTimeout(4200);

  // 9. Fin
  await showCard(page, "<h1>COD Profit Tracker</h1><p>Demandez un accès pilote depuis la page d'accueil</p><small>Toutes les données de cette vidéo sont fictives.</small>");
  await say(page, "outro");
  await say(page, null);
  await page.waitForTimeout(1000);
  await cdp.send("Page.stopScreencast");
  const end = now();
  if (current) current.end = end;
  writeFileSync(join(OUT, "frames.json"), JSON.stringify({ duration: end, frames }, null, 1));
  writeFileSync(join(OUT, "captions.json"), JSON.stringify(captions, null, 1));
  console.log(`DURATION ${end.toFixed(1)} s, ${frames.length} images`);
});
