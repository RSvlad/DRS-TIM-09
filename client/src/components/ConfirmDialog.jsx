import { useEffect, useRef } from "react";

/**
 * Dijalog za potvrdu opasne akcije (npr. brisanje). Dok `busy` traje, ne moze da se zatvori.
 *
 *   <ConfirmDialog open={open} title="Brisanje lokacije" confirmLabel="Obrisi" busyLabel="Brisanje..."
 *     busy={busy} error={error} onCancel={...} onConfirm={...}>
 *     <p>Da li ste sigurni?</p>
 *   </ConfirmDialog>
 */
export default function ConfirmDialog({
  open, title, confirmLabel, busyLabel, busy = false, error = null, onCancel, onConfirm, children,
}) {
  const dialogRef = useRef(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  // Esc zatvara <dialog> sam; ovde se samo stanje uskladjuje (i ne zatvara se dok akcija traje).
  const handleCancel = (event) => {
    event.preventDefault();
    if (!busy) onCancel();
  };

  // Browser ponekad zatvori <dialog> mimo `cancel` dogadjaja (npr. drugi Esc u Chrome-u bez korisnicke aktivacije
  // se ne moze otkazati). Bez ovoga `open` ostaje true, a dijalog zatvoren, pa ga efekat vise ne bi otvorio.
  const handleClose = () => {
    if (!open) return; // zatvorio ga je roditelj
    const dialog = dialogRef.current;
    if (busy) {
      if (!dialog.open) dialog.showModal(); // akcija traje: ostaje otvoren da se vidi ishod (npr. greska)
    } else {
      onCancel();
    }
  };

  return (
    <dialog
      ref={dialogRef}
      className="dialog"
      aria-labelledby="confirm-title"
      onCancel={handleCancel}
      onClose={handleClose}
    >
      {open && (
        <>
          <h2 id="confirm-title">{title}</h2>
          {children}
          {error && <p className="form-error" role="alert">{error}</p>}
          <div className="dialog-actions">
            <button type="button" className="button-secondary" onClick={onCancel} disabled={busy} autoFocus>
              Otkazi
            </button>
            <button type="button" className="button-danger" onClick={onConfirm} disabled={busy}>
              {busy ? busyLabel : confirmLabel}
            </button>
          </div>
        </>
      )}
    </dialog>
  );
}
