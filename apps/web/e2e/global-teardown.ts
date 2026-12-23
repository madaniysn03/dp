import { rmSync } from "node:fs";
import { join } from "node:path";
import { API, authAdminUrl, loadUser, serviceToken } from "./env";

/** Supprime les boutiques restantes du compte de test (parcours interrompu), puis le compte lui-même. */
export default async function globalTeardown() {
  const u = loadUser();
  if (!u) return;
  const auth = authAdminUrl();
  const login = await fetch(`${auth}/token?grant_type=password`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email: u.email, password: u.password }),
  });
  if (login.ok) {
    const { access_token } = (await login.json()) as { access_token: string };
    const h = { Authorization: `Bearer ${access_token}`, "Content-Type": "application/json" };
    const stores = (await (await fetch(`${API}/stores`, { headers: h })).json()) as { id: string; name: string }[];
    for (const s of stores) {
      await fetch(`${API}/stores/${s.id}`, { method: "DELETE", headers: h, body: JSON.stringify({ confirm_name: s.name }) });
    }
  }
  const token = serviceToken();
  await fetch(`${auth}/admin/users/${u.id}`, { method: "DELETE", headers: { Authorization: `Bearer ${token}`, apikey: token } });
  rmSync(join(__dirname, ".auth"), { recursive: true, force: true });
}
