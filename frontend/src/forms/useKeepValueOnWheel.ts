import { type RefObject, useEffect } from "react";

/**
 * Stops the wheel changing a number input while it has focus.
 *
 * The browser steps a focused number field on wheel, which would change it unnoticed.
 * React's onWheel is passive, so it can't prevent that.
 */
export function useKeepValueOnWheel(control: RefObject<HTMLInputElement | null>) {
  useEffect(() => {
    const input = control.current;
    if (!input) return;
    const keepValue = (event: WheelEvent) => {
      if (document.activeElement === input) event.preventDefault();
    };
    input.addEventListener("wheel", keepValue, { passive: false });
    return () => input.removeEventListener("wheel", keepValue);
  }, [control]);
}
