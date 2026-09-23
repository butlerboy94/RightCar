// Thin fetch wrapper for talking to the Django backend. Every API call
// goes through here so the base URL, credentials, and idempotency header
// are handled in one place instead of ad hoc per call site.
//
// Response types come from lib/api/schema.d.ts once it exists (generated
// by `make types`, see CLAUDE.md section 5.8). Until the backend has real
// endpoints, callers pass an explicit type argument.

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

interface ApiRequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  /** Sent as the Idempotency-Key header, required for money actions. */
  idempotencyKey?: string;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    public body: unknown,
  ) {
    super(`API request failed with status ${status}`);
  }
}

export async function apiFetch<T>(
  path: string,
  { body, idempotencyKey, headers, ...init }: ApiRequestOptions = {},
): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(idempotencyKey ? { "Idempotency-Key": idempotencyKey } : {}),
      ...headers,
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });

  if (!response.ok) {
    const errorBody = await response.json().catch(() => undefined);
    throw new ApiError(response.status, errorBody);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json() as Promise<T>;
}
