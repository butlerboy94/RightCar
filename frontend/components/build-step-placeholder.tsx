// Shared placeholder shown on routes that exist for the repo map (CLAUDE.md
// section 12) but whose real UI lands in a later build step (section 16).
// Delete the usage once a route's real page is built, this component can
// stay for the routes that still need it.
export function BuildStepPlaceholder({
  title,
  step,
}: {
  title: string;
  step: string;
}) {
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-2 px-4 py-16 text-center">
      <h1 className="text-xl font-semibold">{title}</h1>
      <p className="max-w-md text-balance text-sm text-muted-foreground">
        Not built yet. This screen arrives in {step}.
      </p>
    </main>
  );
}
