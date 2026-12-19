import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import api from "../services/api";
import LocationCard from "../components/locations/LocationCard";

const PER_PAGE = 12;

/** Moje omiljene lokacije (#22): najskorije dodata prva, sa paginacijom; strana je u adresi (?page=2). */
export default function FavoritesPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const parsed = Number.parseInt(searchParams.get("page"), 10);
  const page = Number.isInteger(parsed) && parsed > 0 ? parsed : 1;

  const [data, setData] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [loading, setLoading] = useState(false);
  const requestId = useRef(0);
  const [reloads, setReloads] = useState(0);

  const load = useCallback(async () => {
    const id = ++requestId.current; // odgovor starijeg zahteva ne prepisuje noviji
    setLoading(true);
    setLoadError(null);
    try {
      const { data: body } = await api.get("/locations/favorites", { params: { page, per_page: PER_PAGE } });
      if (id !== requestId.current) return;
      // Strana je prazna (uklonjena je poslednja omiljena na njoj ili je adresa upisana rucno): idi na poslednju.
      if (body.items.length === 0 && page > 1 && body.pages > 0) {
        setSearchParams(body.pages > 1 ? { page: String(body.pages) } : {}, { replace: true });
        return;
      }
      setData(body);
    } catch (err) {
      if (id !== requestId.current) return;
      if (err.status !== 401) setLoadError(err.message);
    } finally {
      if (id === requestId.current) setLoading(false);
    }
  }, [page, setSearchParams]);

  // `reloads` ponovo pokrece ucitavanje najnovijim `load` (sa trenutnom stranom), a ne onim iz trenutka klika.
  useEffect(() => {
    load();
  }, [load, reloads]);

  // Odlazak sa stranice ponistava zahtev u toku: zakasneli odgovor ne sme da menja adresu (`setSearchParams`).
  useEffect(() => () => { requestId.current += 1; }, []);

  // Ukloni se samo kad je lokacija prestala da bude omiljena; promena broja se vidi odmah.
  const handleFavoriteChange = (locationId, body) => {
    if (!body.is_favorite) {
      setReloads((n) => n + 1); // kartica nestaje, a naredne omiljene se pomeraju na ovu stranu
      return;
    }
    setData((current) => current && {
      ...current,
      items: current.items.map((item) =>
        item.id === locationId ? { ...item, favorites_count: body.favorites_count } : item),
    });
  };

  const goToPage = (target) => setSearchParams(target > 1 ? { page: String(target) } : {});

  return (
    <section>
      <div className="page-header">
        <h1>Omiljene lokacije</h1>
      </div>

      {loadError && (
        <div>
          <p className="form-error" role="alert">{loadError}</p>
          <button type="button" onClick={load}>Pokusaj ponovo</button>
        </div>
      )}

      {!loadError && !data && <p>Ucitavanje...</p>}

      {!loadError && data && (
        <>
          {data.total === 0 ? (
            <p>
              Nemate omiljenih lokacija. <Link to="/locations">Pregledajte lokacije</Link> i oznacite srcem one koje
              vam se svidjaju.
            </p>
          ) : (
            <p className="admin-count" aria-live="polite">Ukupno omiljenih: {data.total}</p>
          )}

          {data.items.length > 0 && (
            <div className="location-grid" aria-busy={loading}>
              {data.items.map((location) => (
                <LocationCard
                  key={location.id}
                  location={location}
                  isFavorite
                  onFavoriteChange={handleFavoriteChange}
                />
              ))}
            </div>
          )}

          {data.pages > 1 && (
            <nav className="pagination" aria-label="Strane">
              <button
                type="button"
                className="button-secondary"
                onClick={() => goToPage(page - 1)}
                disabled={page <= 1 || loading}
              >
                Prethodna
              </button>
              <span>Strana {page} od {data.pages}</span>
              <button
                type="button"
                className="button-secondary"
                onClick={() => goToPage(page + 1)}
                disabled={page >= data.pages || loading}
              >
                Sledeca
              </button>
            </nav>
          )}
        </>
      )}
    </section>
  );
}
