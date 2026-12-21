/**
 * Polje forme sa labelom, pomocnim tekstom i porukom greske (povezani preko aria-describedby).
 *
 *   <FormField name="email" label="Imejl" error={errors.email}>
 *     {(props) => <input {...props} type="email" value={form.email} onChange={onChange} />}
 *   </FormField>
 */
export default function FormField({ name, label, error, hint, children }) {
  const describedBy = [hint && `${name}-hint`, error && `${name}-error`].filter(Boolean).join(" ") || undefined;
  return (
    <div className="field">
      <label htmlFor={name}>{label}</label>
      {children({ id: name, name, "aria-invalid": Boolean(error), "aria-describedby": describedBy })}
      {hint && <p className="field-hint" id={`${name}-hint`}>{hint}</p>}
      {error && <p className="field-error" id={`${name}-error`}>{error}</p>}
    </div>
  );
}
