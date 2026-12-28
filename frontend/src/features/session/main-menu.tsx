"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { Icon, type IconName } from "@/components/icons";

import { useCanEdit } from "./user";

const PAGES: { href: string; name: string; icon: IconName }[] = [
  { href: "/", name: "Overview", icon: "overview" },
  { href: "/documents", name: "Documents", icon: "documents" },
  { href: "/search", name: "Search", icon: "search" },
];

const ITEM =
  "flex h-[60px] w-[78px] flex-col items-center justify-center gap-[3px] rounded-2xl text-[13px] " +
  "leading-[1.2] md:h-[78px] md:w-[82px] md:gap-1.5";

/** Floats at the left, or at the bottom of a phone. */
export function MainMenu() {
  const path = usePathname();
  const canEdit = useCanEdit();
  const isActive = (href: string) => (href === "/" ? path === "/" : path.startsWith(href));

  return (
    <nav
      aria-label="Main"
      className="fixed bottom-4 left-1/2 z-10 flex -translate-x-1/2 gap-0.5 rounded-3xl border border-line bg-white p-1.5 shadow-float md:top-1/2 md:bottom-auto md:left-5 md:h-[min(680px,calc(100vh-160px))] md:min-h-[400px] md:translate-x-0 md:-translate-y-1/2 md:flex-col md:gap-2 md:p-2.5"
    >
      {PAGES.map(({ href, name, icon }) => (
        <Link
          key={href}
          href={href}
          aria-current={isActive(href) ? "page" : undefined}
          className={`${ITEM} ${isActive(href) ? "bg-brand font-bold text-white" : "font-semibold text-muted hover:bg-page"}`}
        >
          <Icon name={icon} size={28} strokeWidth={1.5} />
          {name}
        </Link>
      ))}
      {canEdit && (
        <>
          <div
            role="separator"
            className="mx-1.5 my-2 w-px bg-line-strong md:mx-2.5 md:my-[9.5px] md:h-px md:w-auto"
          />
          <Link
            href="/upload"
            aria-current={isActive("/upload") ? "page" : undefined}
            className={`${ITEM} bg-upload font-bold text-white hover:brightness-110 ${
              isActive("/upload") ? "outline-2 outline-offset-2 outline-upload" : ""
            }`}
          >
            <Icon name="upload" size={28} strokeWidth={1.5} />
            Upload
          </Link>
        </>
      )}
    </nav>
  );
}
