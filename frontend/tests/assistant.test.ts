// The assistant screen's pure logic: the history sent with a question,
// the "based on" line under an answer, and the suggested questions.
import { describe, expect, it } from "vitest";

import { citationText, historyToSend, MAX_HISTORY_TURNS, suggestedQuestions, type ChatMessage } from "@/lib/assistant";

describe("historyToSend", () => {
  it("sends only role and text, and only the last few messages", () => {
    const messages: ChatMessage[] = Array.from({ length: 13 }, (_, i) => ({
      id: String(i),
      role: i % 2 === 0 ? "user" : "assistant",
      text: `message ${i}`,
    }));
    const sent = historyToSend(messages);
    expect(sent).toHaveLength(MAX_HISTORY_TURNS);
    expect(sent[0]).toEqual({ role: "assistant", text: "message 3" });
    expect(sent.at(-1)).toEqual({ role: "user", text: "message 12" });
  });
});

describe("citationText", () => {
  it("says what the answer was based on in plain words", () => {
    expect(citationText(["fees"])).toBe("Based on your fees");
    expect(citationText(["fees", "terms.price", "deal"])).toBe(
      "Based on your fees, the agreed terms and where your deal stands",
    );
  });

  it("never shows a raw section name, and says nothing for an I don't know", () => {
    expect(citationText(["something_new"])).toBeNull();
    expect(citationText([])).toBeNull();
    expect(citationText(["fees", "fees"])).toBe("Based on your fees");
  });
});

describe("suggestedQuestions", () => {
  it("fits where the deal is and who you are", () => {
    expect(suggestedQuestions({ state: "terms_agreed", my_role: "buyer" })).toContain("How much will I pay in total?");
    expect(suggestedQuestions({ state: "terms_agreed", my_role: "seller" })).toContain("How much will I receive?");
    expect(suggestedQuestions({ state: "closed", my_role: "buyer" })).toContain("How much will the MVA charge me?");
    expect(suggestedQuestions({ state: "closed", my_role: "seller" })).not.toContain(
      "How much will the MVA charge me?",
    );
    expect(suggestedQuestions(null)).toContain("What does RightCar cost?");
  });
});
