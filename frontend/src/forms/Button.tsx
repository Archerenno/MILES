import type { ComponentProps } from "react";

type ButtonProps = Omit<ComponentProps<"button">, "className"> & {
  /** "main" is the one main action of a screen or form. */
  variant?: "main" | "other";
  size?: "normal" | "small";
};

export function Button({
  variant = "other",
  size = "normal",
  type = "button",
  ...rest
}: ButtonProps) {
  return (
    <button {...rest} type={type} className="button" data-variant={variant} data-size={size} />
  );
}
