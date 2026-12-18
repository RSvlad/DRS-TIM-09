import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import api from "../../services/api";
import { useAuth } from "../../hooks/useAuth";
import { useToast } from "../../hooks/useToast";
import { RATING_VALUES } from "../../services/locations";

/**
 * Ocenjivanje lokacije (#21): zvezdice 1-5 za prijavljenog korisnika koji nije autor, uz brisanje ocene.
 * `onSummaryChange(locationId, {average_rating, rating_count})` javlja stranici novi prosek da ga prikaze u zaglavlju;
 * id lokacije ide uz prosek da zakasneli odgovor stare lokacije ne dodje do prikaza nove.
 */
export default function LocationRating({ location, onSummaryChange }) {
  const { user } = useAuth();
  const toast = useToast();
  const url = `/locations/${location.id}/rating`;
  const isOwner = Boolean(user) && user.id === location.author.id;
  const canRate = Boolean(user) && !isOwner;
  const userId = user ? user.id : null;

  const [mine, setMine] = useState(null); // moja ocena, null = nisam ocenio
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const urlRef = useRef(url); // zahtev koji se zavrsi posle prelaska na drugu lokaciju se ignorise
  urlRef.current = url;
  const summaryRef = useRef(onSummaryChange);
  summaryRef.current = onSummaryChange;
  const changes = useRef(0); // broj ocenjivanja i brisanja: zakasneli pocetni GET ne sme da prepise novu ocenu

  // Moja ocena se cita posebno: detalj lokacije je javan, pa je ne sadrzi. Odgovor nosi i svez prosek.
  useEffect(() => {
    setMine(null);
    setError(null);
    setBusy(false);
    if (!canRate) return undefined;
    let cancelled = false;
    const startedAt = changes.current;
    api.get(url)
      .then(({ data }) => {
        if (cancelled || changes.current !== startedAt) return;
        setMine(data.my_rating ?? null);
        summaryRef.current?.(location.id, data);
      })
      .catch((err) => { if (!cancelled && err.status !== 401) setError(err.message); });
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [url, canRate, userId]);

  const save = async (value) => {
    if (busy || value === mine) return;
    changes.current += 1;
    setBusy(true);
    setError(null);
    try {
      const { data } = await api.put(url, { value });
      if (urlRef.current !== url) return;
      setMine(data.my_rating);
      onSummaryChange?.(location.id, data);
      toast.success("Ocena je sacuvana.");
    } catch (err) {
      if (urlRef.current === url && err.status !== 401) setError(err.message);
    } finally {
      if (urlRef.current === url) setBusy(false);
    }
  };

  const remove = async () => {
    if (busy) return;
    changes.current += 1;
    setBusy(true);
    setError(null);
    let removed = false;
    try {
      await api.delete(url);
      removed = true;
    } catch (err) {
      if (err.status === 404) removed = true; // ocena je vec obrisana, samo se osvezava prikaz
      else if (urlRef.current === url && err.status !== 401) setError(err.message);
    }
    if (removed && urlRef.current === url) {
      setMine(null);
      toast.success("Ocena je uklonjena.");
      try {
        const { data } = await api.get(url); // brisanje ne vraca telo, pa se prosek cita ponovo
        if (urlRef.current === url) onSummaryChange?.(location.id, data);
      } catch {
        // Brisanje je uspelo; samo prosek u zaglavlju nije osvezen, sto nije greska brisanja.
        if (urlRef.current === url) setError("Ocena je uklonjena, ali prosek nije osvezen. Osvezite stranicu.");
      }
    }
    if (urlRef.current === url) setBusy(false);
  };
  return (
    <section className="card" aria-labelledby="rating-title">
      <h2 id="rating-title">Ocena</h2>
      {!user && (
        <p>
          <Link to="/login">Prijavite se</Link> da biste ocenili ovu lokaciju.
        </p>
      )}
      {isOwner && <p className="field-hint">Ne mozete da ocenite sopstvenu lokaciju.</p>}
      {canRate && (
        <>
          <div className="rating-stars" role="group" aria-label="Vasa ocena">
            {RATING_VALUES.map((value) => (
              <button
                key={value}
                type="button"
                className={`rating-star${mine !== null && value <= mine ? " rating-star-on" : ""}`}
                aria-label={`Oceni ${value} od 5`}
                aria-pressed={mine === value}
                disabled={busy}
                onClick={() => save(value)}
              >
                {"\u2605"}
              </button>
            ))}
          </div>
          <p className="field-hint">{mine === null ? "Niste ocenili ovu lokaciju." : `Vasa ocena: ${mine} od 5`}</p>
          {mine !== null && (
            <button type="button" className="button-secondary button-small" disabled={busy} onClick={remove}>
              Ukloni ocenu
            </button>
          )}
          {error && <p className="form-error" role="alert">{error}</p>}
        </>
      )}
    </section>
  );
}