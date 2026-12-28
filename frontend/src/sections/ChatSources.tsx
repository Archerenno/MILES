import { useLayoutEffect, useRef, useState } from "react";

/** The most of the list that shows while it is closed. */
const PREVIEW_LENGTH = 48;

/** The first words of `list` and an ellipsis, or null when all of it can show. */
function preview(list: string): string | null {
  if (list.length <= PREVIEW_LENGTH) {
    return null;
  }
  const space = list.lastIndexOf(" ", PREVIEW_LENGTH);
  return `${list.slice(0, space > 0 ? space : PREVIEW_LENGTH).replace(/,$/, "")}…`;
}

/** What a reply was drawn from: one line, with a long list closed until it is asked for. */
export default function ChatSources({ headings }: { headings: string[] }) {
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const list = headings.join(", ");
  const short = preview(list);

  // The newest reply's list would otherwise open below what's in view.
  useLayoutEffect(() => {
    if (open) {
      button.current?.scrollIntoView?.({ block: "nearest" });
    }
  }, [open]);

  if (short === null) {
    return <p className="message-note">from: {list}</p>;
  }
  return (
    <button
      ref={button}
      type="button"
      className="message-sources"
      data-open={open}
      onClick={() => setOpen(!open)}
    >
      <span className="message-sources-list">from: {open ? list : short}</span>
      <span className="message-sources-toggle">{open ? "less" : "more"}</span>
    </button>
  );
}
