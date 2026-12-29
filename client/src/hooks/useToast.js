import { useContext } from "react";
import { ToastContext } from "../context/ToastContext";

/** const toast = useToast(); toast.success("Sačuvano."); toast.error(err.message); */
export function useToast() {
  const toast = useContext(ToastContext);
  if (!toast) throw new Error("useToast mora biti unutar ToastProvider-a.");
  return toast;
}
