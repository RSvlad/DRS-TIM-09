import { io } from "socket.io-client";
import { WS_ENABLED, WS_URL } from "./config";

// Jedna deljena konekcija za celu aplikaciju. Otvara se nakon prijave, zatvara pri odjavi.
const socket = io(WS_URL, { autoConnect: false });

export function connectSocket(token) {
  if (!WS_ENABLED) return;
  socket.auth = { token };
  if (socket.connected) socket.disconnect();
  socket.connect();
}

export function disconnectSocket() {
  socket.disconnect();
}

/** Pretplata na dogadjaj; vraca funkciju za odjavu pretplate. */
export function subscribe(event, handler) {
  socket.on(event, handler);
  return () => socket.off(event, handler);
}

export default socket;
