// The buyer's Maryland titling and registration checklist (CLAUDE.md
// section 10). First a short interview, one question at a time, then the
// exact steps, forms, and estimated fees for this buyer, each traced to
// its official source. Nothing here is legal advice, and the screen says
// so.
"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { Loading } from "@/components/app-shell";
import { BackToDeal } from "@/components/deal/deal-screen";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { useRequireSession } from "@/hooks/use-session";
import {
  getChecklist,
  saveAnswers,
  setStepCompleted,
  type ChecklistPage,
  type Question,
} from "@/lib/api/checklist";
import { ApiError, errorMessage } from "@/lib/api/client";
import { formatCents } from "@/lib/money";

type FeeLine = NonNullable<ChecklistPage["checklist"]>["fee_estimate"]["lines"][number];

function amount(low: number, high: number): string {
  return low === high ? formatCents(low) : `${formatCents(low)} to ${formatCents(high)}`;
}

function Interview({
  questions,
  initial,
  onSubmit,
  onCancel,
}: {
  questions: Question[];
  initial: Record<string, string>;
  onSubmit: (answers: Record<string, string>) => Promise<void>;
  /** Only when changing answers on an existing checklist. */
  onCancel?: () => void;
}) {
  const [answers, setAnswers] = useState(initial);
  const [index, setIndex] = useState(0);
  const [busy, setBusy] = useState(false);
  const question = questions[index];
  const isLast = index === questions.length - 1;
  // Every question needs an answer before the checklist can be built.
  const allAnswered = questions.every((q) => Boolean(answers[q.key]));

  function choose(value: string) {
    setAnswers({ ...answers, [question.key]: value });
    // Each answer moves on to the next question. The last one waits for
    // an explicit "See my checklist", so finishing is a clear step
    // rather than something that happens on the last tap.
    if (!isLast) setIndex(index + 1);
  }

  async function submit() {
    setBusy(true);
    try {
      await onSubmit(answers);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <p className="text-xs text-muted-foreground">
          Question {index + 1} of {questions.length}
        </p>
        <CardTitle className="text-lg">{question.prompt}</CardTitle>
        <CardDescription>{question.help_text}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-2">
        {question.options.map((option) => (
          <Button
            key={option.value}
            variant={answers[question.key] === option.value ? "default" : "outline"}
            className="h-auto min-h-11 justify-start py-2 text-left whitespace-normal"
            onClick={() => choose(option.value)}
            disabled={busy}
          >
            {option.label}
          </Button>
        ))}
        {isLast && (
          <Button size="lg" className="mt-2 h-12" onClick={submit} disabled={busy || !allAnswered}>
            {busy ? "Building your checklist…" : onCancel ? "Update my checklist" : "See my checklist"}
          </Button>
        )}
        {index > 0 && (
          <Button variant="ghost" onClick={() => setIndex(index - 1)} disabled={busy}>
            Back
          </Button>
        )}
        {onCancel && (
          <Button variant="ghost" onClick={onCancel} disabled={busy}>
            Cancel, keep my answers
          </Button>
        )}
      </CardContent>
    </Card>
  );
}

function FeeLines({ lines }: { lines: FeeLine[] }) {
  return (
    <ul className="flex flex-col gap-1 text-sm">
      {lines.map((line) => (
        <li key={line.code} className="flex flex-col">
          <span className="flex justify-between gap-2">
            <span>{line.name}</span>
            <span className="tabular-nums">{amount(line.low_cents, line.high_cents)}</span>
          </span>
          <span className="text-xs text-muted-foreground">
            {line.explanation}{" "}
            <a href={line.source_url} target="_blank" rel="noopener noreferrer" className="underline">
              Source: {line.source_title}
            </a>
          </span>
        </li>
      ))}
    </ul>
  );
}

export default function ChecklistScreen() {
  const { dealId } = useParams<{ dealId: string }>();
  const { user } = useRequireSession();
  const queryClient = useQueryClient();
  const key = ["checklist", dealId];
  const page = useQuery({ queryKey: key, queryFn: () => getChecklist(dealId), enabled: Boolean(user) });
  const [editing, setEditing] = useState(false);

  if (!user || page.isPending) return <Loading />;
  if (page.error) {
    const notFound = page.error instanceof ApiError && page.error.status === 404;
    return (
      <div className="flex flex-col gap-4 py-8 text-center">
        <h1 className="text-xl font-semibold">{notFound ? "No checklist here" : "Couldn't load the checklist"}</h1>
        <p className="text-sm text-muted-foreground">
          {notFound ? "The titling checklist is for the buyer on a completed deal." : errorMessage(page.error)}
        </p>
        <Button asChild variant="secondary">
          <Link href={`/deals/${dealId}`}>Back to the deal</Link>
        </Button>
      </div>
    );
  }

  const data = page.data;
  const checklist = data.checklist;

  async function submitAnswers(answers: Record<string, string>) {
    try {
      queryClient.setQueryData(key, await saveAnswers(dealId, answers));
      setEditing(false);
    } catch (error) {
      toast.error(errorMessage(error));
    }
  }

  async function toggle(stepId: string, completed: boolean) {
    try {
      queryClient.setQueryData(key, await setStepCompleted(dealId, stepId, completed));
    } catch (error) {
      toast.error(errorMessage(error));
    }
  }

  return (
    <>
      <BackToDeal dealId={dealId} />
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">Title and register your car</h1>
        <p className="text-sm text-muted-foreground">
          Your Maryland MVA checklist. This is general guidance, not legal advice. The MVA decides the final
          requirements and fees.
        </p>
      </div>

      {!checklist || editing ? (
        <Interview
          questions={data.questions}
          initial={checklist?.answers ?? {}}
          onSubmit={submitAnswers}
          onCancel={checklist ? () => setEditing(false) : undefined}
        />
      ) : (
        <>
          <Card>
            <CardHeader>
              <CardTitle>
                {checklist.progress.completed} of {checklist.progress.total} steps done
              </CardTitle>
              <CardDescription>
                Estimated MVA taxes and fees:{" "}
                <span className="font-medium text-foreground">
                  {amount(checklist.fee_estimate.total_low_cents, checklist.fee_estimate.total_high_cents)}
                </span>
                . Paid to the MVA, not RightCar.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-3">
              <FeeLines lines={checklist.fee_estimate.lines} />
              <Button variant="outline" onClick={() => setEditing(true)}>
                Change my answers
              </Button>
            </CardContent>
          </Card>

          <ol className="flex flex-col gap-3">
            {checklist.steps.map((step) => (
              <li key={step.id} className="flex gap-3 rounded-lg border p-4">
                <Checkbox
                  id={`step-${step.id}`}
                  checked={step.completed}
                  onCheckedChange={(checked) => toggle(step.id, checked === true)}
                  className="mt-1 size-5"
                />
                <div className="flex flex-1 flex-col gap-1">
                  <label htmlFor={`step-${step.id}`} className="font-medium">
                    {step.order}. {step.title}
                    {step.optional && <span className="ml-1 text-xs font-normal text-muted-foreground">(optional)</span>}
                  </label>
                  <p className="text-sm text-muted-foreground">{step.explanation}</p>
                  {step.form_number && (
                    <p className="text-sm">
                      Form{" "}
                      {step.form_url ? (
                        <a href={step.form_url} target="_blank" rel="noopener noreferrer" className="underline">
                          {step.form_number}
                        </a>
                      ) : (
                        step.form_number
                      )}
                    </p>
                  )}
                  {step.fees.length > 0 && <FeeLines lines={step.fees} />}
                  <a
                    href={step.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-xs text-muted-foreground underline"
                  >
                    Source: {step.source_title}
                  </a>
                </div>
              </li>
            ))}
          </ol>
          <p className="text-center text-sm text-muted-foreground">
            Your progress is saved as you check steps off. Come back any time from the deal.
          </p>
          <Button asChild variant="secondary" size="lg" className="h-12">
            <Link href={`/deals/${dealId}`}>Back to the deal</Link>
          </Button>
        </>
      )}
    </>
  );
}
