"use client";

import { useEffect, useRef } from "react";

import type { DocumentPage } from "@/api/types";
import { Notice } from "@/components/notice";

import { withoutSpaces } from "./find-in-page";
import type { Mark } from "./selection";

interface TextPageProps {
  page: DocumentPage;
  mark: Mark | null;
}

/** The text as the system read it, with the line of the selected value marked. */
export function TextPage({ page, mark }: TextPageProps) {
  return (
    <>
      <PageWarnings page={page} />
      <Lines content={page.content} mark={mark} />
    </>
  );
}

/** What went wrong when the page was read. */
export function PageWarnings({ page }: { page: DocumentPage }) {
  return (
    <>
      {page.requires_review && page.ocr_confidence !== null && (
        <Notice tone="warn">
          This scan is hard to read. The text was recognised with{" "}
          {Math.round(page.ocr_confidence * 100)}% confidence.
        </Notice>
      )}
      {page.warnings
        .filter(({ code }) => code !== "low_ocr_confidence")
        .map(({ code, message }) => (
          <Notice key={code} tone="warn">
            {message}
          </Notice>
        ))}
    </>
  );
}

function Lines({ content, mark }: { content: string; mark: Mark | null }) {
  const lines = content.split("\n");
  const wanted = mark && withoutSpaces(mark.quote);
  const marked = wanted ? lines.findIndex((line) => withoutSpaces(line) === wanted) : -1;
  const target = useRef<HTMLDivElement>(null);
  const scrolls = mark?.isAutomatic === false;
  useEffect(() => {
    if (scrolls) target.current?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [marked, scrolls]);
  if (!content.trim()) return <p className="text-muted">There is no text on this page.</p>;
  return (
    <div className="rounded-[10px] border border-[#c3ccdd] bg-white px-3.5 py-5 leading-[1.9] wrap-anywhere whitespace-pre-wrap">
      {lines.map((line, index) => (
        <div
          key={index}
          ref={index === marked ? target : undefined}
          className={`min-h-[1.9em] scroll-m-24 px-2 ${index === marked ? "bg-mark" : ""}`}
        >
          {line}
        </div>
      ))}
    </div>
  );
}
