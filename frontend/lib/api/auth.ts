// Sign-in, passkeys, authenticator codes, and step-up (backend
// apps/accounts/api/). The WebAuthn ceremonies themselves run in the
// browser through @simplewebauthn/browser: we fetch options from Django,
// hand them to the browser's passkey prompt, and send the signed result
// back for Django to verify.
import {
  startAuthentication,
  startRegistration,
  type PublicKeyCredentialCreationOptionsJSON,
  type PublicKeyCredentialRequestOptionsJSON,
} from "@simplewebauthn/browser";

import { apiFetch, type Schemas } from "./client";

export type Session = Schemas["Session"];
export type SessionUser = NonNullable<Session["user"]>;
export type Passkey = Schemas["Passkey"];

export function getSession(): Promise<Session> {
  return apiFetch<Session>("/api/auth/me/");
}

export function register(body: Schemas["Register"]): Promise<Session> {
  return apiFetch<Session>("/api/auth/register/", { method: "POST", body });
}

export function logout(): Promise<void> {
  return apiFetch<void>("/api/auth/logout/", { method: "POST" });
}

/** A short label for a new passkey, so it's recognizable later in
 * security settings ("iPhone", "Mac", ...). */
function deviceLabel(): string {
  if (typeof navigator === "undefined") return "Passkey";
  const ua = navigator.userAgent;
  if (/iPhone/.test(ua)) return "iPhone";
  if (/iPad/.test(ua)) return "iPad";
  if (/Android/.test(ua)) return "Android phone";
  if (/Mac/.test(ua)) return "Mac";
  if (/Windows/.test(ua)) return "Windows PC";
  return "Passkey";
}

/** Adds a passkey to the signed-in account. Opens the device's own
 * prompt (Face ID, fingerprint, or PIN). */
export async function addPasskey(): Promise<Passkey> {
  const { options } = await apiFetch<Schemas["WebAuthnOptions"]>(
    "/api/auth/passkeys/register/options/",
    { method: "POST" },
  );
  const credential = await startRegistration({
    optionsJSON: options as PublicKeyCredentialCreationOptionsJSON,
  });
  return apiFetch<Passkey>("/api/auth/passkeys/register/verify/", {
    method: "POST",
    body: { credential, name: deviceLabel() },
  });
}

/** Signs in with any passkey saved for this site, no email needed. */
export async function signInWithPasskey(): Promise<Session> {
  const { options } = await apiFetch<Schemas["WebAuthnOptions"]>(
    "/api/auth/passkeys/login/options/",
    { method: "POST" },
  );
  const credential = await startAuthentication({
    optionsJSON: options as PublicKeyCredentialRequestOptionsJSON,
  });
  return apiFetch<Session>("/api/auth/passkeys/login/verify/", {
    method: "POST",
    body: { credential },
  });
}

export function signInWithCode(body: Schemas["TOTPLogin"]): Promise<Session> {
  return apiFetch<Session>("/api/auth/totp/login/", { method: "POST", body });
}

export function listPasskeys(): Promise<Passkey[]> {
  return apiFetch<Passkey[]>("/api/auth/passkeys/");
}

export function removePasskey(id: string): Promise<void> {
  return apiFetch<void>(`/api/auth/passkeys/${id}/`, { method: "DELETE" });
}

export function startAuthenticatorSetup(): Promise<Schemas["TOTPSetup"]> {
  return apiFetch<Schemas["TOTPSetup"]>("/api/auth/totp/setup/", { method: "POST" });
}

export function confirmAuthenticator(code: string): Promise<Session> {
  return apiFetch<Session>("/api/auth/totp/confirm/", { method: "POST", body: { code } });
}

export function removeAuthenticator(): Promise<void> {
  return apiFetch<void>("/api/auth/totp/", { method: "DELETE" });
}

// --- Step-up for money actions (CLAUDE.md section 8) ---

export function stepUpOptions(dealId: string): Promise<Schemas["StepUpOptions"]> {
  return apiFetch<Schemas["StepUpOptions"]>("/api/auth/step-up/options/", {
    method: "POST",
    body: { deal_id: dealId },
  });
}

/** Step-up with a passkey. `options` must come from stepUpOptions() for
 * the same deal, moments earlier. */
export async function stepUpWithPasskey(
  dealId: string,
  options: unknown,
): Promise<Schemas["StepUpResult"]> {
  const credential = await startAuthentication({
    optionsJSON: options as PublicKeyCredentialRequestOptionsJSON,
  });
  return apiFetch<Schemas["StepUpResult"]>("/api/auth/step-up/verify/", {
    method: "POST",
    body: { deal_id: dealId, credential },
  });
}

export function stepUpWithCode(
  dealId: string,
  code: string,
): Promise<Schemas["StepUpResult"]> {
  return apiFetch<Schemas["StepUpResult"]>("/api/auth/step-up/verify/", {
    method: "POST",
    body: { deal_id: dealId, code },
  });
}
