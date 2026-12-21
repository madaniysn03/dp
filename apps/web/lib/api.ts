"use client";

import { getAccessToken } from "@/lib/auth";
import { config } from "@/lib/config";

export type FieldError = { field: string; code: string; message: string };

/** Erreur structurée renvoyée par l'API : {code, message, field_errors, request_id}. */
export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public fieldErrors: FieldError[] = [],
    public requestId: string | null = null,
  ) {
    super(message);
  }
}

type Options = { method?: "GET" | "POST" | "PATCH" | "DELETE"; body?: unknown; signal?: AbortSignal };

/**
 * Appel à l'API authentifiée. Les montants restent des chaînes décimales :
 * le client ne convertit jamais un montant en nombre flottant ni un null en zéro.
 */
export async function api<T>(path: string, { method = "GET", body, signal }: Options = {}): Promise<T> {
  const token = await getAccessToken();
  let res: Response;
  try {
    res = await fetch(`${config.apiUrl}${path}`, {
      method,
      signal,
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(0, "NETWORK_ERROR", "Serveur injoignable. Vérifiez votre connexion et réessayez.");
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const err = data?.error;
    throw new ApiError(
      res.status,
      err?.code ?? "HTTP_ERROR",
      err?.message ?? "Une erreur est survenue.",
      err?.field_errors ?? [],
      err?.request_id ?? null,
    );
  }
  return data as T;
}
