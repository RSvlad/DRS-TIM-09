import { io } from "socket.io-client";
import { WS_ENABLED, WS_URL } from "./config";

// Jedna deljena konekcija za celu aplikaciju. Otvara se nakon prijave, zatvara pri odjavi.
// Server proverava token pri povezivanju (engine/app/realtime.py) i zatvara konekciju kad token istekne ili posle odjave.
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

export function isSocketConnected() {
  return socket.connected;
}

/** Prati stanje konekcije: handler(true) pri povezivanju, handler(false) pri prekidu. Vraca funkciju za odjavu. */
export function onConnectionChange(handler) {
  const connected = () => handler(true);
  const disconnected = () => handler(false);
  socket.on("connect", connected);
  socket.on("disconnect", disconnected);
  socket.on("connect_error", disconnected);
  return () => {
    socket.off("connect", connected);
    socket.off("disconnect", disconnected);
    socket.off("connect_error", disconnected);
  };
}

/** Pretplata na dogadjaj; vraca funkciju za odjavu pretplate. */
export function subscribe(event, handler) {
  socket.on(event, handler);
  return () => socket.off(event, handler);
}

export default socket;
