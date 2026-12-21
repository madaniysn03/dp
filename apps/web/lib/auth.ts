"use client";

import { AuthClient } from "@supabase/auth-js";
import { config } from "@/lib/config";

type AuthClientInstance = InstanceType<typeof AuthClient>;

let client: AuthClientInstance | null = null;

/** Client d'authentification (Supabase Auth / GoTrue). Aucune clé secrète côté navigateur. */
export function getAuthClient(): AuthClientInstance {
  if (!client) {
    client = new AuthClient({
      url: config.authUrl,
      headers: config.authAnonKey ? { apikey: config.authAnonKey } : {},
      storageKey: "cpt-auth",
      autoRefreshToken: true,
      persistSession: true,
      detectSessionInUrl: false,
    });
  }
  return client;
}

export async function getAccessToken(): Promise<string | null> {
  const { data } = await getAuthClient().getSession();
  return data.session?.access_token ?? null;
}
