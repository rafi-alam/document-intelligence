"use client";

import { ArrowButton } from "@/components/button";
import { INPUT_CLASS } from "@/components/fields";
import { formatCount } from "@/format/values";

interface PageChooserProps {
  pageNumber: number;
  pageCount: number;
  onChange: (pageNumber: number) => void;
}

export function PageChooser({ pageNumber, pageCount, onChange }: PageChooserProps) {
  if (pageCount <= 1) return <span className="text-muted">Page 1 of 1</span>;
  return (
    <div className="flex items-center gap-2">
      <ArrowButton
        direction="left"
        aria-label="Previous page"
        disabled={pageNumber <= 1}
        onClick={() => onChange(pageNumber - 1)}
      />
      <form
        // The key fills the box again when the page changes in another way.
        key={pageNumber}
        className="flex items-center gap-2 text-muted"
        onSubmit={(event) => {
          event.preventDefault();
          const typed = Number(new FormData(event.currentTarget).get("page"));
          if (Number.isInteger(typed)) onChange(Math.min(Math.max(typed, 1), pageCount));
        }}
      >
        <label htmlFor="page-number">Page</label>
        <input
          id="page-number"
          name="page"
          inputMode="numeric"
          defaultValue={pageNumber}
          className={`${INPUT_CLASS} !w-18 text-center`}
        />
        of {formatCount(pageCount)}
      </form>
      <ArrowButton
        direction="right"
        aria-label="Next page"
        disabled={pageNumber >= pageCount}
        onClick={() => onChange(pageNumber + 1)}
      />
    </div>
  );
}
