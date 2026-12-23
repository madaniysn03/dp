import { ArrowRight, Calculator, FileSpreadsheet, GitCompareArrows, PackageSearch, Truck, Wallet } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { Brand } from "@/components/app/brand";
import { DemoPreview } from "@/features/landing/demo-preview";
import { LeadForm } from "@/features/landing/lead-form";
import { SkipLink } from "@/components/ui/skip-link";

export const metadata: Metadata = {
  title: { absolute: "COD Profit Tracker — le vrai bénéfice de votre e-commerce COD" },
  description: "Rentabilité réelle des commandes en paiement à la livraison : coûts, refus, retours, publicité et versements transporteurs. Maroc, MAD.",
};

const STEPS = [
  { icon: FileSpreadsheet, title: "Importer", text: "Vos exports CSV de boutique, de transporteur et de publicité, tels quels. Un aperçu montre ce qui sera créé ou mis à jour avant toute validation." },
  { icon: GitCompareArrows, title: "Rapprocher", text: "Statuts, frais de livraison, retours et versements sont rattachés à chaque commande, sans doublon lors des réimports." },
  { icon: Calculator, title: "Comprendre les marges", text: "Contribution par commande, par produit et pour la boutique, avant et après publicité. Une donnée manquante est signalée, jamais comptée comme zéro." },
];

const BENEFITS = [
  { icon: PackageSearch, title: "La contribution de chaque produit", text: "Repérez les produits qui vendent bien mais coûtent plus qu'ils ne rapportent une fois les refus, retours et frais comptés." },
  { icon: Truck, title: "Refus et retours suivis", text: "Taux de livraison et de refus par transporteur, coût réel des refus, expéditions sans nouvelles à relancer." },
  { icon: Wallet, title: "Versements contrôlés", text: "Montant attendu, reçu et restant par commande. L'argent encaissé n'est jamais compté une seconde fois dans le chiffre d'affaires." },
];

const FAQ = [
  { q: "Quels fichiers faut-il fournir ?", a: "Des exports CSV (séparateur virgule ou point-virgule, UTF-8) : commandes, coûts produits, livraison, dépenses publicitaires et versements. Des modèles sont fournis ; vos colonnes sont associées une fois pour toutes. Le format XLSX n'est pas encore accepté." },
  { q: "Mes données clients sont-elles collectées ?", a: "Non. Les colonnes nom, téléphone et adresse sont détectées et ignorées à l'import. Le fichier brut est supprimé après l'aperçu ; seules les données de commande nécessaires au calcul sont conservées. Vous pouvez exporter puis supprimer votre boutique à tout moment." },
  { q: "Et si je ne connais pas tous mes coûts ?", a: "Le résultat est alors marqué incomplet, avec le montant partiel connu et la liste des données manquantes. Vous pouvez définir des tarifs par défaut (transport, retour, emballage, commission) ou corriger une commande à la main." },
  { q: "Y a-t-il une connexion automatique à ma boutique ou à mon transporteur ?", a: "Pas pendant le pilote : tout passe par l'import de fichiers. Les connecteurs automatiques (boutiques, régies publicitaires, transporteurs) ne font pas partie de cette version." },
  { q: "Les chiffres de la démo sont-ils réels ?", a: "Non. La démonstration utilise une boutique, des produits et des transporteurs entièrement fictifs, générés pour l'occasion. Les calculs, eux, sont ceux du produit." },
];

