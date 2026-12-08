export const API_URL = import.meta.env.VITE_API_URL || "http://localhost:5000";
export const WS_URL = import.meta.env.VITE_WS_URL || API_URL;
// Engine jos nema Socket.IO server (#17/#30): dok ga nema, klijent se ne povezuje (bez 404 gresaka u konzoli).
export const WS_ENABLED = import.meta.env.VITE_WS_ENABLED === "true";

// Uloge su iste kao u engine-u (engine/app/models/user.py).
export const ROLES = {
  RIBOLOVAC: "ribolovac",
  AUTOR: "autor",
  ADMINISTRATOR: "administrator",
};
