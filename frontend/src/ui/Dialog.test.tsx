import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { type ReactNode, StrictMode, useRef, useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { standInForModalDialogs } from "../test-dialogs";
import { Dialog } from "./Dialog";

let restore: () => void;

beforeEach(() => {
  restore = standInForModalDialogs();
});

afterEach(() => {
  // Unmounted first: closing a dialog needs the stand-in.
  cleanup();
  restore();
});

/** A button that opens a confirmation, as a later screen will. */
function Confirmation({ onClosed = () => {} }: { onClosed?: () => void }) {
  const [open, setOpen] = useState(false);
  const cancel = useRef<HTMLButtonElement>(null);
  const close = () => {
    onClosed();
    setOpen(false);
  };
  return (
    <>
      <button onClick={() => setOpen(true)}>Delete list</button>
      {open && (
        <Dialog title="Delete this list?" initialFocus={cancel} onClose={close}>
          <button onClick={() => setOpen(false)}>Delete</button>
          <button ref={cancel} onClick={() => setOpen(false)}>
            Cancel
          </button>
        </Dialog>
      )}
    </>
  );
}

async function open(ui: ReactNode) {
  const user = userEvent.setup();
  render(ui);
  await user.tab();
  const opener = screen.getByRole("button", { name: "Delete list" });
  expect(opener).toHaveFocus();
  await user.keyboard("{Enter}");
  return { user, opener };
}

const button = (name: string) => screen.getByRole("button", { name });

/** A dialog that is open from the start. */
async function show(children: ReactNode) {
  const user = userEvent.setup();
  render(
    <>
      <button>Before</button>
      <Dialog title="Triage" onClose={() => {}}>
        {children}
      </Dialog>
      <button>After</button>
    </>,
  );
  return user;
}

describe("Dialog", () => {
  it("opens as a modal named by its heading, on the control the caller chose", async () => {
    const showModal = vi.spyOn(HTMLDialogElement.prototype, "showModal");
    await open(<Confirmation />);

    expect(screen.getByRole("dialog", { name: "Delete this list?" })).toHaveAttribute("open");
    expect(screen.getByRole("heading", { level: 2, name: "Delete this list?" })).toBeVisible();
    expect(showModal).toHaveBeenCalled();
    expect(button("Cancel")).toHaveFocus();
  });

  it("opens on the first control when the caller chooses none", async () => {
    await show(
      <>
        <button>First</button>
        <button>Second</button>
      </>,
    );

    expect(button("First")).toHaveFocus();
  });

  it("doesn't press a button with the Enter that opened it, but does with the next", async () => {
    const { user } = await open(<Confirmation />);
    const cancel = button("Cancel");

    for (let repeat = 0; repeat < 3; repeat++) {
      // What the browser does with an Enter nobody took: it presses the button.
      if (fireEvent.keyDown(cancel, { key: "Enter", code: "Enter", repeat: true })) {
        fireEvent.click(cancel);
      }
    }
    expect(screen.getByRole("dialog")).toBeInTheDocument();

    await user.keyboard("{Enter}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("closes on Esc, once, and returns focus", async () => {
    const onClosed = vi.fn();
    const { user, opener } = await open(<Confirmation onClosed={onClosed} />);

    await user.keyboard("{Escape}");

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(onClosed).toHaveBeenCalledTimes(1);
    expect(opener).toHaveFocus();
  });

  it("returns focus when the caller stops rendering it, without calling onClose", async () => {
    const onClosed = vi.fn();
    const close = vi.spyOn(HTMLDialogElement.prototype, "close");
    let attached: boolean | undefined;
    close.mockImplementationOnce(function (this: HTMLDialogElement) {
      // The browser gives focus back only if the dialog is still in the page.
      attached = this.isConnected;
      close.mockRestore();
      this.close();
    });
    const { user, opener } = await open(<Confirmation onClosed={onClosed} />);

    await user.keyboard("{Enter}");

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(attached).toBe(true);
    expect(onClosed).not.toHaveBeenCalled();
    expect(opener).toHaveFocus();
  });

  it("stays open under StrictMode, also when the close event arrives late", async () => {
    // As in a browser: `close` is queued, so StrictMode's own close is heard after reopening.
    HTMLDialogElement.prototype.close = function () {
      if (!this.open) return;
      this.removeAttribute("open");
      setTimeout(() => this.dispatchEvent(new Event("close")));
    };
    const onClose = vi.fn();
    render(
      <StrictMode>
        <Dialog title="Triage" onClose={onClose}>
          <button>Keep</button>
        </Dialog>
      </StrictMode>,
    );

    await new Promise((resolve) => setTimeout(resolve, 10));

    expect(onClose).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog")).toHaveAttribute("open");
  });

  it("calls the latest onClose", async () => {
    const first = vi.fn();
    const second = vi.fn();
    const user = userEvent.setup();
    const dialog = (onClose: () => void) => (
      <Dialog title="Triage" onClose={onClose}>
        <button>Keep</button>
      </Dialog>
    );
    const { rerender } = render(dialog(first));
    rerender(dialog(second));

    await user.keyboard("{Escape}");

    expect(first).not.toHaveBeenCalled();
    expect(second).toHaveBeenCalledTimes(1);
  });

  it("keeps Tab and Shift+Tab inside", async () => {
    const user = await show(
      <>
        <button disabled>Not yet</button>
        <input aria-label="Name" />
        <button>Save</button>
        <button>Cancel</button>
        <span hidden>
          <button>Hidden</button>
        </span>
        <button tabIndex={-1}>Skipped</button>
      </>,
    );
    const name = screen.getByRole("textbox", { name: "Name" });
    name.focus();

    for (const next of [button("Save"), button("Cancel"), name, button("Save")]) {
      await user.tab();
      expect(next).toHaveFocus();
    }
    for (const next of [name, button("Cancel"), button("Save")]) {
      await user.tab({ shift: true });
      expect(next).toHaveFocus();
    }
  });

  it("keeps Tab inside when the dialog itself has focus", async () => {
    const user = await show(
      <>
        <button>Save</button>
        <button>Cancel</button>
      </>,
    );
    const dialog = screen.getByRole("dialog");
    // A browser focuses the dialog on a click on its text. jsdom needs a tabindex for that.
    dialog.tabIndex = -1;

    dialog.focus();
    await user.tab({ shift: true });
    expect(button("Cancel")).toHaveFocus();

    dialog.focus();
    await user.tab();
    expect(button("Save")).toHaveFocus();
  });

  it("wraps to the chosen radio of a group, which is its one stop", async () => {
    const radios = ["Today", "Later", "Never"].map((label) => (
      <label key={label}>
        <input type="radio" name="when" defaultChecked={label === "Later"} />
        {label}
      </label>
    ));
    const user = await show(
      <>
        {radios}
        <button>Save</button>
      </>,
    );
    const chosen = screen.getByRole("radio", { name: "Later" });
    expect(chosen).toHaveFocus();

    button("Save").focus();
    await user.tab();
    expect(chosen).toHaveFocus();
  });

  it("leaves Tab on the first and last control to the browser, which may move inside it", async () => {
    await show(
      <>
        <input type="date" aria-label="From" />
        <input type="date" aria-label="Until" />
      </>,
    );

    // True: not prevented, so a date input's own parts stay reachable.
    expect(fireEvent.keyDown(screen.getByLabelText("From"), { key: "Tab", shiftKey: true })).toBe(
      true,
    );
    expect(fireEvent.keyDown(screen.getByLabelText("Until"), { key: "Tab" })).toBe(true);
  });

  it("holds Tab when it has nothing to focus", async () => {
    const user = await show(<p>Working</p>);
    screen.getByRole("dialog").tabIndex = -1;
    screen.getByRole("dialog").focus();

    await user.tab();

    expect(screen.getByRole("dialog")).toHaveFocus();
  });

  it("keeps plain keys from the page, and lets chords through", async () => {
    const heard: string[] = [];
    const listen = (event: KeyboardEvent) => heard.push(event.key);
    window.addEventListener("keydown", listen);
    const user = await show(<button>Save</button>);

    await user.keyboard("n1{Control>}k{/Control}{Alt>}h{/Alt}{Meta>}j{/Meta}");

    window.removeEventListener("keydown", listen);
    expect(heard).toEqual(["Control", "k", "Alt", "h", "Meta", "j"]);
  });
});
