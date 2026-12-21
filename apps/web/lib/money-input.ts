/** Saisie d'un montant MAD : « 249,50 » ou « 249.50 » → "249.50". Vide → null (inconnu). Jamais de float. */
export function parseMoneyInput(raw: string): { ok: true; value: string | null } | { ok: false; error: string } {
  const s = raw.trim().replace(/\s|\u202f/g, "").replace(/(DH|MAD)$/i, "");
  if (s === "") return { ok: true, value: null };
  const m = /^(\d+)(?:[.,](\d{1,2}))?$/.exec(s);
  if (!m) return { ok: false, error: "Montant invalide (ex. 249,50). 2 décimales maximum, pas de signe." };
  const frac = (m[2] ?? "").padEnd(2, "0");
  return { ok: true, value: `${m[1].replace(/^0+(?=\d)/, "")}.${frac}` };
}

export function moneyToInput(v: string | null | undefined): string {
  return v === null || v === undefined ? "" : v.replace(".", ",");
}
