export const API_URL = import.meta.env.VITE_API_URL || "http://localhost:5000";
export const WS_URL = import.meta.env.VITE_WS_URL || API_URL;

// Uloge su iste kao u engine-u (engine/app/models/user.py).
export const ROLES = {
  RIBOLOVAC: "ribolovac",
  AUTOR: "autor",
  ADMINISTRATOR: "administrator",
};
