import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import api from "../services/api";
import { useAuth } from "../hooks/useAuth";
import { useToast } from "../hooks/useToast";
import * as check from "../services/validation";

const GENDERS = [
  { value: "muski", label: "Muski" },
  { value: "zenski", label: "Zenski" },
  { value: "drugo", label: "Drugo" },
];

const EMPTY_FORM = {
  first_name: "",
  last_name: "",
  email: "",
  password: "",
  birth_date: "",
  gender: "",
  country: "",
  street: "",
  street_number: "",
};

const VALIDATORS = {
  first_name: (v) => check.text(v, { max: 100 }),
  last_name: (v) => check.text(v, { max: 100 }),
  email: check.email,
  password: check.newPassword,
  birth_date: check.pastDate,
  gender: (v) => check.oneOf(v, GENDERS.map((g) => g.value)),
  country: (v) => check.text(v, { max: 100 }),
  street: (v) => check.text(v, { max: 150 }),
  street_number: (v) => check.text(v, { max: 20 }),
};

function validateForm(form) {
  const errors = {};
  for (const [name, validate] of Object.entries(VALIDATORS)) {
    const message = validate(form[name]);
    if (message) errors[name] = message;
  }
  return errors;
}

function Field({ name, label, error, hint, children }) {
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

export default function RegisterPage() {
  const { isAuthenticated } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const [form, setForm] = useState(EMPTY_FORM);
  const [fieldErrors, setFieldErrors] = useState({});
  const [formError, setFormError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  if (isAuthenticated) return <Navigate to="/" replace />;

  const handleChange = (event) => {
    const { name, value } = event.target;
    setForm((current) => ({ ...current, [name]: value }));
    setFieldErrors((current) => ({ ...current, [name]: undefined }));
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setFormError(null);

    const errors = validateForm(form);
    setFieldErrors(errors);
    if (Object.keys(errors).length > 0) {
      const first = Object.keys(errors)[0];
      document.getElementById(first)?.focus();
      return;
    }

    setSubmitting(true);
    try {
      await api.post("/auth/register", {
        ...form,
        first_name: form.first_name.trim(),
        last_name: form.last_name.trim(),
        email: form.email.trim(),
        country: form.country.trim(),
        street: form.street.trim(),
        street_number: form.street_number.trim(),
      });
      toast.success("Nalog je napravljen. Prijavite se.");
      navigate("/login", { replace: true });
    } catch (err) {
      if (err.details) {
        setFieldErrors(err.details); // 422 i 409 (zauzet imejl): poruke po polju
        const first = Object.keys(err.details)[0];
        document.getElementById(first)?.focus();
      } else {
        setFormError(err.message);
      }
      setSubmitting(false);
    }
  };

  const bind = { onChange: handleChange };

  return (
    <section className="auth-card auth-card-wide">
      <h1>Registracija</h1>
      <form onSubmit={handleSubmit} noValidate>
        {formError && <p className="form-error" role="alert">{formError}</p>}

        <div className="field-row">
          <Field name="first_name" label="Ime" error={fieldErrors.first_name}>
            {(props) => <input {...props} {...bind} type="text" autoComplete="given-name" autoFocus value={form.first_name} />}
          </Field>
          <Field name="last_name" label="Prezime" error={fieldErrors.last_name}>
            {(props) => <input {...props} {...bind} type="text" autoComplete="family-name" value={form.last_name} />}
          </Field>
        </div>

        <Field name="email" label="Imejl" error={fieldErrors.email}>
          {(props) => <input {...props} {...bind} type="email" autoComplete="email" value={form.email} />}
        </Field>

        <Field
          name="password"
          label="Lozinka"
          error={fieldErrors.password}
          hint="Najmanje 8 karaktera, malo i veliko slovo i cifra."
        >
          {(props) => <input {...props} {...bind} type="password" autoComplete="new-password" value={form.password} />}
        </Field>

        <div className="field-row">
          <Field name="birth_date" label="Datum rodjenja" error={fieldErrors.birth_date}>
            {(props) => (
              <input {...props} {...bind} type="date" autoComplete="bday" min={check.oldestBirthIso()} max={check.todayIso()} value={form.birth_date} />
            )}
          </Field>
          <Field name="gender" label="Pol" error={fieldErrors.gender}>
            {(props) => (
              <select {...props} {...bind} value={form.gender}>
                <option value="">Izaberite</option>
                {GENDERS.map((g) => <option key={g.value} value={g.value}>{g.label}</option>)}
              </select>
            )}
          </Field>
        </div>

        <Field name="country" label="Drzava" error={fieldErrors.country}>
          {(props) => <input {...props} {...bind} type="text" autoComplete="country-name" value={form.country} />}
        </Field>

        <div className="field-row field-row-street">
          <Field name="street" label="Ulica" error={fieldErrors.street}>
            {(props) => <input {...props} {...bind} type="text" autoComplete="address-line1" value={form.street} />}
          </Field>
          <Field name="street_number" label="Broj" error={fieldErrors.street_number}>
            {(props) => <input {...props} {...bind} type="text" value={form.street_number} />}
          </Field>
        </div>

        <button type="submit" disabled={submitting}>{submitting ? "Registracija..." : "Registruj se"}</button>
      </form>
      <p className="auth-alt">Vec imate nalog? <Link to="/login">Prijavite se</Link></p>
    </section>
  );
}
