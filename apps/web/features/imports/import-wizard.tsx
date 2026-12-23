"use client";

import clsx from "clsx";
import { Check, Download, FileUp, RefreshCw, ShieldOff } from "lucide-react";
import { useRef, useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/select";
import { api, ApiError, download } from "@/lib/api";
import { config } from "@/lib/config";
import { formatDateFr } from "@/lib/format";
import {
  type Analysis,
  type Batch,
  IMPORT_TYPES,
  type ImportType,
  ISSUE_LABEL,
  type Preview,
  STATUS_OPTIONS,
  TYPE_LABEL,
} from "./types";

type Step = "select" | "map" | "preview" | "done";
const STEPS: { id: Step; label: string }[] = [
  { id: "select", label: "Fichier" },
  { id: "map", label: "Colonnes" },
  { id: "preview", label: "Aperçu" },
  { id: "done", label: "Résultat" },
];
const MAX_MB = 20;

type Options = {
  decimal_separator: "." | ",";
  date_format: "auto" | "iso" | "dmy";
  default_source: string;
  encoding: string;
  fees_combined: boolean;
  status_map: Record<string, string>;
};

export function ImportWizard({ storeId, onCommitted }: { storeId: string; onCommitted: () => void }) {
  const [step, setStep] = useState<Step>("select");
  const [type, setType] = useState<ImportType>("ORDERS");
  const [file, setFile] = useState<File | null>(null);
  const [label, setLabel] = useState("");
  const [opts, setOpts] = useState<Options>({
    decimal_separator: ".", // format des modèles CSV ; un mauvais choix est refusé, jamais réinterprété
    date_format: "auto",
    default_source: "boutique",
    encoding: "",
    fees_combined: false,
    status_map: {},
  });
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [preview, setPreview] = useState<Preview | null>(null);
  const [result, setResult] = useState<Batch | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [allowPartial, setAllowPartial] = useState(false);
  const [replaceManual, setReplaceManual] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);

  function reset() {
    setStep("select");
    setFile(null);
    setAnalysis(null);
    setMapping({});
    setPreview(null);
    setResult(null);
    setError(null);
    setFieldErrors({});
    setAllowPartial(false);
    setReplaceManual(false);
    setOpts((o) => ({ ...o, status_map: {} }));
    if (fileInput.current) fileInput.current.value = "";
  }

  function form(extra: Record<string, string>): FormData {
    const fd = new FormData();
    fd.append("import_type", type);
    fd.append("file", file as File);
    for (const [k, v] of Object.entries(extra)) fd.append(k, v);
    return fd;
  }

  async function run<T>(fn: () => Promise<T>): Promise<T | undefined> {
    setBusy(true);
    setError(null);
    try {
      return await fn();
    } catch (e) {
      if (e instanceof ApiError) {
        setError(e.message);
        if (e.fieldErrors.length) setFieldErrors(Object.fromEntries(e.fieldErrors.map((f) => [f.field, f.message])));
      } else setError("Erreur inattendue. Réessayez.");
      return undefined;
    } finally {
      setBusy(false);
    }
  }

  async function analyze() {
    if (!file) {
      setFieldErrors({ file: "Choisissez un fichier CSV." });
      return;
    }
    if (file.size > MAX_MB * 1024 * 1024) {
      setFieldErrors({ file: `Fichier trop volumineux (max ${MAX_MB} Mo). Découpez-le par période.` });
      return;
    }
    setFieldErrors({});
    const a = await run(() =>
      api<Analysis>(`/stores/${storeId}/imports/analyze`, { form: form(opts.encoding ? { encoding: opts.encoding } : {}) }),
    );
    if (a) {
      setAnalysis(a);
      setMapping(a.suggested_mapping);
      setStep("map");
    }
  }

  async function runPreview(statusMap = opts.status_map) {
    if (!analysis) return;
    const missing = analysis.fields.filter((f) => f.required && !mapping[f.name] && !(f.name === "source"));
    if (missing.length) {
      setFieldErrors(Object.fromEntries(missing.map((f) => [f.name, "Champ obligatoire : choisissez une colonne."])));
      return;
    }
    setFieldErrors({});
    const options = { ...opts, status_map: statusMap, encoding: opts.encoding || undefined };
    const p = await run(() =>
      api<Preview>(`/stores/${storeId}/imports/preview`, {
        form: form({ mapping: JSON.stringify(mapping), options: JSON.stringify(options), source: label || TYPE_LABEL[type] }),
      }),
    );
    if (p) {
      setPreview(p);
      setAllowPartial(false);
      setStep("preview");
    }
  }

  async function commit() {
    if (!preview) return;
    const b = await run(() =>
      api<Batch>(`/stores/${storeId}/imports/${preview.batch_id}/commit`, {
        method: "POST",
        body: { allow_partial: allowPartial, replace_manual: replaceManual },
      }),
    );
    if (b) {
      setResult(b);
      setStep("done");
      onCommitted();
    }
  }

  async function cancel() {
    if (preview) await run(() => api(`/stores/${storeId}/imports/${preview.batch_id}/cancel`, { method: "POST" }));
    reset();
  }

  const s = preview?.summary;
  const hasBlocking = (s?.groups_rejected ?? 0) > 0;
  const unknownStatuses = Object.keys(s?.unknown_statuses ?? {});
  const statusFieldMapped = Boolean(mapping.raw_status);

  return (
    <Card className="p-0">
      <ol className="flex flex-wrap gap-x-6 gap-y-2 border-b border-line px-5 py-3 text-sm" aria-label="Étapes de l'import">
        {STEPS.map((st, i) => {
          const idx = STEPS.findIndex((x) => x.id === step);
          const state = i < idx ? "done" : i === idx ? "current" : "todo";
          return (
            <li key={st.id} aria-current={state === "current" ? "step" : undefined} className="flex items-center gap-2">
              <span
                className={clsx(
                  "flex size-6 items-center justify-center rounded-full text-xs font-semibold",
                  state === "done" && "bg-accent text-white",
                  state === "current" && "border-2 border-accent text-accent",
                  state === "todo" && "border border-line-strong text-ink-muted",
                )}
              >
                {state === "done" ? <Check className="size-3.5" aria-hidden /> : i + 1}
              </span>
              <span className={state === "todo" ? "text-ink-muted" : "font-medium"}>{st.label}</span>
            </li>
          );
        })}
      </ol>

      <div className="flex flex-col gap-5 p-5">
        {error && <Alert variant="error">{error}</Alert>}

        {step === "select" && (
          <>
            <fieldset>
              <legend className="text-sm font-semibold">Type de données</legend>
              <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {IMPORT_TYPES.map((t) => (
                  <label
                    key={t.value}
                    className={clsx(
                      "flex cursor-pointer gap-3 rounded-lg border p-3 text-sm",
                      type === t.value ? "border-accent bg-accent-soft" : "border-line hover:border-line-strong",
                    )}
                  >
                    <input type="radio" name="import-type" value={t.value} checked={type === t.value} onChange={() => setType(t.value)} className="mt-0.5 accent-[--color-accent]" />
                    <span>
                      <span className="block font-medium">{t.label}</span>
                      <span className="block text-xs text-ink-muted">{t.description}</span>
                    </span>
                  </label>
                ))}
              </div>
              <a
                href={`${config.apiUrl}/import-templates/${type}.csv`}
                className="mt-3 inline-flex items-center gap-1.5 text-sm font-medium text-accent hover:underline"
              >
                <Download className="size-4" aria-hidden /> Télécharger le modèle CSV « {TYPE_LABEL[type]} »
              </a>
            </fieldset>

            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div className="flex flex-col gap-1.5">
                <label htmlFor="import-file" className="text-sm font-medium">Fichier CSV</label>
                <input
                  ref={fileInput}
                  id="import-file"
                  type="file"
                  accept=".csv,text/csv"
                  onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                  aria-invalid={fieldErrors.file ? true : undefined}
                  aria-describedby="import-file-hint"
                  className="rounded-lg border border-dashed border-line-strong bg-canvas p-3 text-sm file:mr-3 file:rounded-md file:border-0 file:bg-accent file:px-3 file:py-1.5 file:text-white"
                />
                <p id="import-file-hint" className={clsx("text-xs", fieldErrors.file ? "text-negative" : "text-ink-muted")}>
                  {fieldErrors.file ?? `CSV UTF-8, séparateur « ; » ou « , », ${MAX_MB} Mo et 50 000 lignes maximum.`}
                </p>
              </div>
              <Field label="Libellé de l'import (facultatif)" placeholder="ex. Export Shopify décembre" value={label} onChange={(e) => setLabel(e.target.value)} maxLength={60} />
            </div>

            <details className="rounded-lg border border-line p-3 text-sm">
              <summary className="cursor-pointer py-1 font-medium">Format du fichier</summary>
              <div className="mt-3 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <Select label="Séparateur décimal" value={opts.decimal_separator} onChange={(e) => setOpts({ ...opts, decimal_separator: e.target.value as "." | "," })}>
                  <option value=",">Virgule (249,50)</option>
                  <option value=".">Point (249.50)</option>
                </Select>
                <Select label="Format des dates" value={opts.date_format} onChange={(e) => setOpts({ ...opts, date_format: e.target.value as Options["date_format"] })}>
                  <option value="auto">Automatique (AAAA-MM-JJ ou JJ/MM/AAAA)</option>
                  <option value="iso">AAAA-MM-JJ</option>
                  <option value="dmy">JJ/MM/AAAA</option>
                </Select>
                <Select label="Encodage" value={opts.encoding} onChange={(e) => setOpts({ ...opts, encoding: e.target.value })} hint="Changez-le seulement si les accents s'affichent mal.">
                  <option value="">UTF-8 (recommandé)</option>
                  <option value="windows-1252">Windows-1252 (Excel ancien)</option>
                  <option value="iso-8859-1">ISO-8859-1</option>
                </Select>
                <Field label="Source des commandes" value={opts.default_source} onChange={(e) => setOpts({ ...opts, default_source: e.target.value })} hint="Utilisée si le fichier n'a pas de colonne « source »." maxLength={60} />
              </div>
            </details>

            <div>
              <Button onClick={analyze} loading={busy}>
                <FileUp className="size-4" aria-hidden /> Lire le fichier
              </Button>
            </div>
          </>
        )}

        {step === "map" && analysis && (
          <>
            <div className="flex flex-wrap items-center gap-2 text-sm text-ink-soft">
              <Badge>{analysis.row_count} lignes</Badge>
              <Badge>{analysis.headers.length} colonnes</Badge>
              <Badge>Séparateur « {analysis.delimiter} »</Badge>
              <Badge>{analysis.encoding.toUpperCase()}</Badge>
            </div>
            {analysis.personal_columns.length > 0 && (
              <Alert variant="info" title="Colonnes personnelles ignorées">
                <span className="inline-flex items-start gap-1.5">
                  <ShieldOff className="mt-0.5 size-4 shrink-0" aria-hidden />
                  {analysis.personal_columns.join(", ")} — ces colonnes ne sont ni lues ni conservées.
                </span>
              </Alert>
            )}
            <div role="region" aria-label="Correspondance des colonnes (défilement horizontal)" tabIndex={0} className="overflow-x-auto rounded-lg border border-line">
              <table className="w-full min-w-[640px] text-sm">
                <caption className="sr-only">Association des champs aux colonnes du fichier</caption>
                <thead className="bg-canvas text-left text-xs text-ink-muted">
                  <tr>
                    <th scope="col" className="px-3 py-2 font-medium">Champ</th>
                    <th scope="col" className="px-3 py-2 font-medium">Colonne du fichier</th>
                    <th scope="col" className="px-3 py-2 font-medium">Exemples (non conservés)</th>
                  </tr>
                </thead>
                <tbody>
                  {analysis.fields.map((f) => {
                    const col = mapping[f.name] ?? "";
                    return (
                      <tr key={f.name} className="border-t border-line align-top">
                        <th scope="row" className="px-3 py-2 text-left font-normal">
                          <span className="font-medium">{f.label}</span>{" "}
                          {f.required && f.name !== "source" ? <Badge tone="accent">obligatoire</Badge> : null}
                          {f.help && <p className="mt-0.5 text-xs text-ink-muted">{f.help}</p>}
                        </th>
                        <td className="px-3 py-2">
                          <Select
                            label={`Colonne pour ${f.label}`}
                            hideLabel
                            value={col}
                            error={fieldErrors[f.name]}
                            onChange={(e) => {
                              const v = e.target.value;
                              setMapping((m) => {
                                const next = { ...m };
                                if (v) next[f.name] = v;
                                else delete next[f.name];
                                return next;
                              });
                            }}
                          >
                            <option value="">— Non importé —</option>
                            {analysis.headers
                              .filter((h) => h && !analysis.personal_columns.includes(h))
                              .map((h) => (
                                <option key={h} value={h} disabled={Object.entries(mapping).some(([k, v]) => v === h && k !== f.name)}>
                                  {h}
                                </option>
                              ))}
                          </Select>
                        </td>
                        <td className="px-3 py-2 text-xs text-ink-muted">{col ? (analysis.samples[col] ?? []).join(" · ") || "—" : ""}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {type === "DELIVERY" && (
              <label className="flex items-start gap-2 text-sm">
                <input type="checkbox" checked={opts.fees_combined} onChange={(e) => setOpts({ ...opts, fees_combined: e.target.checked })} className="mt-1 accent-[--color-accent]" />
                <span>
                  Le transporteur facture l&apos;aller et le retour en <strong>un seul montant</strong>
                  <span className="block text-xs text-ink-muted">Le montant est rangé une seule fois en « frais aller » et le supplément retour est mis à 0.</span>
                </span>
              </label>
            )}
            <div className="flex flex-wrap gap-3">
              <Button onClick={() => runPreview()} loading={busy}>Voir l&apos;aperçu</Button>
              <Button variant="secondary" onClick={reset}>Changer de fichier</Button>
            </div>
          </>
        )}

        {step === "preview" && preview && s && (
          <>
            {s.previously_imported_at && (
              <Alert variant="info">Ce fichier a déjà été importé le {formatDateFr(s.previously_imported_at)}. Le réimporter ne crée pas de doublon.</Alert>
            )}
            <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
              {[
                ["Lignes lues", s.rows_total],
                ["Entités", s.groups_total],
                ["Nouvelles", s.create],
                ["Mises à jour", s.update],
                ["Inchangées", s.unchanged],
                ["Rejetées", s.groups_rejected],
              ].map(([k, v]) => (
                <div key={k as string} className="rounded-lg border border-line p-3">
                  <dt className="text-xs text-ink-muted">{k}</dt>
                  <dd className={clsx("tabular mt-1 text-lg font-semibold", k === "Rejetées" && Number(v) > 0 && "text-negative")}>{v}</dd>
                </div>
              ))}
            </dl>

            {unknownStatuses.length > 0 && statusFieldMapped && (
              <section aria-labelledby="unknown-status-title" className="rounded-lg border border-warning/30 bg-warning-soft p-4">
                <h3 id="unknown-status-title" className="text-sm font-semibold">Statuts à associer</h3>
                <p className="mt-1 text-xs text-ink-soft">
                  Ces libellés ne sont pas reconnus. Sans association, les commandes sont importées avec un statut « inconnu » (jamais traité comme un refus).
                </p>
                <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  {unknownStatuses.map((raw) => (
                    <Select
                      key={raw}
                      label={`« ${raw} » (${s.unknown_statuses[raw]})`}
                      value={opts.status_map[raw] ?? ""}
                      onChange={(e) => setOpts({ ...opts, status_map: { ...opts.status_map, [raw]: e.target.value } })}
                    >
                      <option value="">Laisser inconnu</option>
                      {STATUS_OPTIONS.map(([v, l]) => (
                        <option key={v} value={v}>{l}</option>
                      ))}
                    </Select>
                  ))}
                </div>
                <Button variant="secondary" className="mt-3" loading={busy} onClick={() => runPreview(Object.fromEntries(Object.entries(opts.status_map).filter(([, v]) => v)))}>
                  <RefreshCw className="size-4" aria-hidden /> Recalculer l&apos;aperçu
                </Button>
              </section>
            )}

            {preview.issues.length > 0 && (
              <section aria-labelledby="issues-title">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 id="issues-title" className="text-sm font-semibold">
                    {s.errors} erreur{s.errors > 1 ? "s" : ""} · {s.warnings} avertissement{s.warnings > 1 ? "s" : ""}
                  </h3>
                  <Button variant="ghost" onClick={() => download(`/stores/${storeId}/imports/${preview.batch_id}/errors.csv`, `erreurs-import.csv`)}>
                    <Download className="size-4" aria-hidden /> Rapport complet (CSV)
                  </Button>
                </div>
                <div className="mt-2 max-h-72 overflow-auto rounded-lg border border-line">
                  <table className="w-full min-w-[560px] text-sm">
                    <thead className="sticky top-0 bg-canvas text-left text-xs text-ink-muted">
                      <tr>
                        <th scope="col" className="px-3 py-2 font-medium">Ligne</th>
                        <th scope="col" className="px-3 py-2 font-medium">Type</th>
                        <th scope="col" className="px-3 py-2 font-medium">Détail</th>
                      </tr>
                    </thead>
                    <tbody>
                      {preview.issues.map((i, n) => (
                        <tr key={n} className="border-t border-line align-top">
                          <td className="tabular px-3 py-2 text-ink-muted">{i.line ?? "—"}</td>
                          <td className="px-3 py-2">
                            <Badge tone={i.severity === "ERROR" ? "negative" : "warning"}>{ISSUE_LABEL[i.code] ?? i.code}</Badge>
                          </td>
                          <td className="px-3 py-2">
                            {i.message}
                            {i.group && !i.group.startsWith("__") && <span className="block text-xs text-ink-muted">{i.group.replaceAll("|", " · ")}</span>}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )}

            <div className="flex flex-col gap-3 rounded-lg border border-line bg-canvas p-4 text-sm">
              {hasBlocking && (
                <label className="flex items-start gap-2">
                  <input type="checkbox" checked={allowPartial} onChange={(e) => setAllowPartial(e.target.checked)} className="mt-1 accent-[--color-accent]" />
                  <span>
                    Importer uniquement les {s.groups_valid} entités valides
                    <span className="block text-xs text-ink-muted">Les {s.groups_rejected} entités rejetées ne sont pas importées et restent listées dans le rapport.</span>
                  </span>
                </label>
              )}
              {(s.issues_by_code.MANUAL_OVERRIDE_CONFLICT ?? 0) > 0 && (
                <label className="flex items-start gap-2">
                  <input type="checkbox" checked={replaceManual} onChange={(e) => setReplaceManual(e.target.checked)} className="mt-1 accent-[--color-accent]" />
                  <span>
                    Remplacer mes corrections manuelles par les valeurs du fichier
                    <span className="block text-xs text-ink-muted">Par défaut, vos corrections sont conservées.</span>
                  </span>
                </label>
              )}
              <div className="flex flex-wrap gap-3">
                <Button onClick={commit} loading={busy} disabled={hasBlocking && !allowPartial}>
                  Valider l&apos;import
                </Button>
                <Button variant="secondary" onClick={cancel} disabled={busy}>Abandonner</Button>
              </div>
              {hasBlocking && !allowPartial && (
                <p className="text-xs text-ink-muted">Corrigez le fichier, ou cochez l&apos;import partiel pour continuer.</p>
              )}
            </div>
          </>
        )}

        {step === "done" && result && (
          <>
            <Alert variant="success" title="Import validé">
              {result.summary.no_change
                ? "Aucune modification : les données étaient déjà à jour."
                : `${result.summary.create} créée(s), ${result.summary.update} mise(s) à jour, ${result.summary.unchanged} inchangée(s), ${result.summary.groups_rejected} rejetée(s).`}
              {(result.summary.products_created ?? 0) > 0 && (
                <span className="block">{result.summary.products_created} nouveau(x) produit(s) créé(s) sans coût : renseignez leurs coûts.</span>
              )}
              {result.summary.coverage_invalidated && result.summary.coverage_invalidated.length > 0 && (
                <span className="block">Des périodes de publicité confirmées doivent être reconfirmées.</span>
              )}
            </Alert>
            <div>
              <Button onClick={reset}>Nouvel import</Button>
            </div>
          </>
        )}
      </div>
    </Card>
  );
}
