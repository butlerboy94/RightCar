// Links that open the person's own Messages or Mail app with the invite
// already written, addressed to the contact they typed. RightCar doesn't
// send invites itself yet (backend apps/deals/invites.py), so this is how
// the link reaches the other person without copy and paste.

export type ContactKind = "email" | "phone" | "unknown";

/** Guesses whether what someone typed is an email or a phone number. */
export function contactKind(contact: string | null | undefined): ContactKind {
  const value = (contact ?? "").trim();
  if (/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value)) return "email";
  // At least 7 digits, and nothing but digits and the usual separators.
  if (/^\+?[\d\s().-]+$/.test(value) && value.replace(/\D/g, "").length >= 7) return "phone";
  return "unknown";
}

export function inviteText(url: string): string {
  return `Here's the link to join our car deal on RightCar: ${url}`;
}

/**
 * An sms: link. "?&body=" is the form both iPhone and Android read. With
 * no usable number, the Messages app opens with the text ready and the
 * person picks who to send it to.
 */
export function smsHref(url: string, contact?: string | null): string {
  const number = contactKind(contact) === "phone" ? contact!.replace(/[^\d+]/g, "") : "";
  return `sms:${number}?&body=${encodeURIComponent(inviteText(url))}`;
}

/** A mailto: link, addressed only when the contact looks like an email. */
export function mailtoHref(url: string, contact?: string | null): string {
  const to = contactKind(contact) === "email" ? encodeURIComponent(contact!.trim()) : "";
  const subject = encodeURIComponent("Join my RightCar deal");
  return `mailto:${to}?subject=${subject}&body=${encodeURIComponent(inviteText(url))}`;
}
