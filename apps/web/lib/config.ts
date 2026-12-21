function required(name: string, value: string | undefined): string {
  if (!value) throw new Error(`Variable d'environnement manquante : ${name}`);
  return value;
}

export const config = {
  apiUrl: required("NEXT_PUBLIC_API_URL", process.env.NEXT_PUBLIC_API_URL),
  authUrl: required("NEXT_PUBLIC_AUTH_URL", process.env.NEXT_PUBLIC_AUTH_URL),
  authAnonKey: process.env.NEXT_PUBLIC_AUTH_ANON_KEY || undefined,
};
