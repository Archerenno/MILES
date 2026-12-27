import {
  type ComponentProps,
  type ReactNode,
  useEffect,
  useId,
  useImperativeHandle,
  useRef,
} from "react";

interface FieldProps {
  label: string;
  /** Shown under the control, tied to it and announced. */
  error?: string;
}

/** Set by the parts themselves, so a caller can't pass them. */
type OwnAttributes =
  | "value"
  | "checked"
  | "onChange"
  | "type"
  | "id"
  | "className"
  | "aria-invalid"
  | "aria-describedby";

type NativeProps<Tag extends "input" | "textarea" | "select"> = Omit<
  ComponentProps<Tag>,
  OwnAttributes
>;

interface ControlAttributes {
  id: string;
  "aria-invalid": true | undefined;
  "aria-describedby": string;
}

interface FieldLayoutProps extends FieldProps {
  className: string;
  controlFirst?: boolean;
  children: (attributes: ControlAttributes) => ReactNode;
}

function Field({ label, error, className, controlFirst = false, children }: FieldLayoutProps) {
  const id = useId();
  const errorId = useId();

  const labelLine = (
    <label className="field-label" htmlFor={id}>
      {label}
    </label>
  );
  const control = children({
    id,
    "aria-invalid": error ? true : undefined,
    "aria-describedby": errorId,
  });

  return (
    <div className={className}>
      {controlFirst ? control : labelLine}
      {controlFirst ? labelLine : control}
      {/* Stays mounted, because a live region added together with its text often isn't read. */}
      <div id={errorId} className="field-error" aria-live="polite">
        {error}
      </div>
    </div>
  );
}

type TextFieldProps = FieldProps &
  NativeProps<"input"> & { value: string; onChange: (value: string) => void };

export function TextField({ label, error, value, onChange, ...rest }: TextFieldProps) {
  return (
    <Field label={label} error={error} className="field-box">
      {(attributes) => (
        // Names are private, so the browser doesn't keep them in its form history.
        <input
          autoComplete="off"
          {...rest}
          {...attributes}
          type="text"
          className="field-control"
          value={value}
          onChange={(event) => onChange(event.target.value)}
        />
      )}
    </Field>
  );
}

type TextAreaProps = FieldProps &
  NativeProps<"textarea"> & { value: string; onChange: (value: string) => void };

export function TextArea({ label, error, value, onChange, ...rest }: TextAreaProps) {
  return (
    <Field label={label} error={error} className="field-box">
      {(attributes) => (
        <textarea
          autoComplete="off"
          rows={3}
          {...rest}
          {...attributes}
          className="field-control"
          value={value}
          onChange={(event) => onChange(event.target.value)}
        />
      )}
    </Field>
  );
}

type NumberFieldProps = FieldProps &
  NativeProps<"input"> & {
    value: number | null;
    /** Gets `null` when the field is empty or doesn't hold a number. */
    onChange: (value: number | null) => void;
  };

export function NumberField({ label, error, value, onChange, ref, ...rest }: NumberFieldProps) {
  const control = useRef<HTMLInputElement>(null);
  // The caller's ref gets the control too.
  useImperativeHandle(ref, () => control.current as HTMLInputElement, []);

  // The browser steps a focused number field on wheel, which would change it unnoticed.
  // React's onWheel is passive, so it can't prevent that.
  useEffect(() => {
    const input = control.current;
    if (!input) return;
    const keepValue = (event: WheelEvent) => {
      if (document.activeElement === input) event.preventDefault();
    };
    input.addEventListener("wheel", keepValue, { passive: false });
    return () => input.removeEventListener("wheel", keepValue);
  }, []);

  return (
    <Field label={label} error={error} className="field-box">
      {(attributes) => (
        <input
          autoComplete="off"
          {...rest}
          {...attributes}
          ref={control}
          type="number"
          className="field-control"
          value={value ?? ""}
          onChange={(event) => {
            const number = event.target.valueAsNumber;
            onChange(Number.isNaN(number) ? null : number);
          }}
        />
      )}
    </Field>
  );
}

type DateFieldProps = FieldProps &
  NativeProps<"input"> & {
    /** `YYYY-MM-DD`, or empty. */
    value: string;
    /** Gets `""` when the field is empty or the date is only half typed. */
    onChange: (value: string) => void;
  };

/** The browser's date input. Its value stays a string: a `Date` could move it by a day. */
export function DateField({ label, error, value, onChange, ...rest }: DateFieldProps) {
  return (
    <Field label={label} error={error} className="field-box">
      {(attributes) => (
        <input
          autoComplete="off"
          {...rest}
          {...attributes}
          type="date"
          className="field-control"
          value={value}
          onChange={(event) => onChange(event.target.value)}
        />
      )}
    </Field>
  );
}

type SelectFieldProps = FieldProps &
  Omit<NativeProps<"select">, "children" | "multiple"> & {
    value: string;
    options: readonly { value: string; label: string }[];
    onChange: (value: string) => void;
  };

export function SelectField({
  label,
  error,
  value,
  options,
  onChange,
  ...rest
}: SelectFieldProps) {
  return (
    <Field label={label} error={error} className="field-box">
      {(attributes) => (
        <div className="field-select">
          <select
            {...rest}
            {...attributes}
            className="field-control"
            value={value}
            onChange={(event) => onChange(event.target.value)}
          >
            {options.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>
      )}
    </Field>
  );
}

type CheckboxProps = FieldProps &
  NativeProps<"input"> & { checked: boolean; onChange: (checked: boolean) => void };

export function Checkbox({ label, error, checked, onChange, ...rest }: CheckboxProps) {
  return (
    <Field label={label} error={error} className="field-box checkbox" controlFirst>
      {(attributes) => (
        <input
          {...rest}
          {...attributes}
          type="checkbox"
          className="checkbox-control"
          checked={checked}
          onChange={(event) => onChange(event.target.checked)}
        />
      )}
    </Field>
  );
}
