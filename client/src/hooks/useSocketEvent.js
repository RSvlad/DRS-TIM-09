import { useEffect, useRef } from "react";
import { subscribe } from "../services/socket";

/** Pretplata na WebSocket dogadjaj dok je komponenta na ekranu: useSocketEvent("novi_ulov", (data) => ...). */
export function useSocketEvent(event, handler) {
  const handlerRef = useRef(handler);
  useEffect(() => {
    handlerRef.current = handler;
  });
  useEffect(() => subscribe(event, (...args) => handlerRef.current(...args)), [event]);
}
