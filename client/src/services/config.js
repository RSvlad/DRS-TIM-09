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
