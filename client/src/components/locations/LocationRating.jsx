import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api from "../../services/api";
import { useAuth } from "../../hooks/useAuth";
import { useToast } from "../../hooks/useToast";
import { RATING_VALUES } from "../../services/locations";

/**
 * Ocenjivanje lokacije (#21): zvezdice 1-5 za prijavljenog korisnika koji nije autor, uz brisanje ocene.
 * `onSummaryChange({average_rating, rating_count})` javlja stranici novi prosek da ga prikaze u zaglavlju.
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

  // Moja ocena se cita posebno: detalj lokacije je javan, pa je ne sadrzi.
  useEffect(() => {
    setMine(null);
    setError(null);
    if (!canRate) return undefined;
    let cancelled = false;
    api.get(url)
      .then(({ data }) => { if (!cancelled) setMine(data.my_rating ?? null); })
      .catch((err) => { if (!cancelled && err.status !== 401) setError(err.message); });
    return () => { cancelled = true; };
  }, [url, canRate, userId]);

  const save = async (value) => {
    if (busy || value === mine) return;
    setBusy(true);
    setError(null);
    try {
      const { data } = await api.put(url, { value });
      setMine(data.my_rating);
      onSummaryChange?.(data);
      toast.success("Ocena je sacuvana.");
    } catch (err) {
      if (err.status !== 401) setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      try {
        await api.delete(url);
      } catch (err) {
        if (err.status !== 404) throw err; // 404: ocena je vec obrisana, samo se osvezava prikaz
      }
      setMine(null);
      const { data } = await api.get(url); // brisanje ne vraca telo, pa se prosek cita ponovo
      onSummaryChange?.(data);
      toast.success("Ocena je uklonjena.");
    } catch (err) {
      if (err.status !== 401) setError(err.message);
    } finally {
      setBusy(false);
    }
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