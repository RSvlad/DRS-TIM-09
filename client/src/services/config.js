export const API_URL = import.meta.env.VITE_API_URL || "http://localhost:5000";
export const WS_URL = import.meta.env.VITE_WS_URL || API_URL;
// Socket.IO na engine-u (engine/app/realtime.py). VITE_WS_ENABLED=false iskljucuje WebSocket (npr. za otklanjanje gresaka).
export const WS_ENABLED = import.meta.env.VITE_WS_ENABLED !== "false";

// Uloge su iste kao u engine-u (engine/app/models/user.py).
export const ROLES = {
  RIBOLOVAC: "ribolovac",
  AUTOR: "autor",
  ADMINISTRATOR: "administrator",
};

export const ROLE_LABELS = {
  [ROLES.RIBOLOVAC]: "Ribolovac",
  [ROLES.AUTOR]: "Autor",
  [ROLES.ADMINISTRATOR]: "Administrator",
};

// Status zahteva za ulogu autora, kao RoleRequestStatus u engine-u (engine/app/models/role_request.py).
export const ROLE_REQUEST_STATUS = {
  PENDING: "pending",
  APPROVED: "approved",
  REJECTED: "rejected",
};

// Pol, kao GENDERS u engine-u (engine/app/models/user.py).
export const GENDERS = [
  { value: "muski", label: "Muski" },
  { value: "zenski", label: "Zenski" },
];

// Slike: isti formati i podrazumevana granica kao u engine-u (MAX_IMAGE_MB). Server je izvor istine i vraca 413.
export const IMAGE_TYPES = ["image/jpeg", "image/png", "image/gif", "image/webp"];
export const MAX_IMAGE_MB = Number(import.meta.env.VITE_MAX_IMAGE_MB) || 5;

/** Engine vraca putanje slika (`/uploads/<id>`); <img> treba punu adresu engine-a. */
export function assetUrl(path) {
  return path ? `${API_URL}${path}` : null;
}

// Lokacije: iste vrednosti kao u engine-u (engine/app/models/location.py). Server je izvor istine i proverava ih opet.
export const WATER_TYPES = [
  { value: "reka", label: "Reka" },
  { value: "jezero", label: "Jezero" },
  { value: "kanal", label: "Kanal" },
  { value: "akumulacija", label: "Akumulacija" },
  { value: "bara", label: "Bara" },
  { value: "sljuncara", label: "Sljuncara" },
  { value: "more", label: "More" },
];

export const SEASONS = [
  { value: "prolece", label: "Prolece" },
  { value: "leto", label: "Leto" },
  { value: "jesen", label: "Jesen" },
  { value: "zima", label: "Zima" },
  { value: "cela_godina", label: "Cela godina" },
];

export const TIMES_OF_DAY = [
  { value: "jutro", label: "Jutro" },
  { value: "dan", label: "Dan" },
  { value: "vece", label: "Vece" },
  { value: "noc", label: "Noc" },
  { value: "ceo_dan", label: "Ceo dan" },
];

export const DIFFICULTIES = [
  { value: "pocetnik", label: "Pocetnik" },
  { value: "srednji", label: "Srednji" },
  { value: "napredni", label: "Napredni" },
];

// Oznake lokacije (boolean polja u engine-u).
export const LOCATION_TAGS = [
  { key: "is_night_fishing", label: "Nocni ribolov" },
  { key: "is_free", label: "Besplatno" },
  { key: "kid_friendly", label: "Pogodno za decu" },
  { key: "permit_required", label: "Potrebna dozvola" },
];

// Ogranicenja polja forme, kao LOCATION_SCHEMA u engine/app/modules/locations/routes.py.
export const LOCATION_LIMITS = {
  name: 150,
  text: 2000, // oprema i tehnika
  durationHours: { min: 1, max: 72 },
  anglers: { min: 1, max: 20 },
  species: { min: 1, max: 10 },
};

// Komentari (#23), kao COMMENT_SCHEMA u engine/app/modules/locations/comment_routes.py.
export const COMMENT_LIMITS = {
  title: 150,
  text: 2000,
};
