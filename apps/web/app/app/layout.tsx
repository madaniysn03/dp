import { PrivateArea } from "@/components/app/private-area";

// Espace connecté : rendu côté client après vérification de session (jeton Bearer).
// Les segments privés ne sont pas pré-rendus : validation de navigation instantanée désactivée.
export const instant = false;

export default function PrivateLayout({ children }: LayoutProps<"/app">) {
  return <PrivateArea>{children}</PrivateArea>;
}
