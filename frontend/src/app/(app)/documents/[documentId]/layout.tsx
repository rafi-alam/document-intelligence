import type { ReactNode } from "react";

import { DocumentFrame } from "@/features/documents/document-frame";

export default function DocumentLayout({ children }: { children: ReactNode }) {
  return <DocumentFrame>{children}</DocumentFrame>;
}
