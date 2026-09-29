// The Text it and Email it links on the invite screen: they must be
// addressed to the right person, and the link must survive encoding.
import { describe, expect, it } from "vitest";

import { contactKind, mailtoHref, smsHref } from "@/lib/invite-message";

const URL = "https://example.com/join/abc:def:ghi";

describe("contactKind", () => {
  it("tells emails from phone numbers", () => {
    expect(contactKind("sam@example.com")).toBe("email");
    expect(contactKind("(410) 555-0123")).toBe("phone");
    expect(contactKind("+1 410 555 0123")).toBe("phone");
    expect(contactKind("Sam from Marketplace")).toBe("unknown");
    expect(contactKind("12345")).toBe("unknown");
    expect(contactKind(null)).toBe("unknown");
  });
});

describe("smsHref", () => {
  it("addresses a phone number and carries the whole link", () => {
    const href = smsHref(URL, "(410) 555-0123");
    expect(href.startsWith("sms:4105550123?&body=")).toBe(true);
    expect(decodeURIComponent(href.split("body=")[1])).toContain(URL);
  });

  it("leaves the recipient blank for an email", () => {
    expect(smsHref(URL, "sam@example.com").startsWith("sms:?&body=")).toBe(true);
  });
});

describe("mailtoHref", () => {
  it("addresses an email and carries the whole link", () => {
    const href = mailtoHref(URL, "sam@example.com");
    expect(href.startsWith("mailto:sam%40example.com?subject=")).toBe(true);
    expect(decodeURIComponent(href.split("body=")[1])).toContain(URL);
  });

  it("leaves the recipient blank for a phone number", () => {
    expect(mailtoHref(URL, "410-555-0123").startsWith("mailto:?subject=")).toBe(true);
  });
});
