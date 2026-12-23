import { createHmac, randomBytes } from "node:crypto";
import { mkdirSync, readFileSync, writeFileSync, existsSync } from "node:fs";
import { join } from "node:path";

export const ROOT = join(__dirname, "..", "..", "..");
export const API = "http://localhost:8000/api/v1";
const STATE = join(__dirname, ".auth", "user.json");

/** Lit le .env racine (local uniquement) sans l'afficher. */
export function rootEnv(): Record<string, string> {
  const out: Record<string, string> = {};
  for (const line of readFileSync(join(ROOT, ".env"), "utf8").split("\n")) {
    const m = line.match(/^([A-Z0-9_]+)=(.*)$/);
    if (m) out[m[1]] = m[2].replace(/^["']|["']$/g, "");
  }
  return out;
}

function b64url(b: Buffer | string) {
  return Buffer.from(b).toString("base64url");
}

/** Jeton service_role local (signé avec le secret GoTrue local) pour l'API admin d'authentification. */
export function serviceToken(): string {
  const env = rootEnv();
  const now = Math.floor(Date.now() / 1000);
  const head = b64url(JSON.stringify({ alg: "HS256", typ: "JWT" }));
  const body = b64url(JSON.stringify({ role: "service_role", iss: env.AUTH_JWT_ISSUER, iat: now, exp: now + 600 }));
  const sig = createHmac("sha256", env.AUTH_JWT_SECRET).update(`${head}.${body}`).digest("base64url");
  return `${head}.${body}.${sig}`;
}

export type TestUser = { id: string; email: string; password: string };

export function newUser(): TestUser {
  return { id: "", email: `e2e-${randomBytes(4).toString("hex")}@example.com`, password: randomBytes(18).toString("base64url") };
}

export function saveUser(u: TestUser) {
  mkdirSync(join(__dirname, ".auth"), { recursive: true });
  writeFileSync(STATE, JSON.stringify(u), { mode: 0o600 });
}

export function loadUser(): TestUser | null {
  return existsSync(STATE) ? (JSON.parse(readFileSync(STATE, "utf8")) as TestUser) : null;
}

export function authAdminUrl(): string {
  return (rootEnv().AUTH_ADMIN_URL || "http://localhost:9999").replace(/\/$/, "");
}
