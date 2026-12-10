import { useCallback, useEffect, useRef, useState } from "react";
import api from "../services/api";
import AuthorRequest from "../components/AuthorRequest";
import FormField from "../components/FormField";
import { useAuth } from "../hooks/useAuth";
import { useToast } from "../hooks/useToast";
import { GENDERS, IMAGE_TYPES, MAX_IMAGE_MB, ROLES, ROLE_LABELS, assetUrl } from "../services/config";
import * as check from "../services/validation";

const PROFILE_FIELDS = ["first_name", "last_name", "email", "birth_date", "gender", "country", "street", "street_number"];
const EMPTY_PASSWORDS = { current_password: "", new_password: "", new_password_confirm: "" };

const VALIDATORS = {
  first_name: (v) => check.text(v, { max: 100 }),
  last_name: (v) => check.text(v, { max: 100 }),
  email: check.email,
  birth_date: check.pastDate,
  gender: (v) => check.oneOf(v, GENDERS),
  country: (v) => check.text(v, { max: 100 }),
  street: (v) => check.text(v, { max: 150 }),
  street_number: (v) => check.text(v, { max: 20 }),
};

function formFromUser(user) {
  return Object.fromEntries(PROFILE_FIELDS.map((name) => [name, user[name] ?? ""]));
}

/** Lozinka se menja samo ako je bilo koje polje lozinke popunjeno; tada su sva tri obavezna. */
function validateForm(form, passwords) {
  const errors = {};
  for (const [name, validate] of Object.entries(VALIDATORS)) {
    const message = validate(form[name]);
    if (message) errors[name] = message;
  }
  if (passwords.current_password || passwords.new_password || passwords.new_password_confirm) {
    if (!passwords.current_password) errors.current_password = "Unesite trenutnu lozinku.";
    const message = check.newPassword(passwords.new_password);
    if (message) errors.new_password = message;
    else if (passwords.new_password !== passwords.new_password_confirm) {
      errors.new_password_confirm = "Lozinke se ne poklapaju.";
    }
  }
  return errors;
}

/** Podaci koji se prikazuju u zaglavlju i cuvaju uz sesiju (kao `public_user` u engine-u). */
function publicPart(user) {
  const { id, first_name, last_name, email, role, image_url } = user;
  return { id, first_name, last_name, email, role, image_url };
}

function formatDate(iso) {
  return iso ? new Date(iso).toLocaleDateString("sr-Latn-RS") : "";
}

function focusFirst(errors) {
  const first = Object.keys(errors)[0];
  if (first) document.getElementById(first)?.focus();
}

