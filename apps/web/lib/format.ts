/**
 * Formatage d'affichage fr-MA sans passer par des flottants.
 * Les montants arrivent de l'API en chaînes décimales ("17430.00") ; null = inconnu → « — ».
 */

const NNBSP = "\u202f"; // espace fine insécable (séparateur de milliers fr)

function groupThousands(intPart: string): string {
  return intPart.replace(/\B(?=(\d{3})+(?!\d))/g, NNBSP);
}

/** Arrondi décimal au demi supérieur (ROUND_HALF_UP, comme l'API), sur chaîne de chiffres. */
function roundHalfUp(int: string, frac: string, digits: number): [string, string] {
  const padded = (frac + "0".repeat(digits + 1)).slice(0, digits + 1);
  const kept = int + padded.slice(0, digits);
  if (Number(padded[digits]) < 5) return [int, padded.slice(0, digits)];
  const arr = kept.split("");
  let i = arr.length - 1;
  while (i >= 0) {
    if (arr[i] === "9") {
      arr[i] = "0";
      i--;
    } else {
      arr[i] = String(Number(arr[i]) + 1);
      break;
    }
  }
  const out = (i < 0 ? "1" : "") + arr.join("");
  const cut = out.length - digits;
  return [out.slice(0, cut) || "0", out.slice(cut)];
}

export function formatDecimal(value: string | null | undefined, fractionDigits = 2): string {
  if (value === null || value === undefined || value === "") return "—";
  const m = /^(-)?(\d+)(?:\.(\d+))?$/.exec(value.trim());
  if (!m) return "—";
  const [, sign, rawInt, rawFrac = ""] = m;
  const [int, padded] = roundHalfUp(rawInt, rawFrac, fractionDigits);
  const body = groupThousands(int.replace(/^0+(?=\d)/, "")) + (fractionDigits > 0 ? `,${padded}` : "");
  const isZero = /^0*$/.test(int) && /^0*$/.test(padded);
  return `${sign && !isZero ? "−" : ""}${body}`;
}

/** "17430.00" → "17 430,00 DH" */
export function formatMoney(value: string | null | undefined): string {
  const s = formatDecimal(value, 2);
  return s === "—" ? s : `${s}${NNBSP}DH`;
}

/** Ratio décimal "0.7000" → "70,0 %", arrondi ROUND_HALF_UP. */
export function formatPercentFromRatio(value: string | null | undefined, fractionDigits = 1): string {
  if (value === null || value === undefined) return "—";
  const m = /^(-)?(\d+)(?:\.(\d*))?$/.exec(value.trim());
  if (!m) return "—";
  const [, sign = "", int, frac = ""] = m;
  // Décalage décimal de 2 rangs, en chaîne (pas de flottant)
  const digits = (frac + "00").slice(0, 2);
  const rest = frac.slice(2);
  const shifted = `${sign}${String(Number(int + digits))}${rest ? "." + rest : ""}`;
  return `${formatDecimal(shifted, fractionDigits)}${NNBSP}%`;
}

export function formatDateFr(iso: string, timeZone = "Africa/Casablanca"): string {
  return new Intl.DateTimeFormat("fr-MA", { dateStyle: "medium", timeZone }).format(new Date(iso));
}
