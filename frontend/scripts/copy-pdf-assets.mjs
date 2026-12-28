// Copies the parts of pdf.js that the browser loads by address: the worker, and what it needs for
// scans, for fonts that are not in the file, and for Asian text. Runs before "dev" and "build".
import { cpSync, mkdirSync, rmSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const source = join(root, "node_modules", "pdfjs-dist");
const target = join(root, "public", "pdfjs");

rmSync(target, { recursive: true, force: true });
mkdirSync(target, { recursive: true });
cpSync(join(source, "build", "pdf.worker.min.mjs"), join(target, "pdf.worker.min.mjs"));
for (const folder of ["cmaps", "iccs", "standard_fonts", "wasm"]) {
  cpSync(join(source, folder), join(target, folder), { recursive: true });
}
