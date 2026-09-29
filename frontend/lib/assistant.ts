// The small pieces of assistant UI logic, kept pure so they're easy to
// test: what history to send back with a question, which questions to
// suggest for where a deal stands, and how to say in plain words which
// of RightCar's data an answer was based on (CLAUDE.md section 9, "the
// AI shows its work").
import type { AssistantAnswer, AssistantTurn } from "@/lib/api/assistant";
import type { Deal } from "@/lib/api/deals";

/** Mirrors MAX_HISTORY_TURNS in backend apps/assistant/api/views.py. */
export const MAX_HISTORY_TURNS = 10;

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  /** The full reply, for assistant messages. */
  answer?: AssistantAnswer;
}

/** The last few messages, in the shape the API takes. Conversations
 * aren't stored on the server, so this is how a follow-up question
 * ("and when is it charged?") keeps its meaning. */
export function historyToSend(messages: ChatMessage[]): AssistantTurn[] {
  return messages.slice(-MAX_HISTORY_TURNS).map(({ role, text }) => ({ role, text }));
}

// Plain words for each context section (backend apps/assistant/context.py).
const SECTION_LABELS: Record<string, string> = {
  how_rightcar_works: "how RightCar works",
  deal: "where your deal stands",
  vehicle: "the vehicle",
  title_check: "the title check",
  terms: "the agreed terms",
  fees: "your fees",
  escrow: "escrow",
  odometer: "the odometer reading",
  documents: "your documents",
  titling_checklist: "your Maryland checklist",
};

/** "Based on your fees and the agreed terms", or null when the answer
 * cited nothing (an "I don't know"). Unknown section names are skipped
 * rather than shown raw. */
export function citationText(sections: string[]): string | null {
  const labels = [
    ...new Set(sections.map((section) => SECTION_LABELS[section.split(".")[0]]).filter(Boolean)),
  ];
  if (labels.length === 0) return null;
  const list =
    labels.length === 1 ? labels[0] : `${labels.slice(0, -1).join(", ")} and ${labels[labels.length - 1]}`;
  return `Based on ${list}`;
}

type DealFacts = Pick<Deal, "state" | "my_role">;

/** A few starting questions that fit where the deal is right now. */
export function suggestedQuestions(deal: DealFacts | null): string[] {
  if (deal === null) {
    return ["How does RightCar keep my money safe?", "What does RightCar cost?", "What happens after I start a deal?"];
  }
  const questions = ["What happens next?"];
  switch (deal.state) {
    case "created":
    case "invited":
    case "parties_verified":
      questions.push("Why do we both need to verify our identity?");
      break;
    case "vehicle_verified":
    case "terms_agreed":
      questions.push(deal.my_role === "buyer" ? "How much will I pay in total?" : "How much will I receive?");
      questions.push("When is the RightCar fee charged?");
      break;
    case "funded":
    case "documents_signed":
    case "handoff_confirmed":
      questions.push("What am I signing?", "What does the odometer disclosure mean?");
      break;
    case "funds_released":
    case "closed":
      if (deal.my_role === "buyer") questions.push("How much will the MVA charge me?", "What do I bring to the MVA?");
      else questions.push("How much did I receive after fees?");
      break;
    default:
      questions.push("Were any fees charged?");
  }
  return questions;
}
