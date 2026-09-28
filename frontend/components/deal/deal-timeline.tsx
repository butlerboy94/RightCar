// Where the deal is in the whole process, from start to done. Each step
// is marked done, current, or still to come, so nobody has to guess how
// much is left (CLAUDE.md guiding principle: no surprises).
import { Check } from "lucide-react";

import type { Deal } from "@/lib/api/deals";
import { DEAL_STATE_LABELS, DEAL_STATES, type DealState } from "@/lib/deal-states";

export function DealTimeline({ deal }: { deal: Deal }) {
  const index = DEAL_STATES.indexOf(deal.state as DealState);
  // A side state (cancelled, disputed, ...) isn't on the main line. The
  // header and the status message explain it instead.
  if (index === -1) return null;

  return (
    <ol className="flex flex-col gap-2" aria-label="Deal progress">
      {DEAL_STATES.map((state, position) => {
        const done = position < index || deal.state === "closed";
        const current = position === index && deal.state !== "closed";
        return (
          <li key={state} className="flex items-center gap-3 text-sm" aria-current={current ? "step" : undefined}>
            <span
              className={
                done
                  ? "flex size-5 items-center justify-center rounded-full bg-primary text-primary-foreground"
                  : current
                    ? "size-5 rounded-full border-2 border-primary"
                    : "size-5 rounded-full border border-muted-foreground/40"
              }
              aria-hidden
            >
              {done && <Check className="size-3" />}
            </span>
            <span className={current ? "font-medium" : done ? "" : "text-muted-foreground"}>
              {DEAL_STATE_LABELS[state]}
            </span>
          </li>
        );
      })}
    </ol>
  );
}
