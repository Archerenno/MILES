import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import StatusMessage, { useStatusMessage } from "./StatusMessage";

function TestScreen() {
  const { message, show, clear } = useStatusMessage();
  return (
    <>
      <button onClick={() => show("Added to inbox")}>Add</button>
      <button onClick={() => show("Couldn't save", "error")}>Fail</button>
      <button onClick={clear}>Clear</button>
      <StatusMessage message={message} />
    </>
  );
}

const region = () => screen.getByRole("status");

function setup() {
  const user = userEvent.setup();
  render(<TestScreen />);
  return { press: (name: string) => user.click(screen.getByRole("button", { name })) };
}

describe("StatusMessage", () => {
  it("keeps the same region mounted before, during and after a message", async () => {
    const { press } = setup();
    const initial = region();
    expect(initial).toBeEmptyDOMElement();

    await press("Add");
    expect(region()).toBe(initial);
    expect(initial).toHaveTextContent("Added to inbox");

    await press("Clear");
    expect(region()).toBe(initial);
    expect(initial).toBeEmptyDOMElement();
  });

  it("shows one message at a time, with its tone, info by default", async () => {
    const { press } = setup();

    await press("Add");
    expect(within(region()).getByText("Added to inbox")).toHaveAttribute("data-tone", "info");

    await press("Fail");
    expect(region()).toHaveTextContent(/^Couldn't save$/);
    expect(within(region()).getByText("Couldn't save")).toHaveAttribute("data-tone", "error");
  });

  it("replaces the node when the same text is shown again", async () => {
    const { press } = setup();
    await press("Add");
    const first = within(region()).getByText("Added to inbox");

    await press("Add");

    expect(within(region()).getByText("Added to inbox")).not.toBe(first);
    expect(first).not.toBeInTheDocument();
  });
});
