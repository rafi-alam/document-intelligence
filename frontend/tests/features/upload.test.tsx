import { act } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import type { UploadResult } from "@/api/types";
import { uploadFile } from "@/api/upload";
import { UploadProvider, useUploads } from "@/features/upload/upload-context";

import { renderAppHook } from "../support/render";

vi.mock("@/api/upload", () => ({ uploadFile: vi.fn() }));

const ANSWER = {} as UploadResult;

interface Request {
  name: string;
  progress: (share: number) => void;
  answer: (result: UploadResult) => void;
  fail: (error: Error) => void;
}
let requests: Request[];

beforeEach(() => {
  requests = [];
  vi.mocked(uploadFile).mockImplementation(
    ({ name }, progress) =>
      new Promise((answer, fail) => requests.push({ name, progress, answer, fail })),
  );
});

function uploadThree() {
  const { result } = renderAppHook(useUploads, UploadProvider);
  act(() => result.current.add(["a", "b", "c"].map((name) => new File(["x"], name))));
  const states = () =>
    Object.fromEntries(result.current.items.map(({ file, state }) => [file.name, state]));
  return { result, states, sent: () => requests.map(({ name }) => name) };
}

it("sends two files at a time, and the next one when a place is free", async () => {
  const { states, sent } = uploadThree();
  expect(sent()).toEqual(["a", "b"]);
  expect(states().c).toEqual({ step: "waiting" });
  act(() => requests[1].progress(0.5));
  expect(states().b).toEqual({ step: "sending", share: 0.5 });
  await act(async () => requests[0].answer(ANSWER));
  expect(states()).toMatchObject({ a: { step: "answered" }, c: { step: "sending", share: 0 } });
});

it("keeps one failure apart from the other files, and sends it again", async () => {
  const { result, states, sent } = uploadThree();
  await act(async () => requests[0].fail(new Error("no connection")));
  expect(states()).toMatchObject({ a: { step: "failed" }, c: { step: "sending" } });
  await act(async () => requests[1].answer(ANSWER));
  act(() => result.current.retry(result.current.items.find(({ file }) => file.name === "a")!));
  expect(sent()).toEqual(["a", "b", "c", "a"]);
  expect(states().a).toEqual({ step: "sending", share: 0 });
});
