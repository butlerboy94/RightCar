// The AI assistant (backend apps/assistant/, CLAUDE.md section 9). One
// call: ask a question, optionally about one of your deals, with the
// last few messages for context. Nothing is stored on the server.
import { apiFetch, type Schemas } from "./client";

export type AssistantAnswer = Schemas["AssistantAnswer"];
export type AssistantTurn = Schemas["AssistantTurn"];

export function askAssistant(body: Schemas["AssistantQuestion"]): Promise<AssistantAnswer> {
  return apiFetch<AssistantAnswer>("/api/assistant/", { method: "POST", body });
}
