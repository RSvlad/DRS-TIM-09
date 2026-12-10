import { useEffect, useRef, useState } from "react";
import { isSocketConnected, onConnectionChange, subscribe } from "../services/socket";

/** Pretplata na WebSocket dogadjaj dok je komponenta na ekranu: useSocketEvent("novi_ulov", (data) => ...). */
export function useSocketEvent(event, handler) {
  const handlerRef = useRef(handler);
  useEffect(() => {
    handlerRef.current = handler;
  });
  useEffect(() => subscribe(event, (...args) => handlerRef.current(...args)), [event]);
}

/** Da li je WebSocket trenutno povezan (za prikaz "uzivo" stanja). */
export function useSocketConnected() {
  const [connected, setConnected] = useState(isSocketConnected);
  useEffect(() => {
    setConnected(isSocketConnected());
    return onConnectionChange(setConnected);
  }, []);
  return connected;
}
