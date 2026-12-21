/** Période inclusive (AAAA-MM-JJ) dans le fuseau de la boutique ; portée par l'URL (?start&end). */

export type PeriodRange = { start: string; end: string };

export function todayIn(timeZone: string): string {
  const parts = new Intl.DateTimeFormat("en-CA", { timeZone, year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(new Date());
  const get = (t: string) => parts.find((p) => p.type === t)?.value ?? "";
  return `${get("year")}-${get("month")}-${get("day")}`;
}

function shift(iso: string, days: number): string {
  const d = new Date(`${iso}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

const ISO = /^\d{4}-\d{2}-\d{2}$/;

export function periodFromParams(params: URLSearchParams, timeZone: string): PeriodRange & { isDefault: boolean } {
  const start = params.get("start");
  const end = params.get("end");
  if (start && end && ISO.test(start) && ISO.test(end) && start <= end) return { start, end, isDefault: false };
  const today = todayIn(timeZone);
  return { start: shift(today, -29), end: today, isDefault: true };
}

export function presets(timeZone: string): { id: string; label: string; range: PeriodRange }[] {
  const today = todayIn(timeZone);
  const monthStart = `${today.slice(0, 7)}-01`;
  const prevMonthEnd = shift(monthStart, -1);
  const prevMonthStart = `${prevMonthEnd.slice(0, 7)}-01`;
  return [
    { id: "7d", label: "7 derniers jours", range: { start: shift(today, -6), end: today } },
    { id: "30d", label: "30 derniers jours", range: { start: shift(today, -29), end: today } },
    { id: "90d", label: "90 derniers jours", range: { start: shift(today, -89), end: today } },
    { id: "month", label: "Ce mois-ci", range: { start: monthStart, end: today } },
    { id: "prev-month", label: "Mois dernier", range: { start: prevMonthStart, end: prevMonthEnd } },
  ];
}

export function periodQuery(p: PeriodRange): string {
  return `start=${p.start}&end=${p.end}`;
}

export function formatDay(iso: string): string {
  const [y, m, d] = iso.split("-");
  return `${d}/${m}/${y}`;
}
