import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

// Testovima treba razvojna verzija React-a, i kad je NODE_ENV=production postavljen na racunaru.
process.env.NODE_ENV = "test";

export default defineConfig({
  plugins: [react()],
  test: { environment: "jsdom", setupFiles: "./tests/setup.js", restoreMocks: true },
});
