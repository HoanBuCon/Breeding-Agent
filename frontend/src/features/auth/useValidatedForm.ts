import { useState, type FocusEvent } from "react";

type Rules<V> = { [K in keyof V & string]?: (values: V) => string | null };

/**
 * Field rules for UI_DESIGN 5.4: check on blur and on submit, show the message under the field,
 * and focus the first invalid field. Fields are found by their `name` attribute.
 */
export function useValidatedForm<V>(rules: Rules<V>) {
  const [errors, setErrors] = useState<Partial<Record<keyof V & string, string>>>({});

  const setError = (field: keyof V & string, message: string | null) =>
    setErrors((current) => ({ ...current, [field]: message ?? undefined }));

  const check = (field: keyof V & string, values: V) => setError(field, rules[field]?.(values) ?? null);

  /**
   * The check on leaving a field. It skips a move to a link or button: the new message would push
   * the target away between mouse down and mouse up and the click would be lost. Submitting
   * checks every field anyway.
   */
  const checkOnBlur = (event: FocusEvent, field: keyof V & string, values: V) => {
    if (event.relatedTarget?.closest("a, button")) return;
    check(field, values);
  };

  /** While typing, a shown message goes away as soon as the value is fine; none appears early. */
  const recheck = (field: keyof V & string, values: V) => {
    if (errors[field]) check(field, values);
  };

  const validateAll = (values: V, form: HTMLFormElement): boolean => {
    const found: Partial<Record<keyof V & string, string>> = {};
    let first: (keyof V & string) | null = null;
    for (const field of Object.keys(rules) as (keyof V & string)[]) {
      const message = rules[field]?.(values) ?? null;
      if (message) {
        found[field] = message;
        first ??= field;
      }
    }
    setErrors(found);
    if (first) focusField(form, first);
    return first === null;
  };

  return { errors, checkOnBlur, recheck, validateAll };
}

export function focusField(form: HTMLFormElement, field: string) {
  const element = form.elements.namedItem(field);
  if (element instanceof HTMLElement) element.focus();
}
