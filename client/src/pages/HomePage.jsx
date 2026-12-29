import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import api from "../services/api";
import { useAuth } from "../hooks/useAuth";
import { useFavoriteIds } from "../hooks/useFavoriteIds";
import LocationCard from "../components/locations/LocationCard";
import RatingSummary from "../components/locations/RatingSummary";
import { assetUrl } from "../services/config";

const POPULAR_LIMIT = 6;
const AUTHORS_LIMIT = 5;
const POPULAR_ORDERS = [
  { value: "rating", label: "Najbolje ocenjene", empty: "Jos nema ocenjenih lokacija." },
  { value: "favorites", label: "Najcesce omiljene", empty: "Jos nijedna lokacija nije dodata u omiljene." },
];

/** Lista sa javne top rute (#24); `items` je null dok se ucitava, i posle promene parametara. */
function useTopList(url, params) {
  const key = `${url}?${new URLSearchParams(params)}`;
  const [result, setResult] = useState({ key: null, items: null, error: null });
  const requestId = useRef(0);

  const load = useCallback(async () => {
    const id = ++requestId.current; // odgovor starijeg zahteva ne prepisuje noviji
    setResult({ key, items: null, error: null });
    try {
      const { data } = await api.get(key);
      if (id === requestId.current) setResult({ key, items: data.items, error: null });
    } catch (err) {
      if (id === requestId.current) setResult({ key, items: null, error: err.message });
    }
  }, [key]);

  useEffect(() => {
    load();
  }, [load]);

  const setItems = useCallback((update) => {
    setResult((current) => current.items && { ...current, items: update(current.items) } || current);
  }, []);

  const current = result.key === key;
  return { items: current ? result.items : null, error: current ? result.error : null, retry: load, setItems };
}

function LoadError({ message, onRetry }) {
  return (
    <div>
      <p className="form-error" role="alert">{message}</p>
      <button type="button" onClick={onRetry}>Pokusaj ponovo</button>
    </div>
  );
}

function PopularLocations() {
  const { user } = useAuth();
  const { ids: favoriteIds, error: favoritesError, setFavorite, retry: retryFavorites } = useFavoriteIds();
  const [by, setBy] = useState("rating");
  const { items, error, retry, setItems } = useTopList("/locations/popular", { by, limit: POPULAR_LIMIT });
  const order = POPULAR_ORDERS.find((o) => o.value === by);

  // Posle dodavanja ili uklanjanja omiljene srce i broj na kartici se menjaju bez ponovnog ucitavanja liste.
  const handleFavoriteChange = (locationId, body) => {
    setFavorite(locationId, body.is_favorite);
    setItems((list) => list.map((item) =>
      item.id === locationId ? { ...item, favorites_count: body.favorites_count } : item));
  };

  return (
    <section aria-labelledby="popular-title">
      <div className="page-header">
        <h2 id="popular-title">Popularne lokacije</h2>
        <Link to="/locations">Sve lokacije</Link>
      </div>
      <div className="admin-filter-actions" role="group" aria-label="Poredak popularnih lokacija">
        {POPULAR_ORDERS.map((o) => (
          <button
            key={o.value}
            type="button"
            className={o.value === by ? "button-small" : "button-secondary button-small"}
            aria-pressed={o.value === by}
            onClick={() => setBy(o.value)}
          >
            {o.label}
          </button>
        ))}
      </div>

      {user && favoritesError && (
        <p className="field-hint" role="status">
          Omiljene lokacije trenutno nisu dostupne: {favoritesError}{" "}
          <button type="button" className="button-secondary button-small" onClick={retryFavorites}>Pokusaj ponovo</button>
        </p>
      )}

      {error && <LoadError message={error} onRetry={retry} />}
      {!error && !items && <p>Ucitavanje lokacija...</p>}
      {items && items.length === 0 && <p>{order.empty}</p>}
      {items && items.length > 0 && (
        <div className="location-grid">
          {items.map((location) => (
            <LocationCard
              key={location.id}
              location={location}
              isFavorite={user ? (favoriteIds ? favoriteIds.has(location.id) : null) : false}
              onFavoriteChange={handleFavoriteChange}
            />
          ))}
        </div>
      )}
    </section>
  );
}

function TopAuthors() {
  const { items, error, retry } = useTopList("/authors/top", { limit: AUTHORS_LIMIT });
  return (
    <section aria-labelledby="authors-title">
      <h2 id="authors-title">Top autori</h2>
      {error && <LoadError message={error} onRetry={retry} />}
      {!error && !items && <p>Ucitavanje autora...</p>}
      {items && items.length === 0 && <p>Jos nema ocenjenih autora.</p>}
      {items && items.length > 0 && (
        <ol className="card top-authors">
          {items.map((author) => (
            <li key={author.id}>
              {author.image_url ? (
                <img className="avatar" src={assetUrl(author.image_url)} alt="" loading="lazy" />
              ) : (
                <span className="avatar avatar-small avatar-initials" aria-hidden="true">
                  {`${author.first_name.charAt(0)}${author.last_name.charAt(0)}`.toUpperCase()}
                </span>
              )}
              <div>
                <Link to={`/autori/${author.id}`}>{author.first_name} {author.last_name}</Link>
                <p className="profile-meta">
                  <RatingSummary average={author.average_rating} count={author.rating_count} />
                  {" "}· Lokacija: {author.location_count}
                </p>
              </div>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

export default function HomePage() {
  return (
    <section>
      <header className="hero">
        <h1>Ribolov</h1>
        <p>Ribolovne lokacije, ocene i komentari, dnevnik ulova i prognoza povoljnosti ribolova.</p>
      </header>
      <PopularLocations />
      <TopAuthors />
    </section>
  );
}
