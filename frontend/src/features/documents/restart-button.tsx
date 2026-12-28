"use client";

import { useRef } from "react";

import { ApiError } from "@/api/client";
import { useRestart, type Restart } from "@/api/queries";
import { Button } from "@/components/button";
import { ErrorNotice } from "@/components/notice";
import { useCanEdit } from "@/features/session/user";

interface RestartButtonProps {
  documentId: string;
  action?: Restart;
  look?: "secondary" | "text";
  children?: string;
}

/** Asks first if reading the document again would lose what a person entered. */
export function RestartButton({
  documentId,
  action = "reprocess",
  look = "secondary",
  children = "Process again",
}: RestartButtonProps) {
  const canEdit = useCanEdit();
  const restart = useRestart(documentId);
  const dialog = useRef<HTMLDialogElement>(null);
  if (!canEdit) return null;

  const wouldLose =
    restart.error instanceof ApiError && restart.error.code === "corrections_would_be_lost";
  return (
    <>
      <Button
        look={look}
        disabled={restart.isPending}
        onClick={() =>
          restart.mutate(
            { action },
            {
              onError: (error) => {
                if (error instanceof ApiError && error.code === "corrections_would_be_lost") {
                  dialog.current?.showModal();
                }
              },
            },
          )
        }
      >
        {children}
      </Button>
      {restart.error && !wouldLose && <ErrorNotice error={restart.error} />}
      <dialog
        ref={dialog}
        aria-labelledby={`restart-${documentId}`}
        className="m-auto w-[min(460px,calc(100%-32px))] rounded-2xl bg-white p-6 text-left text-ink shadow-float backdrop:bg-ink/40"
      >
        <h2 id={`restart-${documentId}`} className="text-[19px] font-bold">
          Discard what was entered by hand?
        </h2>
        <p className="mt-2">
          Values in this document were corrected or accepted. Reading it again finds the invoices
          anew, without these changes.
        </p>
        <div className="mt-5 flex flex-wrap gap-2.5">
          <Button
            onClick={() => {
              dialog.current?.close();
              restart.mutate({ action, discard: true });
            }}
          >
            Discard and process again
          </Button>
          <Button look="secondary" onClick={() => dialog.current?.close()}>
            Keep them
          </Button>
        </div>
      </dialog>
    </>
  );
}
