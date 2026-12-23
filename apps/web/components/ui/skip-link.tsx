/** Premier élément focalisable : permet au clavier de sauter la navigation (WCAG 2.4.1). */
export function SkipLink() {
  return (
    <a
      href="#contenu"
      className="sr-only z-50 rounded-md bg-accent px-3 py-2 text-sm font-medium text-white focus:not-sr-only focus:fixed focus:left-3 focus:top-3"
    >
      Aller au contenu
    </a>
  );
}
