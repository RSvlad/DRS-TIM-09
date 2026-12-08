import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// VITE_* promenljive se citaju iz .env u korenu repozitorijuma (isti fajl kao engine).
export default defineConfig({
  plugins: [react()],
  envDir: "..",
  server: { port: 5173, strictPort: true },
});
