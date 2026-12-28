"use client";

import { useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { refreshDocuments } from "@/api/queries";
import type { UploadResult } from "@/api/types";
import { uploadFile } from "@/api/upload";

export type UploadState =
  | { step: "waiting" }
  | { step: "sending"; share: number }
  | { step: "answered"; result: UploadResult }
  | { step: "failed"; error: Error };

export interface UploadItem {
  id: number;
  file: File;
  state: UploadState;
}

interface Uploads {
  items: UploadItem[];
  add: (files: Iterable<File>) => void;
  retry: (item: UploadItem) => void;
}

const UploadContext = createContext<Uploads | null>(null);

const AT_THE_SAME_TIME = 2;

/** Sits above the pages, so that files keep going while the person looks at another page. */
export function UploadProvider({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const [items, setItems] = useState<UploadItem[]>([]);
  const waiting = useRef<UploadItem[]>([]);
  const running = useRef(0);
  const lastId = useRef(0);

  const work = useCallback(async () => {
    const setState = (id: number, state: UploadState) =>
      setItems((all) => all.map((item) => (item.id === id ? { ...item, state } : item)));

    if (running.current >= AT_THE_SAME_TIME) return;
    running.current += 1;
    for (let item = waiting.current.shift(); item; item = waiting.current.shift()) {
      const { id, file } = item;
      setState(id, { step: "sending", share: 0 });
      try {
        const result = await uploadFile(file, (share) => setState(id, { step: "sending", share }));
        setState(id, { step: "answered", result });
        void refreshDocuments(client);
      } catch (error) {
        setState(id, { step: "failed", error: error as Error });
      }
    }
    running.current -= 1;
  }, [client]);

  const start = useCallback(
    (added: UploadItem[]) => {
      waiting.current.push(...added);
      for (let worker = 0; worker < AT_THE_SAME_TIME; worker += 1) void work();
    },
    [work],
  );

  const add = useCallback(
    (files: Iterable<File>) => {
      const added = Array.from(files, (file): UploadItem => {
        lastId.current += 1;
        return { id: lastId.current, file, state: { step: "waiting" } };
      });
      setItems((all) => [...added, ...all]);
      start(added);
    },
    [start],
  );

  const retry = useCallback(
    (item: UploadItem) => {
      const again: UploadItem = { ...item, state: { step: "waiting" } };
      setItems((all) => all.map((other) => (other.id === item.id ? again : other)));
      start([again]);
    },
    [start],
  );

  const isSending = items.some(({ state }) => state.step === "waiting" || state.step === "sending");
  useEffect(() => {
    if (!isSending) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [isSending]);

  return <UploadContext value={{ items, add, retry }}>{children}</UploadContext>;
}

export function useUploads(): Uploads {
  const uploads = useContext(UploadContext);
  if (!uploads) throw new Error("useUploads needs UploadProvider around it");
  return uploads;
}
