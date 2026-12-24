import { StrictMode } from "react";
import { flushSync } from "react-dom";
import { createRoot } from "react-dom/client";

import "../../fonts";
import "../../styles.css";
import { FormsPreview } from "./FormsPreview";

const root = document.getElementById("root");
if (!root) {
  throw new Error("Missing #root element");
}

flushSync(() =>
  createRoot(root).render(
    <StrictMode>
      <FormsPreview />
    </StrictMode>,
  ),
);

// For screenshots of the focus outline: ?focus=text-field focuses the first control in the element
// with that id. Not a hash, because the browser clears the focus when it scrolls to one.
const focus = new URLSearchParams(window.location.search).get("focus");
if (focus) {
  document
    .getElementById(focus)
    ?.querySelector<HTMLElement>("input, select, textarea, button")
    ?.focus();
}
