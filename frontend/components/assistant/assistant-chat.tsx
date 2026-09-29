// The assistant chat (CLAUDE.md section 9): ask about RightCar in
// general, or about one deal. Answers come only from RightCar's own data
// (backend apps/assistant/context.py), each one says what it was based
// on, and simulated answers are labeled while the mock is on (section 17
// rule 14).
//
// The conversation lives only in this component: nothing is saved on
// the server, and leaving the screen starts a fresh chat. The last few
// messages go back with each question so follow-ups make sense.
"use client";

import { useEffect, useRef, useState } from "react";
import { SendHorizontal } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { askAssistant } from "@/lib/api/assistant";
import { ApiError, errorMessage } from "@/lib/api/client";
import type { Deal } from "@/lib/api/deals";
import { citationText, historyToSend, suggestedQuestions, type ChatMessage } from "@/lib/assistant";

/** Mirrors MAX_QUESTION_CHARS in backend apps/assistant/api/views.py. */
const MAX_QUESTION_CHARS = 1000;

function friendlyError(error: unknown): string {
  if (error instanceof ApiError && error.status === 429) {
    return "You've asked a lot of questions in a row. Wait a minute, then try again.";
  }
  return errorMessage(error);
}

function AssistantBubble({ message }: { message: ChatMessage }) {
  const answer = message.answer;
  const unsure = answer && (!answer.knows_answer || answer.blocked);
  const basedOn = answer ? citationText(answer.cited_sections) : null;
  return (
    <div
      className={`flex max-w-[90%] flex-col gap-2 self-start rounded-2xl rounded-bl-sm border px-4 py-3 text-sm ${
        unsure ? "bg-background text-muted-foreground" : "bg-muted"
      }`}
    >
      <p className="whitespace-pre-wrap">{message.text}</p>
      {(basedOn || answer?.simulated) && (
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          {answer?.simulated && <Badge variant="outline">Simulated answer</Badge>}
          {basedOn && <span>{basedOn}</span>}
        </div>
      )}
    </div>
  );
}

export function AssistantChat({ deal }: { deal: Deal | null }) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const nextId = useRef(0);
  const bottom = useRef<HTMLDivElement>(null);

  // Keep the newest message (or the "thinking" line) in view.
  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy]);

  async function ask(question: string) {
    const text = question.trim();
    if (!text || busy) return;
    const history = historyToSend(messages);
    const mine: ChatMessage = { id: String(nextId.current++), role: "user", text };
    setMessages((current) => [...current, mine]);
    setDraft("");
    setError(null);
    setBusy(true);
    try {
      const answer = await askAssistant({ question: text, deal_id: deal?.id ?? null, history });
      setMessages((current) => [
        ...current,
        { id: String(nextId.current++), role: "assistant", text: answer.answer, answer },
      ]);
    } catch (caught) {
      // Take the question back out and put it in the box, so trying
      // again is one tap.
      setMessages((current) => current.filter((message) => message.id !== mine.id));
      setDraft(text);
      setError(friendlyError(caught));
    } finally {
      setBusy(false);
    }
  }

  function onKeyDown(event: React.KeyboardEvent<HTMLTextAreaElement>) {
    // Enter sends, Shift+Enter adds a line (on a keyboard that has one).
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void ask(draft);
    }
  }

  return (
    <div className="flex flex-1 flex-col gap-4">
      <p className="text-xs text-muted-foreground">
        Answers come only from {deal ? "this deal's details, " : ""}RightCar&apos;s own information
        {deal?.my_role === "buyer" ? " and your Maryland checklist" : ""}. It can&apos;t take actions for you, and
        it isn&apos;t legal or tax advice.
      </p>

      <div className="flex flex-1 flex-col gap-3" aria-live="polite">
        {messages.length === 0 && (
          <div className="flex flex-col gap-2">
            <p className="text-sm font-medium">Try asking:</p>
            <div className="flex flex-wrap gap-2">
              {suggestedQuestions(deal).map((question) => (
                <Button
                  key={question}
                  variant="outline"
                  className="h-auto min-h-9 whitespace-normal py-2 text-left"
                  onClick={() => void ask(question)}
                >
                  {question}
                </Button>
              ))}
            </div>
          </div>
        )}
        {messages.map((message) =>
          message.role === "user" ? (
            <p
              key={message.id}
              className="max-w-[85%] self-end whitespace-pre-wrap rounded-2xl rounded-br-sm bg-primary px-4 py-3 text-sm text-primary-foreground"
            >
              {message.text}
            </p>
          ) : (
            <AssistantBubble key={message.id} message={message} />
          ),
        )}
        {busy && <p className="self-start text-sm text-muted-foreground">Thinking…</p>}
        <div ref={bottom} />
      </div>

      <form
        onSubmit={(event) => {
          event.preventDefault();
          void ask(draft);
        }}
        className="sticky bottom-0 -mx-4 flex flex-col gap-2 border-t bg-background px-4 pt-3 pb-[calc(env(safe-area-inset-bottom,0px)+0.75rem)]"
      >
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <div className="flex items-end gap-2">
          <label htmlFor="assistant-question" className="sr-only">
            Your question
          </label>
          <textarea
            id="assistant-question"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={onKeyDown}
            maxLength={MAX_QUESTION_CHARS}
            rows={1}
            placeholder={deal ? "Ask about this deal" : "Ask about RightCar"}
            className="max-h-32 min-h-11 flex-1 resize-none rounded-lg border border-input bg-transparent px-3 py-2.5 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm"
          />
          <Button type="submit" size="icon-lg" className="size-11" disabled={busy || !draft.trim()} aria-label="Send">
            <SendHorizontal aria-hidden />
          </Button>
        </div>
      </form>
    </div>
  );
}
