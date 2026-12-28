"use client";

import { useEffect, useRef, useState, type RefObject } from "react";

/** In which directions a box holds more than it shows. */
export interface Overflow {
  left: boolean;
  right: boolean;
  down: boolean;
}

const NONE: Overflow = { left: false, right: false, down: false };

export function useOverflow<Box extends HTMLElement>(): [RefObject<Box | null>, Overflow] {
  const box = useRef<Box>(null);
  const [overflow, setOverflow] = useState(NONE);

  useEffect(() => {
    const target = box.current;
    if (!target) return;
    function measure() {
      if (!target) return;
      const { scrollLeft, scrollTop, scrollWidth, scrollHeight, clientWidth, clientHeight } =
        target;
      // Browsers round these sizes, so one pixel says nothing.
      const next = {
        left: scrollLeft > 1,
        right: scrollWidth - clientWidth - scrollLeft > 1,
        down: scrollHeight - clientHeight - scrollTop > 1,
      };
      setOverflow((now) =>
        now.left === next.left && now.right === next.right && now.down === next.down ? now : next,
      );
    }
    const observer = new ResizeObserver(measure);
    observer.observe(target);
    for (const child of target.children) observer.observe(child);
    target.addEventListener("scroll", measure, { passive: true });
    return () => {
      observer.disconnect();
      target.removeEventListener("scroll", measure);
    };
  }, []);

  return [box, overflow];
}
