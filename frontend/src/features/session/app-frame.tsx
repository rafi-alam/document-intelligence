"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import { ApiError } from "@/api/client";
import { useSession } from "@/api/queries";
import { ErrorNotice, Loading } from "@/components/notice";
import { UploadProvider } from "@/features/upload/upload-context";

import { AccountMenu } from "./account-menu";
import { MainMenu } from "./main-menu";
import { UserContext } from "./user";

/** The bars around every page. Shows a page only to somebody who is signed in. */
export function AppFrame({ children }: { children: ReactNode }) {
  const router = useRouter();
  const session = useSession();
  const isSignedOut = session.error instanceof ApiError && session.error.status === 401;

  useEffect(() => {
    if (!isSignedOut) return;
    const here = window.location.pathname + window.location.search;
    router.replace(here === "/" ? "/sign-in" : `/sign-in?next=${encodeURIComponent(here)}`);
  }, [isSignedOut, router]);

  if (isSignedOut || !session.data) {
    return (
      <main className="mx-auto max-w-xl px-4 py-24">
        {session.error && !isSignedOut ? (
          <ErrorNotice error={session.error} onRetry={() => void session.refetch()} />
        ) : (
          <Loading />
        )}
      </main>
    );
  }
  return (
    <UserContext value={session.data}>
      <UploadProvider>
        <header className="flex items-center justify-between gap-4 border-b border-line bg-white px-4 py-2 md:px-8 md:py-2.5">
          <Link href="/" className="text-lg font-extrabold tracking-[-0.01em] text-brand">
            Document Intelligence
          </Link>
          <AccountMenu />
        </header>
        <MainMenu />
        <main className="mx-auto flex max-w-[1440px] flex-col gap-7 px-4 pt-6 pb-28 md:py-8 md:pr-8 md:pl-[150px]">
          {children}
        </main>
      </UploadProvider>
    </UserContext>
  );
}
