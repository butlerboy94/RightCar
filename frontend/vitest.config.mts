// Vitest runs the frontend's unit tests: the pure logic that money,
// polling, and navigation depend on (CLAUDE.md section 17 rule 12).
// Components are exercised end to end in the browser instead.
import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

export default defineConfig({
  resolve: {
    alias: { "@": fileURLToPath(new URL("./", import.meta.url)) },
  },
  test: {
    include: ["tests/**/*.test.ts"],
    environment: "node",
  },
});
