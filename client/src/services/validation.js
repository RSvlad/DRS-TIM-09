// Provera ulaza na klijentu. Pravila odgovaraju onima u engine/app/validation.py:
// server je izvor istine, ovde se samo ranije pokazuje poruka. Svaka funkcija vraća poruku greške ili null.

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const REQUIRED = "Polje je obavezno.";

export function text(value, { max = 255 } = {}) {
  const v = (value || "").trim();
  if (!v) return REQUIRED;
  if (v.length > max) return `Vrednost može imati najviše ${max} karaktera.`;
  return null;
}

export function email(value) {
  const v = (value || "").trim();
  if (!v) return REQUIRED;
  if (v.length > 255) return "Vrednost može imati najviše 255 karaktera.";
  if (!EMAIL_RE.test(v)) return "Imejl adresa nije ispravna.";
  return null;
}

/** Jacina lozinke: najmanje 8 karaktera, malo i veliko slovo i cifra (razmaci su deo lozinke). */
export function newPassword(value) {
  if (!value) return REQUIRED;
  if (value.length < 8) return "Lozinka mora imati najmanje 8 karaktera.";
  if (value.length > 128) return "Lozinka može imati najviše 128 karaktera.";
  if (!(/[a-z]/.test(value) && /[A-Z]/.test(value) && /\d/.test(value))) {
    return "Lozinka mora sadržati malo slovo, veliko slovo i cifru.";
  }
  return null;
}

/** Datum iz <input type="date"> (GGGG-MM-DD), ne u budućnosti. */
export function pastDate(value) {
  if (!value) return REQUIRED;
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value) || Number.isNaN(Date.parse(value))) {
    return "Datum mora biti u formatu GGGG-MM-DD.";
  }
  if (value > todayIso()) return "Datum ne može biti u budućnosti.";
  if (value < oldestBirthIso()) return `Datum ne može biti stariji od ${MAX_AGE_YEARS} godina.`;
  return null;
}

/** Vrednost iz liste opcija `[{value, label}]` (npr. GENDERS); poruka navodi oznake, ne interne vrednosti. */
export function oneOf(value, options) {
  if (!value) return REQUIRED;
  if (!options.some((o) => o.value === value)) {
    return `Izaberite jednu od ponuđenih vrednosti: ${options.map((o) => o.label).join(", ")}.`;
  }
  return null;
}

// Isto ogranicenje kao u engine-u (MAX_AGE_YEARS u engine/app/models/user.py).
export const MAX_AGE_YEARS = 120;

/** Najraniji dozvoljeni datum rođenja kao GGGG-MM-DD. */
export function oldestBirthIso() {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  const day = d.getMonth() === 1 && d.getDate() === 29 ? 28 : d.getDate();
  return `${d.getFullYear() - MAX_AGE_YEARS}-${pad(d.getMonth() + 1)}-${pad(day)}`;
}

/** Današnji datum (lokalno vreme) kao GGGG-MM-DD. */
export function todayIso() {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

/** Slika iz <input type="file">: dozvoljen format i veličina (iste granice kao u engine-u). */
export function imageFile(file, { types, maxMb }) {
  if (!file) return "Izaberite sliku.";
  if (!types.includes(file.type)) return "Dozvoljeni formati slike: JPEG, PNG, GIF i WebP.";
  if (file.size > maxMb * 1024 * 1024) return `Slika je prevelika. Najveće dozvoljeno je ${maxMb} MB.`;
  return null;
}

/** Decimalni broj iz teksta u opsegu; dozvoljen je i zarez (44,8). Vraća poruku greške ili null. */
export function numberInRange(value, { min, max }) {
  const raw = String(value ?? "").trim().replace(",", ".");
  if (!raw) return REQUIRED;
  if (!/^-?\d+(\.\d+)?$/.test(raw)) return "Vrednost mora biti broj.";
  const n = Number(raw);
  if (n < min) return `Vrednost ne može biti manja od ${min}.`;
  if (n > max) return `Vrednost ne može biti veća od ${max}.`;
  return null;
}

/** Ceo broj iz teksta u opsegu. */
export function integerInRange(value, { min, max }) {
  const raw = String(value ?? "").trim();
  if (!raw) return REQUIRED;
  if (!/^-?\d+$/.test(raw)) return "Vrednost mora biti ceo broj.";
  const n = Number(raw);
  if (n < min) return `Vrednost ne može biti manja od ${min}.`;
  if (n > max) return `Vrednost ne može biti veća od ${max}.`;
  return null;
}

/** Izbor iz liste (npr. vrste riba): najmanje `min`, najviše `max` stavki. */
export function selection(list, { min, max }) {
  if (list.length < min) return `Izaberite najmanje ${min}.`;
  if (list.length > max) return `Može se izabrati najviše ${max}.`;
  return null;
}

/** Tekst u broj; zarez je decimalni separator (44,8 -> 44.8). Koristi se tek posle `numberInRange`. */
export function parseNumber(value) {
  return Number(String(value).trim().replace(",", "."));
}
