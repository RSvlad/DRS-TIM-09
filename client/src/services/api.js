import axios from "axios";
import { API_URL } from "./config";
import { clearSession, getToken } from "./tokenStore";

const api = axios.create({ baseURL: API_URL, timeout: 15000 });

// AuthContext se registruje ovde da bi istekla sesija odjavila korisnika.
let onUnauthorized = () => {};
export function setUnauthorizedHandler(handler) {
  onUnauthorized = handler;
}

api.interceptors.request.use((config) => {
  const token = getToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

/**
 * Greske engine-a stizu kao {"error": {"code", "message", "details"}}.
 * Svaka greska iz api-ja je ApiError: poruka je uvek spremna za prikaz korisniku.
 */
export class ApiError extends Error {
  constructor({ status = 0, code = "unknown", message, details = null }) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details; // {polje: poruka} za greske validacije, inace null
  }
}

/** Uz `responseType: "blob"` (npr. preuzimanje PDF-a) i greska stize kao Blob; JSON greske se cita iz njega. */
async function readBlobError(data) {
  if (!(data instanceof Blob) || !data.type.includes("json")) return data;
  try {
    return JSON.parse(await data.text());
  } catch {
    return null;
  }
}

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    if (!error.response) {
      const timedOut = error.code === "ECONNABORTED";
      return Promise.reject(
        new ApiError({
          code: timedOut ? "timeout" : "network_error",
          message: timedOut
            ? "Server predugo odgovara. Pokusajte ponovo."
            : "Server nije dostupan. Proverite vezu i pokusajte ponovo.",
        })
      );
    }
    const { status } = error.response;
    const data = await readBlobError(error.response.data);
    const body = data && data.error ? data.error : {};
    // 401 uz poslat token = sesija je istekla. 401 bez tokena (npr. pogresna lozinka pri prijavi) je obicna greska.
    // Zahtev sa `skipSessionExpired` (odjava) sam obradjuje 401, pa nema poruke o isteklom sesiji.
    if (status === 401 && error.config.headers.Authorization && !error.config.skipSessionExpired) {
      clearSession();
      onUnauthorized();
    }
    return Promise.reject(
      new ApiError({
        status,
        code: body.code || "http_error",
        message: body.message || "Doslo je do greske. Pokusajte ponovo.",
        details: body.details || null,
      })
    );
  }
);

export default api;
