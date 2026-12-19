import { useEffect, useRef, useState } from "react";
import api from "../../services/api";
import { useAuth } from "../../hooks/useAuth";
import { useToast } from "../../hooks/useToast";

/**
 * Srce za omiljene lokacije (#22). Stanje (`isFavorite`) i broj (`count`) dolaze od roditelja; ovde se samo salje
 * PUT/DELETE, a novo stanje se javlja kroz `onChange(locationId, {is_favorite, favorites_count})`.
 * `isFavorite` null znaci da se stanje jos ucitava: dugme je onemoguceno.
 * Neprijavljen korisnik vidi samo broj (omiljene se dodaju samo uz prijavu).
 */
export default function FavoriteButton({ locationId, isFavorite, count, onChange }) {
  const { user } = useAuth();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  const total = count ?? 0;
  const people = `omiljena kod ${total} korisnika`;

  if (!user) {
    if (count == null) return null;
    return (
      <span className="favorite-static" title={people}>
        <span aria-hidden="true">{"\u2661"}</span> {total}
        <span className="visually-hidden"> ({people})</span>
      </span>
    );
  }

  const toggle = async () => {
    if (busy || isFavorite === null) return;
    const url = `/locations/${locationId}/favorite`;
    setBusy(true);
    try {
      let body;
      if (isFavorite) {
        await api.delete(url);
        try {
          ({ data: body } = await api.get(url)); // brisanje ne vraca telo, pa se broj cita ponovo
        } catch {
          body = { is_favorite: false, favorites_count: Math.max(0, total - 1) }; // uklonjeno je, samo broj nije svez
        }
      } else {
        ({ data: body } = await api.put(url));
      }
      onChange?.(locationId, body);
    } catch (err) {
      if (err.status === 404) toast.info("Lokacija vise ne postoji.");
      else if (err.status !== 401) toast.error(err.message);
    } finally {
      if (mounted.current) setBusy(false);
    }
  };

  const action = isFavorite ? "Ukloni iz omiljenih" : "Dodaj u omiljene";
  return (
    <button
      type="button"
      className={`button-secondary button-small favorite-button${isFavorite ? " favorite-on" : ""}`}
      aria-pressed={Boolean(isFavorite)}
      aria-label={`${action} (${people})`}
      disabled={busy || isFavorite === null}
      onClick={toggle}
    >
      <span aria-hidden="true">{isFavorite ? "\u2665" : "\u2661"}</span>{" "}
      <span aria-hidden="true">{total}</span>
    </button>
  );
}
