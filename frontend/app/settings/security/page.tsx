// Security settings: the passkeys on this account and the authenticator
// app. The backend refuses to remove the last way to sign in, so nobody
// can lock themselves out from here.
"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";

import { Loading } from "@/components/app-shell";
import { AuthenticatorSetup } from "@/components/auth/authenticator-setup";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useRequireSession, useSetSession } from "@/hooks/use-session";
import { addPasskey, getSession, listPasskeys, removeAuthenticator, removePasskey } from "@/lib/api/auth";
import { errorMessage } from "@/lib/api/client";

const dateFormat = new Intl.DateTimeFormat("en-US", { dateStyle: "medium" });

export default function SecuritySettingsPage() {
  const { user } = useRequireSession();
  const setSession = useSetSession();
  const queryClient = useQueryClient();
  const passkeys = useQuery({ queryKey: ["passkeys"], queryFn: listPasskeys, enabled: Boolean(user) });
  const [settingUpApp, setSettingUpApp] = useState(false);
  const [busy, setBusy] = useState(false);

  if (!user) return <Loading />;

  async function run(action: () => Promise<unknown>, success: string) {
    setBusy(true);
    try {
      await action();
      toast.success(success);
      setSession(await getSession());
      await queryClient.invalidateQueries({ queryKey: ["passkeys"] });
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <h1 className="text-2xl font-semibold tracking-tight">Security</h1>

      <Card>
        <CardHeader>
          <CardTitle>Passkeys</CardTitle>
          <CardDescription>Sign in and approve payments with Face ID, a fingerprint, or your device PIN.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          {passkeys.data?.length === 0 && <p className="text-sm text-muted-foreground">No passkeys yet.</p>}
          <ul className="flex flex-col divide-y">
            {passkeys.data?.map((passkey) => (
              <li key={passkey.id} className="flex items-center justify-between gap-2 py-2">
                <div>
                  <p className="font-medium">{passkey.name || "Passkey"}</p>
                  <p className="text-xs text-muted-foreground">
                    Added {dateFormat.format(new Date(passkey.created_at))}
                    {passkey.last_used_at && `, last used ${dateFormat.format(new Date(passkey.last_used_at))}`}
                  </p>
                </div>
                <Button
                  variant="destructive"
                  size="sm"
                  disabled={busy}
                  onClick={() => run(() => removePasskey(passkey.id), "Passkey removed.")}
                >
                  Remove
                </Button>
              </li>
            ))}
          </ul>
          <Button variant="secondary" disabled={busy} onClick={() => run(addPasskey, "Passkey added.")}>
            Add a passkey on this device
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            Authenticator app
            {user.has_authenticator && <Badge variant="secondary">On</Badge>}
          </CardTitle>
          <CardDescription>A backup way to sign in with a 6-digit code.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          {user.has_authenticator ? (
            <Button
              variant="destructive"
              disabled={busy}
              onClick={() => run(removeAuthenticator, "Authenticator app removed.")}
            >
              Remove authenticator app
            </Button>
          ) : settingUpApp ? (
            <AuthenticatorSetup
              onDone={(session) => {
                setSession(session);
                setSettingUpApp(false);
              }}
            />
          ) : (
            <Button variant="secondary" onClick={() => setSettingUpApp(true)}>
              Set up an authenticator app
            </Button>
          )}
        </CardContent>
      </Card>

      <p className="text-xs text-muted-foreground">
        SMS codes aren&apos;t offered: text messages can be redirected by SIM swapping, so they&apos;re the least
        secure option.
      </p>
    </>
  );
}
