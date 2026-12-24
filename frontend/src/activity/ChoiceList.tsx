import { useEffect, useId, useRef } from "react";

import type { Choice } from "./keys";

interface ChoiceListProps<T extends string> {
  label: string;
  options: readonly Choice<T>[];
  /** The chosen option's value, or null for none. The parent owns it. */
  value: T | null;
  onChange: (value: T) => void;
}

/**
 * A labelled group of numbered options, built on native radios. Digits work
 * only where a parent attaches `digitHandler`.
 */
export function ChoiceList<T extends string>({
  label,
  options,
  value,
  onChange,
}: ChoiceListProps<T>) {
  const id = useId();
  const group = useRef<HTMLDivElement>(null);
  const chosen = options.find((option) => option.value === value);

  // Arrow keys continue from a choice made by digit. Focus outside the group stays put.
  useEffect(() => {
    if (group.current?.contains(document.activeElement)) {
      group.current.querySelector<HTMLInputElement>("input:checked")?.focus();
    }
  }, [value]);

  return (
    <div ref={group} className="choice-list" role="radiogroup" aria-labelledby={`${id}-label`}>
      <p className="choice-list-label" id={`${id}-label`}>
        {label}
      </p>
      <div className="choice-list-options">
        {options.map((option, index) => (
          <label key={option.value} className="choice">
            <input
              className="choice-input"
              type="radio"
              name={id}
              value={option.value}
              checked={option.value === value}
              onChange={() => onChange(option.value)}
              aria-label={`${index + 1} ${option.label}`}
            />
            <span className="choice-face">
              <span className="choice-key" aria-hidden="true">
                {index + 1}
              </span>
              {option.label}
            </span>
          </label>
        ))}
      </div>
      {/* Stays mounted, so that a screen reader hears a choice made from outside the group. */}
      <p className="choice-list-status" role="status">
        {chosen && `Chosen: ${chosen.label}`}
      </p>
    </div>
  );
}
