import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

export default defineConfig([
  ...nextVitals,
  ...nextTs,
  // Files that programs write: Next.js, the copy of pdf.js, and the types from the backend.
  globalIgnores([".next/**", "next-env.d.ts", "public/pdfjs/**", "src/api/schema.ts"]),
]);
