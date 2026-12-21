import Link from "next/link";
import { Brand } from "@/components/app/brand";

// Page d'accueil provisoire (étape 1). La landing commerciale est livrée à l'étape 6.
export default function Home() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-6 px-4 text-center">
      <Brand />
      <h1 className="max-w-xl text-3xl font-semibold tracking-tight">Connais le vrai bénéfice de ton e-commerce COD.</h1>
      <Link href="/login" className="inline-flex h-10 items-center rounded-lg bg-accent px-4 text-sm font-medium text-white hover:bg-accent-hover">
        Se connecter
      </Link>
    </main>
  );
}
