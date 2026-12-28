import type { Metadata } from "next";
import { Suspense } from "react";

import { SignInCard } from "@/features/session/sign-in-card";

export const metadata: Metadata = { title: "Sign in" };

export default function SignInPage() {
  return (
    <main className="flex min-h-screen items-center justify-center px-4 py-6">
      <Suspense>
        <SignInCard />
      </Suspense>
    </main>
  );
}
