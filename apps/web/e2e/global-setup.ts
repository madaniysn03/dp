import { authAdminUrl, newUser, saveUser, serviceToken } from "./env";

/** Crée un compte pilote de test éphémère dans le GoTrue LOCAL (jamais un service distant). */
export default async function globalSetup() {
  const admin = authAdminUrl();
  if (!/^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(admin)) throw new Error("E2E : service d'authentification local requis.");
  const u = newUser();
  const token = serviceToken();
  const res = await fetch(`${admin}/admin/users`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, apikey: token, "Content-Type": "application/json" },
    body: JSON.stringify({ email: u.email, password: u.password, email_confirm: true }),
  });
  if (!res.ok) throw new Error(`Création du compte E2E impossible (${res.status})`);
  u.id = ((await res.json()) as { id: string }).id;
  saveUser(u);
}
