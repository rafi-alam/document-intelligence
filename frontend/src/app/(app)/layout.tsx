import { Suspense, type ReactNode } from "react";

import { AppFrame } from "@/features/session/app-frame";

export default function AppLayout({ children }: { children: ReactNode }) {
  return (
    <AppFrame>
      {/* The pages read filters from the address, which is only known in the browser. */}
      <Suspense>{children}</Suspense>
    </AppFrame>
  );
}
