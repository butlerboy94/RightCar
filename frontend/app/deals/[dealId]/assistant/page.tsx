// The assistant for one deal: it can see this deal's state, terms, fees,
// documents, and (for the buyer) the Maryland checklist, and answers only
// from those (CLAUDE.md section 9). The deal header stays on screen, and
// the chat keeps its messages while the deal polls underneath it.
"use client";

import { AssistantChat } from "@/components/assistant/assistant-chat";
import { DealScreen } from "@/components/deal/deal-screen";

export default function DealAssistantPage() {
  return <DealScreen>{(deal) => <AssistantChat deal={deal} />}</DealScreen>;
}
