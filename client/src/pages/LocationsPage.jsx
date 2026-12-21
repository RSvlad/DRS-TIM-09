import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import api from "../services/api";
import { useAuth } from "../hooks/useAuth";
import { useFavoriteIds } from "../hooks/useFavoriteIds";
import { useSpecies } from "../hooks/useSpecies";
import LocationCard from "../components/locations/LocationCard";
import { DIFFICULTIES, LOCATION_LIMITS, LOCATION_TAGS, ROLES, WATER_TYPES } from "../services/config";

const PER_PAGE = 12;
const MAX_QUERY_LENGTH = 100; // isto kao max_length polja `q` u engine/app/modules/locations/routes.py

/**
 * Filteri su u adresi (?page=2&q=dunav&water_type=reka&species=1,4&is_free=true), pa rade nazad/napred,
 * osvezavanje i deljenje veze. Nepoznate vrednosti iz adrese se ignorisu.
 */
function readParams(searchParams) {
  const page = Number.parseInt(searchParams.get("page"), 10);
  const waterType = searchParams.get("water_type") || "";
  const difficulty = searchParams.get("difficulty") || "";
  const species = (searchParams.get("species") || "")
    .split(",")
    .map(Number)
    .filter((n, i, all) => Number.isInteger(n) && n > 0 && all.indexOf(n) === i)
    .slice(0, LOCATION_LIMITS.species.max);
  return {
    page: Number.isInteger(page) && page > 0 ? page : 1,
    q: (searchParams.get("q") || "").trim().slice(0, MAX_QUERY_LENGTH),
    waterType: WATER_TYPES.some((o) => o.value === waterType) ? waterType : "",
    difficulty: DIFFICULTIES.some((o) => o.value === difficulty) ? difficulty : "",
    species,
    tags: LOCATION_TAGS.filter((t) => searchParams.get(t.key) === "true").map((t) => t.key),
  };
}

