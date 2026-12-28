"use client";

import type { PDFDocumentLoadingTask, PDFDocumentProxy, RenderTask } from "pdfjs-dist";
import { useEffect, useRef, useState } from "react";

import { Loading, Notice } from "@/components/notice";

import { findInPage, type Box, type TextBox } from "./find-in-page";
import type { Mark } from "./selection";

const ASSETS = "/pdfjs/";
/** Sharp enough to read small print, without huge pictures on large screens. */
const LARGEST_WIDTH = 2400;

function usePdf(url: string) {
  const [pdf, setPdf] = useState<PDFDocumentProxy | null>(null);
  const [hasFailed, setHasFailed] = useState(false);

  useEffect(() => {
    let isGone = false;
    let task: PDFDocumentLoadingTask | undefined;
    async function open() {
      // pdf.js is large and only works in a browser, so it is loaded when it is needed.
      const { getDocument, GlobalWorkerOptions } = await import("pdfjs-dist");
      if (isGone) return;
      GlobalWorkerOptions.workerSrc = `${ASSETS}pdf.worker.min.mjs`;
      task = getDocument({
        url,
        withCredentials: true,
        // Only the parts for the page on screen, which matters for files with 1,000 pages.
        disableAutoFetch: true,
        disableStream: true,
        enableXfa: false,
        cMapUrl: `${ASSETS}cmaps/`,
        iccUrl: `${ASSETS}iccs/`,
        standardFontDataUrl: `${ASSETS}standard_fonts/`,
        wasmUrl: `${ASSETS}wasm/`,
      });
      const opened = await task.promise;
      if (!isGone) setPdf(opened);
    }
    open().catch(() => {
      if (!isGone) setHasFailed(true);
    });
    return () => {
      isGone = true;
      void task?.destroy();
    };
  }, [url]);

  return { pdf, hasFailed };
}

interface Rendered {
  pageNumber: number;
  /** Width of the page divided by its height. */
  ratio: number;
  /** All sizes are shares of the width or height of the page. */
  boxes: TextBox[];
}

interface PdfPageProps {
  url: string;
  pageNumber: number;
  mark: Mark | null;
  /** Shown when the value cannot be found on the page, as on a scan. */
  notFoundHint: string;
}

/** Draws one page. Only text and pictures are drawn: links and scripts in the file do nothing. */
export function PdfPage({ url, pageNumber, mark, notFoundHint }: PdfPageProps) {
  const { pdf, hasFailed } = usePdf(url);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [rendered, setRendered] = useState<Rendered | null>(null);
  const [failedPage, setFailedPage] = useState<number | null>(null);

  useEffect(() => {
    if (!pdf || !canvas.current) return;
    const target = canvas.current;
    let isGone = false;
    let render: RenderTask | undefined;
    async function draw(source: PDFDocumentProxy) {
      const { Util } = await import("pdfjs-dist");
      const page = await source.getPage(pageNumber);
      if (isGone) return;
      const natural = page.getViewport({ scale: 1 });
      const width = Math.min(target.clientWidth * window.devicePixelRatio * 1.25, LARGEST_WIDTH);
      const viewport = page.getViewport({ scale: width / natural.width });
      target.width = Math.floor(viewport.width);
      target.height = Math.floor(viewport.height);
      render = page.render({ canvas: target, viewport });
      await render.promise;
      const { items } = await page.getTextContent();
      if (isGone) return;
      const boxes = items.flatMap((item): TextBox[] => {
        if (!("str" in item)) return [];
        const [, , c, d, x, y] = Util.transform(natural.transform, item.transform) as number[];
        const height = Math.hypot(c, d);
        return [
          {
            text: item.str,
            x: x / natural.width,
            // The position is the line that letters stand on. Some, such as g, go below it.
            y: (y - height * 0.95) / natural.height,
            width: item.width / natural.width,
            height: (height * 1.2) / natural.height,
          },
        ];
      });
      setRendered({ pageNumber, ratio: natural.width / natural.height, boxes });
    }
    draw(pdf).catch((error: Error) => {
      if (!isGone && error.name !== "RenderingCancelledException") setFailedPage(pageNumber);
    });
    return () => {
      isGone = true;
      render?.cancel();
    };
  }, [pdf, pageNumber]);

  const isReady = rendered?.pageNumber === pageNumber;
  const box = isReady && mark ? findInPage(rendered.boxes, mark.quote, mark.text) : null;
  if (hasFailed || failedPage === pageNumber) {
    return (
      <Notice tone="warn">
        This page cannot be shown here. Use the Text view, or download the file.
      </Notice>
    );
  }
  return (
    <>
      {isReady && mark && !box && <p className="text-sm text-muted">{notFoundHint}</p>}
      {!isReady && <Loading>Loading the page</Loading>}
      <div
        className="relative border border-[#c3ccdd] bg-white shadow-float"
        style={{ aspectRatio: rendered?.ratio ?? 0.707 }}
      >
        <canvas
          ref={canvas}
          role="img"
          aria-label={`Page ${pageNumber} of the document`}
          className="block h-full w-full"
        />
        {box && <Highlight box={box} scrolls={!mark?.isAutomatic} />}
      </div>
    </>
  );
}

function Highlight({ box, scrolls }: { box: Box; scrolls: boolean }) {
  const mark = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (scrolls) mark.current?.scrollIntoView({ block: "nearest" });
  }, [box.x, box.y, scrolls]);
  const percent = (share: number) => `${share * 100}%`;
  return (
    <div
      ref={mark}
      data-testid="mark"
      className="pointer-events-none absolute scroll-m-24 rounded-[3px] bg-mark mix-blend-multiply outline-3 outline-mark"
      style={{
        left: percent(box.x),
        top: percent(box.y),
        width: percent(box.width),
        height: percent(box.height),
      }}
    />
  );
}