function ProfileImage({ user, onChange }) {
  const toast = useToast();
  const inputRef = useRef(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const src = assetUrl(user.image_url);
  const initials = `${user.first_name[0] || ""}${user.last_name[0] || ""}`.toUpperCase();

  const handleFile = async (event) => {
    const file = event.target.files[0];
    event.target.value = ""; // ista slika moze ponovo da se izabere posle greske
    if (!file) return;

    const message = check.imageFile(file, { types: IMAGE_TYPES, maxMb: MAX_IMAGE_MB });
    setError(message);
    if (message) return;

    const body = new FormData();
    body.append("file", file);
    setBusy(true);
    try {
      const { data } = await api.put("/users/me/image", body);
      onChange(data.user);
      toast.success("Slika profila je sacuvana.");
    } catch (err) {
      setError(err.details?.file || err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleRemove = async () => {
    setError(null);
    setBusy(true);
    try {
      const { data } = await api.delete("/users/me/image");
      onChange(data.user);
      toast.success("Slika profila je uklonjena.");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="profile-image">
      {src ? (
        <img className="avatar avatar-large" src={src} alt="Slika profila" />
      ) : (
        <div className="avatar avatar-large avatar-initials" aria-hidden="true">{initials}</div>
      )}
      <div className="profile-image-actions">
        <input
          ref={inputRef}
          id="profile-image"
          type="file"
          accept={IMAGE_TYPES.join(",")}
          onChange={handleFile}
          hidden
          aria-describedby="profile-image-hint"
        />
        <button type="button" onClick={() => inputRef.current.click()} disabled={busy}>
          {busy ? "Cuvanje..." : src ? "Promeni sliku" : "Dodaj sliku"}
        </button>
        {src && (
          <button type="button" className="button-secondary" onClick={handleRemove} disabled={busy}>
            Ukloni sliku
          </button>
        )}
        <p className="field-hint" id="profile-image-hint">JPEG, PNG, GIF ili WebP, najvise {MAX_IMAGE_MB} MB.</p>
        {error && <p className="field-error" role="alert">{error}</p>}
      </div>
    </div>
  );
}

export default function ProfilePage() {
  const { updateUser } = useAuth();
  const toast = useToast();
  const [profile, setProfile] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [form, setForm] = useState(null);
  const [passwords, setPasswords] = useState(EMPTY_PASSWORDS);
  const [fieldErrors, setFieldErrors] = useState({});
  const [formError, setFormError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  const applyProfile = useCallback((user) => {
    setProfile(user);
    updateUser(publicPart(user));
  }, [updateUser]);

  const load = useCallback(async () => {
    setLoadError(null);
    try {
      const { data } = await api.get("/users/me");
      applyProfile(data.user);
      setForm(formFromUser(data.user));
    } catch (err) {
      if (err.status !== 401) setLoadError(err.message); // 401: sesija je istekla, korisnik ide na prijavu
    }
  }, [applyProfile]);

  useEffect(() => {
    load();
  }, [load]);

  if (loadError) {
    return (
      <section>
        <h1>Profil</h1>
        <p className="form-error" role="alert">{loadError}</p>
        <button type="button" onClick={load}>Pokusaj ponovo</button>
      </section>
    );
  }
  if (!profile || !form) {
    return <section><h1>Profil</h1><p>Ucitavanje...</p></section>;
  }

  const handleChange = (event) => {
    const { name, value } = event.target;
    setForm((current) => ({ ...current, [name]: value }));
    setFieldErrors((current) => ({ ...current, [name]: undefined }));
  };

  const handlePasswordChange = (event) => {
    const { name, value } = event.target;
    setPasswords((current) => ({ ...current, [name]: value }));
    setFieldErrors((current) => ({ ...current, [name]: undefined }));
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setFormError(null);

    const errors = validateForm(form, passwords);
    setFieldErrors(errors);
    if (Object.keys(errors).length > 0) {
      focusFirst(errors);
      return;
    }

    const body = Object.fromEntries(
      PROFILE_FIELDS.map((name) => [name, typeof form[name] === "string" ? form[name].trim() : form[name]])
    );
    if (passwords.new_password) {
      body.current_password = passwords.current_password;
      body.new_password = passwords.new_password;
    }

    setSubmitting(true);
    try {
      const { data } = await api.put("/users/me", body);
      applyProfile(data.user);
      setForm(formFromUser(data.user));
      setPasswords(EMPTY_PASSWORDS);
      toast.success(body.new_password ? "Profil i lozinka su sacuvani." : "Profil je sacuvan.");
    } catch (err) {
      if (err.details) {
        setFieldErrors(err.details); // 422 i 409 (zauzet imejl): poruke po polju
        focusFirst(err.details);
      } else {
        setFormError(err.message);
      }
    } finally {
      setSubmitting(false);
    }
  };

  const bind = { onChange: handleChange };
  const bindPassword = { onChange: handlePasswordChange };

  return (
    <section className="profile">
      <h1>Profil</h1>

      <div className="card profile-summary">
        <ProfileImage user={profile} onChange={applyProfile} />
        <div>
          <p className="profile-name">{profile.first_name} {profile.last_name}</p>
          <p className="profile-meta">
            {ROLE_LABELS[profile.role] || profile.role} · clan od {formatDate(profile.created_at)}
          </p>
        </div>
      </div>

      {profile.role === ROLES.RIBOLOVAC && <AuthorRequest onRoleChanged={load} />}

      <form className="card" onSubmit={handleSubmit} noValidate>
        <h2>Licni podaci</h2>
        {formError && <p className="form-error" role="alert">{formError}</p>}

        <div className="field-row">
          <FormField name="first_name" label="Ime" error={fieldErrors.first_name}>
            {(props) => <input {...props} {...bind} type="text" autoComplete="given-name" value={form.first_name} />}
          </FormField>
          <FormField name="last_name" label="Prezime" error={fieldErrors.last_name}>
            {(props) => <input {...props} {...bind} type="text" autoComplete="family-name" value={form.last_name} />}
          </FormField>
        </div>

        <FormField name="email" label="Imejl" error={fieldErrors.email}>
          {(props) => <input {...props} {...bind} type="email" autoComplete="email" value={form.email} />}
        </FormField>

        <div className="field-row">
          <FormField name="birth_date" label="Datum rodjenja" error={fieldErrors.birth_date}>
            {(props) => (
              <input {...props} {...bind} type="date" autoComplete="bday" min={check.oldestBirthIso()} max={check.todayIso()} value={form.birth_date} />
            )}
          </FormField>
          <FormField name="gender" label="Pol" error={fieldErrors.gender}>
            {(props) => (
              <select {...props} {...bind} value={form.gender}>
                <option value="">Izaberite</option>
                {GENDERS.map((g) => <option key={g.value} value={g.value}>{g.label}</option>)}
              </select>
            )}
          </FormField>
        </div>

        <FormField name="country" label="Drzava" error={fieldErrors.country}>
          {(props) => <input {...props} {...bind} type="text" autoComplete="country-name" value={form.country} />}
        </FormField>

        <div className="field-row field-row-street">
          <FormField name="street" label="Ulica" error={fieldErrors.street}>
            {(props) => <input {...props} {...bind} type="text" autoComplete="address-line1" value={form.street} />}
          </FormField>
          <FormField name="street_number" label="Broj" error={fieldErrors.street_number}>
            {(props) => <input {...props} {...bind} type="text" value={form.street_number} />}
          </FormField>
        </div>

        <fieldset className="profile-password">
          <legend>Promena lozinke (opciono)</legend>
          <FormField name="current_password" label="Trenutna lozinka" error={fieldErrors.current_password}>
            {(props) => (
              <input {...props} {...bindPassword} type="password" autoComplete="current-password" value={passwords.current_password} />
            )}
          </FormField>
          <div className="field-row">
            <FormField
              name="new_password"
              label="Nova lozinka"
              error={fieldErrors.new_password}
              hint="Najmanje 8 karaktera, malo i veliko slovo i cifra."
            >
              {(props) => (
                <input {...props} {...bindPassword} type="password" autoComplete="new-password" value={passwords.new_password} />
              )}
            </FormField>
            <FormField name="new_password_confirm" label="Ponovite novu lozinku" error={fieldErrors.new_password_confirm}>
              {(props) => (
                <input {...props} {...bindPassword} type="password" autoComplete="new-password" value={passwords.new_password_confirm} />
              )}
            </FormField>
          </div>
        </fieldset>

        <button type="submit" disabled={submitting}>{submitting ? "Cuvanje..." : "Sacuvaj izmene"}</button>
      </form>
    </section>
  );
}
