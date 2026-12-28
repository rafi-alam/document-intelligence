"use client";

import { useRef, useState, type DragEvent } from "react";

import { Button } from "@/components/button";
import { PageTitle, RowList, SectionTitle } from "@/components/layout";
import { Notice } from "@/components/notice";
import { useCanEdit } from "@/features/session/user";

import { useUploads } from "./upload-context";
import { UploadRow } from "./upload-row";

const FILE_ENDINGS = ".pdf,.jpg,.jpeg,.png,.tif,.tiff,.xlsx,.xls,.csv";

export function UploadPage() {
  const canEdit = useCanEdit();
  const { items, add } = useUploads();
  return (
    <>
      <PageTitle>Upload files</PageTitle>
      {canEdit ? (
        <DropArea onFiles={add} />
      ) : (
        <Notice tone="warn">Your account can look at documents but not upload them.</Notice>
      )}
      {items.length > 0 && (
        <section className="flex flex-col gap-3">
          <SectionTitle>This upload</SectionTitle>
          <RowList>
            {items.map((item) => (
              <UploadRow key={item.id} item={item} />
            ))}
          </RowList>
          <p className="text-muted">
            You can go to another page of this app. Once a file is sent, you can also close it:
            processing continues in the background.
          </p>
        </section>
      )}
    </>
  );
}

function DropArea({ onFiles }: { onFiles: (files: Iterable<File>) => void }) {
  const [isOver, setIsOver] = useState(false);
  const picker = useRef<HTMLInputElement>(null);

  function drop(event: DragEvent) {
    event.preventDefault();
    setIsOver(false);
    if (event.dataTransfer.files.length) onFiles(event.dataTransfer.files);
  }

  return (
    <div
      onDragOver={(event) => {
        event.preventDefault();
        setIsOver(true);
      }}
      onDragLeave={() => setIsOver(false)}
      onDrop={drop}
      className={`flex flex-col items-center gap-3.5 rounded-xl border-2 border-dashed px-6 py-10 text-center ${
        isOver ? "border-brand bg-brand-soft" : "border-[#8492ae] bg-white"
      }`}
    >
      <p className="text-[19px] font-bold">Drop files here</p>
      <Button onClick={() => picker.current?.click()}>Choose files</Button>
      <input
        ref={picker}
        type="file"
        multiple
        accept={FILE_ENDINGS}
        aria-label="Files to upload"
        className="hidden"
        onChange={(event) => {
          if (event.target.files?.length) onFiles(event.target.files);
          // So that choosing the same file again counts as a change.
          event.target.value = "";
        }}
      />
      <p className="max-w-[60ch] text-muted">
        PDF, JPG, PNG, TIFF, XLSX, XLS and CSV. You can choose several files at once. Long PDFs are
        fine.
      </p>
    </div>
  );
}
