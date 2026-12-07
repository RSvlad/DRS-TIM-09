import { useState } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";
import api from "../services/api";
import { useAuth } from "../hooks/useAuth";

/** Stranica na koju se korisnik vraca nakon prijave: ona koju je trazio, inace pocetna. */
function destinationFrom(location) {
  const from = location.state && location.state.from;
  if (!from || from.pathname === "/login") return "/";
  return `${from.pathname}${from.search || ""}${from.hash || ""}`;
}

export default function LoginPage() {
  const { isAuthenticated, login } = useAuth();
  const location = useLocation();
  const [form, setForm] = useState({ email: "", password: "" });
  const [fieldErrors, setFieldErrors] = useState({});
  const [formError, setFormError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  // Vec prijavljen (ili tek prijavljen): AuthContext je postavio sesiju, pa se ide na odrediste.
  if (isAuthenticated) return <Navigate to={destinationFrom(location)} replace />;

  const handleChange = (event) => {
    const { name, value } = event.target;
    setForm((current) => ({ ...current, [name]: value }));
    setFieldErrors((current) => ({ ...current, [name]: undefined }));
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setFormError(null);

    const errors = {};
    if (!form.email.trim()) errors.email = "Unesite imejl adresu.";
    if (!form.password) errors.password = "Unesite lozinku.";
    setFieldErrors(errors);
    if (Object.keys(errors).length > 0) return;

    setSubmitting(true);
    try {
      const { data } = await api.post("/auth/login", { email: form.email, password: form.password });
      login(data.token, data.user);
    } catch (err) {
      if (err.details) setFieldErrors(err.details); // 422: poruke po polju
      else setFormError(err.message);
      setForm((current) => ({ ...current, password: "" }));
      setSubmitting(false);
    }
  };

  return (
    <section className="auth-card">
      <h1>Prijava</h1>
      <form onSubmit={handleSubmit} noValidate>
        {formError && <p className="form-error" role="alert">{formError}</p>}

        <div className="field">
          <label htmlFor="email">Imejl</label>
          <input
            id="email"
            name="email"
            type="email"
            autoComplete="email"
            autoFocus
            value={form.email}
            onChange={handleChange}
            aria-invalid={Boolean(fieldErrors.email)}
            aria-describedby={fieldErrors.email ? "email-error" : undefined}
          />
          {fieldErrors.email && <p className="field-error" id="email-error">{fieldErrors.email}</p>}
        </div>

        <div className="field">
          <label htmlFor="password">Lozinka</label>
          <input
            id="password"
            name="password"
            type="password"
            autoComplete="current-password"
            value={form.password}
            onChange={handleChange}
            aria-invalid={Boolean(fieldErrors.password)}
            aria-describedby={fieldErrors.password ? "password-error" : undefined}
          />
          {fieldErrors.password && <p className="field-error" id="password-error">{fieldErrors.password}</p>}
        </div>

        <button type="submit" disabled={submitting}>{submitting ? "Prijava..." : "Prijavi se"}</button>
      </form>
      <p className="auth-alt">Nemate nalog? <Link to="/register">Registrujte se</Link></p>
    </section>
  );
}
