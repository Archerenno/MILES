import { renderHook } from "@testing-library/react";
import { StrictMode } from "react";
import { describe, expect, it, vi } from "vitest";

import { ApiError } from "../api/client";
import { useWriteQueue } from "./useWriteQueue";

/** A write that settles when the test says so. */
function controlledWrite() {
  let succeed!: () => void;
  let fail!: (reason: unknown) => void;
  const promise = new Promise<void>((resolve, reject) => {
    succeed = resolve;
    fail = reject;
  });
  return { send: vi.fn(() => promise), succeed, fail };
}

/** Lets every settled promise run its continuations. */
const settle = () => new Promise((resolve) => setTimeout(resolve));

function renderQueue(strict = false) {
  const onEmpty = vi.fn<() => void>();
  const onFailure = vi.fn<(error: unknown) => void>();
  const view = renderHook(
    (listeners) => useWriteQueue(listeners),
    { initialProps: { onEmpty, onFailure }, wrapper: strict ? StrictMode : undefined },
  );
  return { ...view, enqueue: view.result.current, onEmpty, onFailure };
}

function threeWrites() {
  return [controlledWrite(), controlledWrite(), controlledWrite()] as const;
}

describe("useWriteQueue", () => {
  it("starts each write only after the one before it settles, in queued order", async () => {
    const [first, second, third] = threeWrites();
    const { enqueue } = renderQueue();

    [first, second, third].forEach((write) => enqueue(write.send));
    expect(first.send).toHaveBeenCalledOnce();

    third.succeed();
    second.succeed();
    await settle();
    expect(second.send).not.toHaveBeenCalled();
    expect(third.send).not.toHaveBeenCalled();

    first.succeed();
    await settle();
    expect(second.send).toHaveBeenCalledOnce();
    expect(third.send).toHaveBeenCalledOnce();
    expect(second.send.mock.invocationCallOrder[0]).toBeLessThan(
      third.send.mock.invocationCallOrder[0]!,
    );
  });

  it("says it is empty once, after the last write", async () => {
    const [first, second, third] = threeWrites();
    const { enqueue, onEmpty, onFailure } = renderQueue();
    [first, second, third].forEach((write) => enqueue(write.send));

    first.succeed();
    await settle();
    second.succeed();
    await settle();
    expect(onEmpty).not.toHaveBeenCalled();

    third.succeed();
    await settle();
    expect(onEmpty).toHaveBeenCalledOnce();
    expect(onFailure).not.toHaveBeenCalled();
  });

  it("sends and reports again after it has emptied", async () => {
    const [first, second] = threeWrites();
    const { enqueue, onEmpty } = renderQueue();
    enqueue(first.send);
    first.succeed();
    await settle();

    enqueue(second.send);
    expect(second.send).toHaveBeenCalledOnce();
    second.succeed();
    await settle();
    expect(onEmpty).toHaveBeenCalledTimes(2);
  });

  it("reports a failed write once, with its details, and drops the rest", async () => {
    const [first, second, third] = threeWrites();
    const errors = [{ loc: ["title"], msg: "Synthetic message.", type: "t" }];
    const failure = new ApiError(422, {
      detail: "Synthetic sentence.",
      code: "validation_failed",
      errors,
    });
    const { enqueue, onEmpty, onFailure } = renderQueue();
    [first, second, third].forEach((write) => enqueue(write.send));

    first.fail(failure);
    await settle();

    expect(onFailure).toHaveBeenCalledOnce();
    expect(onFailure.mock.calls[0]?.[0]).toBe(failure);
    expect(onFailure.mock.calls[0]?.[0]).toMatchObject({
      code: "validation_failed",
      detail: "Synthetic sentence.",
      errors,
    });
    expect(second.send).not.toHaveBeenCalled();
    expect(third.send).not.toHaveBeenCalled();
    expect(onEmpty).not.toHaveBeenCalled();

    // The dropped writes stay dropped when the owner carries on.
    const later = controlledWrite();
    enqueue(later.send);
    expect(later.send).toHaveBeenCalledOnce();
    later.succeed();
    await settle();
    expect(second.send).not.toHaveBeenCalled();
    expect(onEmpty).toHaveBeenCalledOnce();
  });

  it.each([
    [
      "rejects with another error",
      (failure: Error) => () => Promise.reject(failure),
    ],
    [
      "throws before returning a promise",
      (failure: Error) => (): Promise<unknown> => {
        throw failure;
      },
    ],
  ])("reports a write that %s and keeps working", async (_case, makeWrite) => {
    const failure = new TypeError("Failed to fetch");
    const { enqueue, onFailure } = renderQueue();

    enqueue(makeWrite(failure));
    await settle();
    expect(onFailure.mock.calls).toEqual([[failure]]);

    const later = controlledWrite();
    enqueue(later.send);
    expect(later.send).toHaveBeenCalledOnce();
  });

  it.each(["onEmpty", "onFailure"] as const)("sends a write queued inside %s", async (listener) => {
    const [first, second] = threeWrites();
    const view = renderQueue();
    view[listener].mockImplementationOnce(() => view.enqueue(second.send));
    view.enqueue(first.send);

    if (listener === "onEmpty") {
      first.succeed();
    } else {
      first.fail(new ApiError(500));
    }
    await settle();

    expect(second.send).toHaveBeenCalledOnce();
  });

  it("calls the listeners of the latest render, through the same enqueue", async () => {
    const [first] = threeWrites();
    const { enqueue, rerender, result, onEmpty, onFailure } = renderQueue();
    enqueue(first.send);
    const newer = vi.fn<() => void>();

    rerender({ onEmpty: newer, onFailure });
    expect(result.current).toBe(enqueue);
    first.succeed();
    await settle();

    expect(newer).toHaveBeenCalledOnce();
    expect(onEmpty).not.toHaveBeenCalled();
  });

  it("still reports after StrictMode has run the effects twice", async () => {
    const [first] = threeWrites();
    const { enqueue, onEmpty } = renderQueue(true);

    enqueue(first.send);
    first.succeed();
    await settle();

    expect(onEmpty).toHaveBeenCalledOnce();
  });

  it("sends what was queued after an unmount, and calls no listener", async () => {
    const [first, second] = threeWrites();
    const { enqueue, unmount, onEmpty, onFailure } = renderQueue();
    enqueue(first.send);
    enqueue(second.send);

    unmount();
    first.succeed();
    await settle();
    expect(second.send).toHaveBeenCalledOnce();
    second.succeed();
    await settle();

    expect(onEmpty).not.toHaveBeenCalled();
    expect(onFailure).not.toHaveBeenCalled();
  });

  // Vitest fails the run on an unhandled rejection.
  it("handles a write that fails after an unmount, and drops the rest", async () => {
    const [first, second] = threeWrites();
    const { enqueue, unmount, onEmpty, onFailure } = renderQueue();
    enqueue(first.send);
    enqueue(second.send);

    unmount();
    first.fail(new ApiError(500));
    await settle();

    expect(second.send).not.toHaveBeenCalled();
    expect(onEmpty).not.toHaveBeenCalled();
    expect(onFailure).not.toHaveBeenCalled();
  });
});
