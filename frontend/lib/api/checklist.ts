// The buyer's Maryland titling checklist (backend apps/mva_guide/api/).
import { apiFetch, type Schemas } from "./client";

export type ChecklistPage = Schemas["ChecklistPage"];
export type ChecklistStep = Schemas["Step"];
export type Question = Schemas["Question"];

export function getChecklist(dealId: string): Promise<ChecklistPage> {
  return apiFetch<ChecklistPage>(`/api/deals/${dealId}/checklist/`);
}

/** Builds (or rebuilds) the checklist from a full set of answers. */
export function saveAnswers(
  dealId: string,
  answers: Record<string, string>,
): Promise<ChecklistPage> {
  return apiFetch<ChecklistPage>(`/api/deals/${dealId}/checklist/`, {
    method: "PUT",
    body: { answers },
  });
}

export function setStepCompleted(
  dealId: string,
  stepId: string,
  completed: boolean,
): Promise<ChecklistPage> {
  return apiFetch<ChecklistPage>(
    `/api/deals/${dealId}/checklist/steps/${stepId}/`,
    { method: "PATCH", body: { completed } },
  );
}
