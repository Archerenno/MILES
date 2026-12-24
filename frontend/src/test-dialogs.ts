// jsdom has no modal dialog. This stands in for what the browser does with one: it moves focus
// in, closes on Esc, gives focus back and fires `close`. Tab trapping isn't imitated.
export function standInForModalDialogs() {
  const openers = new WeakMap<HTMLDialogElement, Element | null>();
  const onEscape = (event: KeyboardEvent) => {
    const dialog = document.querySelector("dialog[open]");
    if (event.key === "Escape" && dialog instanceof HTMLDialogElement) {
      dialog.close();
    }
  };
  HTMLDialogElement.prototype.showModal = function () {
    openers.set(this, document.activeElement);
    this.setAttribute("open", "");
    this.querySelector<HTMLElement>("input, button")?.focus();
  };
  HTMLDialogElement.prototype.close = function () {
    if (!this.open) {
      return;
    }
    this.removeAttribute("open");
    (openers.get(this) as HTMLElement | null)?.focus();
    this.dispatchEvent(new Event("close"));
  };
  // Capture: the dialog stops keys from bubbling to the page.
  document.addEventListener("keydown", onEscape, true);
  return () => {
    document.removeEventListener("keydown", onEscape, true);
    Reflect.deleteProperty(HTMLDialogElement.prototype, "showModal");
    Reflect.deleteProperty(HTMLDialogElement.prototype, "close");
  };
}