export default function LocationsPage() {
  const { user, role } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const { page, q, waterType, difficulty, species, tags } = readParams(searchParams);
  const { species: allSpecies, error: speciesError, retry: retrySpecies } = useSpecies();
  const { ids: favoriteIds, error: favoritesError, setFavorite, retry: retryFavorites } = useFavoriteIds();

  const [data, setData] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState(q);
  const requestId = useRef(0);

  // Polje pretrage prati adresu (npr. posle dugmeta nazad).
  useEffect(() => {
    setSearch(q);
  }, [q]);

  // Nizovi iz adrese su svaki put nove reference; u zavisnostima su zato njihove tekstualne vrednosti.
  const speciesKey = species.join(",");
  const tagsKey = tags.join(",");

  const load = useCallback(async () => {
    const id = ++requestId.current; // odgovor starijeg zahteva ne prepisuje noviji
    setLoading(true);
    setLoadError(null);
    try {
      const params = { page, per_page: PER_PAGE };
      if (q) params.q = q;
      if (waterType) params.water_type = waterType;
      if (difficulty) params.difficulty = difficulty;
      if (speciesKey) params.species_id = speciesKey;
      if (tagsKey) tagsKey.split(",").forEach((tag) => { params[tag] = "true"; });
      const { data: body } = await api.get("/locations", { params });
      if (id !== requestId.current) return;
      // Strana je prazna (npr. rucno upisana prevelika): idi na poslednju postojecu.
      if (body.items.length === 0 && page > 1 && body.pages > 0) {
        setSearchParams((current) => {
          const next = new URLSearchParams(current);
          if (body.pages > 1) next.set("page", String(body.pages));
          else next.delete("page");
          return next;
        }, { replace: true });
        return;
      }
      setData(body);
    } catch (err) {
      if (id !== requestId.current) return;
      if (err.status !== 401) setLoadError(err.message);
    } finally {
      if (id === requestId.current) setLoading(false);
    }
  }, [page, q, waterType, difficulty, speciesKey, tagsKey, setSearchParams]);

  useEffect(() => {
    load();
  }, [load]);

  // Ukucan, a neposlat tekst pretrage ide uz svaku promenu filtera (da polje i lista ostanu usaglaseni).
  // Za promenu strane se `q` zadaje iz adrese (goToPage), da se ne bi menjala pretraga i strana odjednom.
  function updateParams(changes) {
    const next = { page, q: search.trim().slice(0, MAX_QUERY_LENGTH), waterType, difficulty, species, tags, ...changes };
    const params = new URLSearchParams();
    if (next.page > 1) params.set("page", String(next.page));
    if (next.q) params.set("q", next.q);
    if (next.waterType) params.set("water_type", next.waterType);
    if (next.difficulty) params.set("difficulty", next.difficulty);
    if (next.species.length) params.set("species", next.species.join(","));
    next.tags.forEach((tag) => params.set(tag, "true"));
    setSearchParams(params);
  }

  // Posle dodavanja ili uklanjanja omiljene srce i broj na kartici se menjaju bez ponovnog ucitavanja liste.
  const handleFavoriteChange = (locationId, body) => {
    setFavorite(locationId, body.is_favorite);
    setData((current) => current && {
      ...current,
      items: current.items.map((item) =>
        item.id === locationId ? { ...item, favorites_count: body.favorites_count } : item),
    });
  };

  const toggle = (list, value) => (list.includes(value) ? list.filter((v) => v !== value) : [...list, value]);
  const goToPage = (target) => updateParams({ page: target, q });

  const handleSearch = (event) => {
    event.preventDefault();
    updateParams({ q: search.trim().slice(0, MAX_QUERY_LENGTH), page: 1 });
  };

  const handleClear = () => {
    setSearch("");
    updateParams({ q: "", waterType: "", difficulty: "", species: [], tags: [], page: 1 });
  };

  const filtered = Boolean(q || waterType || difficulty || species.length || tags.length);
  const speciesLimitReached = species.length >= LOCATION_LIMITS.species.max;

  return (
    <section>
      <div className="page-header">
        <h1>Lokacije</h1>
        {role === ROLES.AUTOR && <Link to="/locations/new" className="button-link">Nova lokacija</Link>}
      </div>

      <form className="card location-filters" onSubmit={handleSearch} role="search">
        <div className="location-filters-row">
          <div className="field">
            <label htmlFor="loc-q">Naziv</label>
            <input
              id="loc-q"
              type="search"
              placeholder="Pretraga po nazivu"
              maxLength={MAX_QUERY_LENGTH}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </div>
          <div className="field">
            <label htmlFor="loc-water">Tip vode</label>
            <select id="loc-water" value={waterType} onChange={(e) => updateParams({ waterType: e.target.value, page: 1 })}>
              <option value="">Svi tipovi</option>
              {WATER_TYPES.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="loc-difficulty">Tezina</label>
            <select id="loc-difficulty" value={difficulty} onChange={(e) => updateParams({ difficulty: e.target.value, page: 1 })}>
              <option value="">Sve tezine</option>
              {DIFFICULTIES.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </div>
        </div>

        <fieldset className="check-group">
          <legend>Oznake</legend>
          {LOCATION_TAGS.map((tag) => (
            <label key={tag.key} className="check">
              <input
                type="checkbox"
                checked={tags.includes(tag.key)}
                onChange={() => updateParams({ tags: toggle(tags, tag.key), page: 1 })}
              />
              {tag.label}
            </label>
          ))}
        </fieldset>

        <fieldset className="check-group">
          <legend>Ciljna riba (bilo koja od izabranih)</legend>
          {speciesError && (
            <span>
              <span className="field-error">{speciesError}</span>{" "}
              <button type="button" className="button-secondary button-small" onClick={retrySpecies}>Pokusaj ponovo</button>
            </span>
          )}
          {allSpecies.map((s) => (
            <label key={s.id} className="check">
              <input
                type="checkbox"
                checked={species.includes(s.id)}
                disabled={speciesLimitReached && !species.includes(s.id)}
                onChange={() => updateParams({ species: toggle(species, s.id), page: 1 })}
              />
              {s.name.charAt(0).toUpperCase() + s.name.slice(1)}
            </label>
          ))}
          {speciesLimitReached && (
            <p className="field-hint">Moze se izabrati najvise {LOCATION_LIMITS.species.max} vrsta.</p>
          )}
        </fieldset>

        <div className="admin-filter-actions">
          <button type="submit">Pretrazi</button>
          {filtered && <button type="button" className="button-secondary" onClick={handleClear}>Ponisti</button>}
        </div>
      </form>

      {user && favoritesError && (
        <p className="field-hint" role="status">
          Omiljene lokacije trenutno nisu dostupne: {favoritesError}{" "}
          <button type="button" className="button-secondary button-small" onClick={retryFavorites}>Pokusaj ponovo</button>
        </p>
      )}

      {loadError && (
        <div>
          <p className="form-error" role="alert">{loadError}</p>
          <button type="button" onClick={load}>Pokusaj ponovo</button>
        </div>
      )}

      {!loadError && !data && <p>Ucitavanje...</p>}

      {!loadError && data && (
        <>
          <p className="admin-count" aria-live="polite">
            {data.total === 0
              ? (filtered ? "Nema lokacija koje odgovaraju pretrazi." : "Nema lokacija.")
              : `Ukupno lokacija: ${data.total}`}
          </p>

          {data.items.length > 0 && (
            <div className="location-grid" aria-busy={loading}>
              {data.items.map((location) => (
                <LocationCard
                  key={location.id}
                  location={location}
                  isFavorite={user ? (favoriteIds ? favoriteIds.has(location.id) : null) : false}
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
