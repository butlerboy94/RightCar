// Installing RightCar to the home screen (CLAUDE.md D9, section 11).
//
// <PwaSetup> runs once for the whole app: it registers the service worker
// (public/sw.js) and holds on to Chrome's `beforeinstallprompt` event,
// which only fires once and has to be saved for later.
//
// <InstallPrompt> offers to install at a natural moment, right after
// someone starts or joins a deal, never on their first visit.
// markInstallMoment() is what those two screens call. Android and desktop
// Chrome get a real install button, and iPhone Safari, which has no
// install API, gets the two taps to do it by hand. The app works exactly
// the same without installing.
"use client";

import { useEffect, useState, useSyncExternalStore } from "react";

import { Button } from "@/components/ui/button";

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

const MOMENT_KEY = "rightcar:offer-install";
const DISMISSED_KEY = "rightcar:install-dismissed";

// The saved install event, shared by every component through a tiny store.
let deferredPrompt: BeforeInstallPromptEvent | null = null;
const listeners = new Set<() => void>();
function setDeferred(event: BeforeInstallPromptEvent | null) {
  deferredPrompt = event;
  listeners.forEach((listener) => listener());
}
function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function PwaSetup() {
  useEffect(() => {
    if ("serviceWorker" in navigator) {
      // updateViaCache "none": always check for a new sw.js, so a fix to
      // the worker reaches phones right away.
      navigator.serviceWorker.register("/sw.js", { scope: "/", updateViaCache: "none" }).catch(() => {
        // An unregistered worker only means no offline page. Not worth
        // interrupting anyone over.
      });
    }
    const onPrompt = (event: Event) => {
      event.preventDefault(); // keep Chrome's own mini-bar from showing on the first visit
      setDeferred(event as BeforeInstallPromptEvent);
    };
    const onInstalled = () => setDeferred(null);
    window.addEventListener("beforeinstallprompt", onPrompt);
    window.addEventListener("appinstalled", onInstalled);
    return () => {
      window.removeEventListener("beforeinstallprompt", onPrompt);
      window.removeEventListener("appinstalled", onInstalled);
    };
  }, []);
  return null;
}

/** Call right after a deal is created or joined. Storage can be blocked
 * (private mode), and then there's simply no prompt. */
export function markInstallMoment() {
  try {
    sessionStorage.setItem(MOMENT_KEY, "1");
  } catch {}
}

function readFlag(storage: "session" | "local", key: string): boolean {
  try {
    return (storage === "session" ? sessionStorage : localStorage).getItem(key) === "1";
  } catch {
    return false;
  }
}

function isStandalone(): boolean {
  return (
    window.matchMedia("(display-mode: standalone)").matches ||
    // iOS Safari's own flag for a home-screen app.
    (navigator as Navigator & { standalone?: boolean }).standalone === true
  );
}

function isIosSafari(): boolean {
  const ua = navigator.userAgent;
  return /iPhone|iPad|iPod/.test(ua) && /Safari/.test(ua) && !/CriOS|FxiOS|EdgiOS/.test(ua);
}

type Offer = "none" | "button" | "ios";

function currentOffer(): Offer {
  if (isStandalone() || !readFlag("session", MOMENT_KEY) || readFlag("local", DISMISSED_KEY)) return "none";
  if (deferredPrompt) return "button";
  return isIosSafari() ? "ios" : "none";
}

export function InstallPrompt() {
  // Browser-only facts, so the server render always says "none".
  const offer = useSyncExternalStore(subscribe, currentOffer, () => "none" as Offer);
  const [hidden, setHidden] = useState(false);
  if (offer === "none" || hidden) return null;

  function dismiss() {
    try {
      localStorage.setItem(DISMISSED_KEY, "1");
    } catch {}
    setHidden(true);
  }

  async function install() {
    const event = deferredPrompt;
    if (!event) return;
    await event.prompt();
    await event.userChoice;
    setDeferred(null);
    setHidden(true);
  }

  return (
    <div className="flex flex-col gap-3 rounded-lg border bg-muted/50 p-4">
      <p className="text-sm font-medium">Add RightCar to your home screen</p>
      <p className="text-sm text-muted-foreground">
        {offer === "ios"
          ? "Tap the Share button in Safari, then “Add to Home Screen”. It opens full screen, like an app, which helps at the handoff."
          : "It opens full screen, like an app, so it's one tap away at the handoff."}
      </p>
      <div className="flex gap-2">
        {offer === "button" && (
          <Button className="h-11 flex-1" onClick={install}>
            Install
          </Button>
        )}
        <Button variant="ghost" className="h-11 flex-1" onClick={dismiss}>
          Not now
        </Button>
      </div>
    </div>
  );
}
