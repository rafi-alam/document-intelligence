"use client";

import type { ReactNode } from "react";

import { useOverflow, type Overflow } from "./use-overflow";

export function PageTitle({ children }: { children: ReactNode }) {
  return (
    <h1 className="text-[30px] leading-[1.2] font-extrabold tracking-[-0.02em] wrap-anywhere">
      {children}
    </h1>
  );
}

export function SectionTitle({ children }: { children: ReactNode }) {
  return <h2 className="text-[19px] leading-[1.3] font-bold">{children}</h2>;
}

export const BOX = "rounded-xl border border-line bg-white";

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`${BOX} p-5 ${className}`}>{children}</div>;
}

/** White box with a line between the rows. */
export function RowList({ children }: { children: ReactNode }) {
  return <ul className={`${BOX} divide-y divide-line overflow-hidden`}>{children}</ul>;
}

/** Lies over the sides of a box that scrolls, and shows that there is more. */
export function MoreShadows({ overflow, from = 0 }: { overflow: Overflow; from?: number }) {
  const side = "pointer-events-none absolute inset-y-0 z-2 w-9 from-brand/20 to-transparent";
  return (
    <>
      {overflow.left && <div className={`${side} bg-linear-to-r`} style={{ left: from }} />}
      {overflow.right && <div className={`${side} right-0 bg-linear-to-l`} />}
      {overflow.down && (
        <div className="pointer-events-none absolute inset-x-0 bottom-0 z-2 h-7 bg-linear-to-t from-brand/20 to-transparent" />
      )}
    </>
  );
}

/** Scrolls sideways on narrow screens, so that the page itself never does. */
export function TableBox({ label, children }: { label: string; children: ReactNode }) {
  const [box, overflow] = useOverflow<HTMLDivElement>();
  return (
    <div className={`${BOX} relative overflow-hidden`}>
      <div
        ref={box}
        role="region"
        aria-label={label}
        tabIndex={0}
        className="overflow-x-auto -outline-offset-3 [&_tbody_tr:not(:last-child)]:border-b [&_tbody_tr]:border-line [&_td]:px-4 [&_td]:py-3 [&_td]:align-top [&_th]:align-top [&_th]:px-4 [&_th]:py-3 [&_thead_th]:text-[13px] [&_thead_th]:font-semibold [&_thead_th]:text-muted [&_thead_tr]:border-b [&_thead_tr]:border-line"
      >
        {children}
      </div>
      <MoreShadows overflow={overflow} />
    </div>
  );
}

export function ProgressBar({ share, label }: { share: number; label: string }) {
  const percent = Math.round(Math.min(Math.max(share, 0), 1) * 100);
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuenow={percent}
      className="h-1.5 overflow-hidden rounded-full bg-[#dce3ef]"
    >
      <div
        className="h-full bg-focus transition-[width] duration-300"
        style={{ width: `${percent}%` }}
      />
    </div>
  );
}
