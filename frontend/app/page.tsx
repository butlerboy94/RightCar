// Landing page. Placeholder for build step 1 (scaffold); the real
// marketing/product copy and "start a deal" flow arrive in build step 7.
export default function Home() {
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-4 px-4 py-16 text-center">
      <h1 className="text-3xl font-semibold tracking-tight">RightCar</h1>
      <p className="max-w-md text-balance text-muted-foreground">
        Maryland private party car sales, verified, escrow protected, and
        simple. The buyer and seller flow lands in a later build step, see{" "}
        <code>CLAUDE.md</code> section 16.
      </p>
    </main>
  );
}