export default function Home() {
  return (
    <div className="bg-surface">
      <SkipLink />
      <header className="sticky top-0 z-30 border-b border-line bg-surface/95 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-4 px-4">
          <Brand />
          <nav aria-label="Sections" className="ml-auto hidden items-center gap-5 text-sm text-ink-soft md:flex">
            <a href="#fonctionnement" className="hover:text-ink">Fonctionnement</a>
            <a href="#offre" className="hover:text-ink">Offre pilote</a>
            <a href="#faq" className="hover:text-ink">Questions</a>
          </nav>
          <Link href="/login" className="ml-auto text-sm font-medium text-accent hover:underline md:ml-0">Se connecter</Link>
        </div>
      </header>

      <main id="contenu" tabIndex={-1} className="outline-none">
        <section className="border-b border-line bg-canvas">
          <div className="mx-auto grid max-w-6xl grid-cols-1 items-center gap-10 px-4 py-14 lg:grid-cols-[1fr_1.1fr] lg:py-20">
            <div>
              <p className="text-sm font-medium text-accent">Pour les e-commerçants COD au Maroc</p>
              <h1 className="mt-3 text-4xl font-semibold leading-tight tracking-tight sm:text-5xl">Connais le vrai bénéfice de ton e-commerce COD.</h1>
              <p className="mt-4 max-w-xl text-lg text-ink-soft">
                Ce qu&apos;il reste vraiment après coûts produits, livraison, refus, retours et publicité — commande par commande, en dirhams.
              </p>
              <div className="mt-7 flex flex-wrap gap-3">
                <Link href="/demo" className="inline-flex h-11 items-center gap-2 rounded-lg bg-accent px-5 text-sm font-medium text-white hover:bg-accent-hover">
                  Voir la démo <ArrowRight className="size-4" aria-hidden />
                </Link>
                <a href="#acces-pilote" className="inline-flex h-11 items-center rounded-lg border border-line-strong bg-surface px-5 text-sm font-medium hover:bg-canvas">
                  Demander un accès pilote
                </a>
              </div>
              <p className="mt-4 text-xs text-ink-muted">Démo sans inscription, sur des données fictives.</p>
            </div>
            <DemoPreview />
          </div>
        </section>

        <section id="fonctionnement" className="mx-auto max-w-6xl scroll-mt-16 px-4 py-16">
          <h2 className="text-2xl font-semibold tracking-tight">Trois étapes, à partir de vos exports</h2>
          <ol className="mt-8 grid grid-cols-1 gap-6 md:grid-cols-3">
            {STEPS.map(({ icon: Icon, title, text }, i) => (
              <li key={title} className="rounded-xl border border-line p-6">
                <div className="flex items-center gap-3">
                  <span className="flex size-8 items-center justify-center rounded-lg bg-accent-soft text-sm font-semibold text-accent">{i + 1}</span>
                  <Icon className="size-5 text-ink-muted" aria-hidden />
                </div>
                <h3 className="mt-4 font-semibold">{title}</h3>
                <p className="mt-2 text-sm text-ink-soft">{text}</p>
              </li>
            ))}
          </ol>
        </section>

        <section className="border-y border-line bg-canvas">
          <div className="mx-auto max-w-6xl px-4 py-16">
            <h2 className="text-2xl font-semibold tracking-tight">Ce que vous voyez enfin clairement</h2>
            <div className="mt-8 grid grid-cols-1 gap-6 md:grid-cols-3">
              {BENEFITS.map(({ icon: Icon, title, text }) => (
                <div key={title}>
                  <Icon className="size-6 text-accent" aria-hidden />
                  <h3 className="mt-3 font-semibold">{title}</h3>
                  <p className="mt-2 text-sm text-ink-soft">{text}</p>
                </div>
              ))}
            </div>
            <p className="mt-10 max-w-3xl rounded-lg border border-line bg-surface p-4 text-sm text-ink-soft">
              <strong className="text-ink">Résultat et trésorerie restent séparés.</strong> Le résultat se calcule sur les commandes de la période ; les versements du transporteur servent à contrôler l&apos;argent reçu, pas à gonfler le chiffre d&apos;affaires.
            </p>
          </div>
        </section>

        <section id="offre" className="mx-auto grid max-w-6xl scroll-mt-16 grid-cols-1 gap-10 px-4 py-16 lg:grid-cols-2">
          <div>
            <h2 className="text-2xl font-semibold tracking-tight">Offre pilote</h2>
            <p className="mt-3 text-ink-soft">Un accès accompagné pour valider l&apos;outil sur vos propres exports, avant toute offre définitive.</p>
            <dl className="mt-6 flex flex-col gap-4">
              <div className="rounded-xl border border-line p-5">
                <dt className="font-semibold">Licence pilote</dt>
                <dd className="mt-1 text-sm text-ink-soft">490 DH (tarif indicatif) — accès à l&apos;outil, modèles d&apos;import et aide au premier import.</dd>
              </div>
              <div className="rounded-xl border border-line p-5">
                <dt className="font-semibold">Pilote avec configuration d&apos;import</dt>
                <dd className="mt-1 text-sm text-ink-soft">990 DH (tarif indicatif) — nous préparons l&apos;association de colonnes pour les exports de votre boutique et de votre transporteur.</dd>
              </div>
            </dl>
            <p className="mt-4 text-xs text-ink-muted">Tarifs à confirmer lors de l&apos;échange. Aucun paiement en ligne : les comptes pilotes sont créés par notre équipe.</p>
          </div>
          <div id="acces-pilote" className="scroll-mt-16 rounded-2xl border border-line bg-canvas p-6">
            <h2 className="text-xl font-semibold">Demander un accès pilote</h2>
            <p className="mt-1 text-sm text-ink-soft">Coordonnées professionnelles uniquement.</p>
            <div className="mt-5"><LeadForm /></div>
          </div>
        </section>

        <section id="faq" className="border-t border-line bg-canvas">
          <div className="mx-auto max-w-3xl scroll-mt-16 px-4 py-16">
            <h2 className="text-2xl font-semibold tracking-tight">Questions fréquentes</h2>
            <div className="mt-6 flex flex-col divide-y divide-line rounded-xl border border-line bg-surface">
              {FAQ.map(({ q, a }) => (
                <details key={q} className="group p-5">
                  <summary className="cursor-pointer list-none font-medium marker:hidden">
                    <span className="flex items-center justify-between gap-4">{q}<span aria-hidden className="text-ink-muted transition-transform group-open:rotate-45">+</span></span>
                  </summary>
                  <p className="mt-3 text-sm text-ink-soft">{a}</p>
                </details>
              ))}
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-4 px-4 py-6 text-xs text-ink-muted">
          <Brand compact />
          <span>Outil de pilotage de la rentabilité COD · MAD · Africa/Casablanca</span>
          <span className="ml-auto flex gap-4"><Link href="/demo" className="hover:text-ink">Démo</Link><Link href="/login" className="hover:text-ink">Connexion</Link></span>
        </div>
      </footer>
    </div>
  );
}
