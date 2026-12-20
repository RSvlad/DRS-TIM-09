import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import api from "../services/api";
import { useAuth } from "../hooks/useAuth";
import { useFavoriteIds } from "../hooks/useFavoriteIds";
import LocationCard from "../components/locations/LocationCard";
import RatingSummary from "../components/locations/RatingSummary";
import { assetUrl } from "../services/config";
import { formatDate, formatDay, formatLength, formatWeight } from "../services/locations";

const PER_PAGE = 12;

function BiggestCatch({ catchData }) {
  if (!catchData) return <>Jos nema zabelezenih ulova</>;
  const name = catchData.species.name;
  return (
    <>
      <strong>{formatWeight(catchData.weight_kg)}</strong>, {name.charAt(0).toUpperCase() + name.slice(1)}
      {catchData.length_cm != null && <>, {formatLength(catchData.length_cm)}</>}
      {" "}({formatDay(catchData.caught_at)}),{" "}
      <Link to={`/locations/${catchData.location.id}`}>{catchData.location.name}</Link>
    </>
  );
}

/** Javni profil autora (#25): podaci, prosek, najveci ulov i lokacije autora (strana je u adresi, ?page=2). */
export default function AuthorProfilePage() {
  const { id } = useParams();
  const { user } = useAuth();
  const { ids: favoriteIds, error: favoritesError, setFavorite, retry: retryFavorites } = useFavoriteIds();
  const [searchParams, setSearchParams] = useSearchParams();
  const parsed = Number.parseInt(searchParams.get("page"), 10);
  const page = Number.isInteger(parsed) && parsed > 0 ? parsed : 1;

  const [author, setAuthor] = useState(null);
  const [profileError, setProfileError] = useState(null); // { status, message }
  const [data, setData] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [loading, setLoading] = useState(false);
  const profileRequest = useRef(0);
  const listRequest = useRef(0);

  const loadProfile = useCallback(async () => {
    const request = ++profileRequest.current; // odgovor starijeg zahteva ne prepisuje noviji
    setProfileError(null);
    try {
      const { data: body } = await api.get(`/authors/${id}`);
      if (request === profileRequest.current) setAuthor(body.author);
    } catch (err) {
      if (request === profileRequest.current) setProfileError({ status: err.status, message: err.message });
    }
  }, [id]);

  const loadLocations = useCallback(async () => {
    const request = ++listRequest.current;
    setLoading(true);
    setLoadError(null);
    try {
      const { data: body } = await api.get("/locations", { params: { author_id: id, page, per_page: PER_PAGE } });
      if (request !== listRequest.current) return;
      // Strana je prazna (adresa upisana rucno): idi na poslednju postojecu.
      if (body.items.length === 0 && page > 1 && body.pages > 0) {
        setSearchParams(body.pages > 1 ? { page: String(body.pages) } : {}, { replace: true });
        return;
      }
      setData(body);
    } catch (err) {
      if (request !== listRequest.current) return;
      if (err.status !== 401) setLoadError(err.message);
    } finally {
      if (request === listRequest.current) setLoading(false);
    }
  }, [id, page, setSearchParams]);

  useEffect(() => {
    loadProfile();
  }, [loadProfile]);

  useEffect(() => {
    loadLocations();
  }, [loadLocations]);

  // Odlazak sa stranice ponistava zahteve u toku: zakasneli odgovor ne sme da menja adresu.
  useEffect(() => () => {
    profileRequest.current += 1;
    listRequest.current += 1;
  }, []);

  // Posle dodavanja ili uklanjanja omiljene srce i broj na kartici se menjaju bez ponovnog ucitavanja liste.
  const handleFavoriteChange = (locationId, body) => {
    setFavorite(locationId, body.is_favorite);
    setData((current) => current && {
      ...current,
      items: current.items.map((item) =>
        item.id === locationId ? { ...item, favorites_count: body.favorites_count } : item),
    });
  };

  const goToPage = (target) => setSearchParams(target > 1 ? { page: String(target) } : {});

  if (profileError && profileError.status === 404) {
    return (
      <section>
        <h1>Autor ne postoji</h1>
        <p><Link to="/locations">Pregledajte lokacije</Link></p>
      </section>
    );
  }

  if (profileError) {
    return (
      <section>
        <p className="form-error" role="alert">{profileError.message}</p>
        <button type="button" onClick={loadProfile}>Pokusaj ponovo</button>
      </section>
    );
  }

  if (!author) return <p>Ucitavanje...</p>;

  const fullName = `${author.first_name} ${author.last_name}`;
  const initials = `${author.first_name.charAt(0)}${author.last_name.charAt(0)}`.toUpperCase();

  return (
    <section className="author-profile">
      <div className="card profile-summary">
        {author.image_url ? (
          <img className="avatar avatar-large" src={assetUrl(author.image_url)} alt={`Slika autora ${fullName}`} />
        ) : (
          <span className="avatar avatar-large avatar-initials" aria-hidden="true">{initials}</span>
        )}
        <div>
          <h1 className="profile-name">{fullName}</h1>
          <p className="profile-meta">Autor lokacija · Na platformi od {formatDate(author.joined_at)}</p>
        </div>
      </div>

      <div className="card">
        <h2>Pregled</h2>
        <dl className="location-facts">
          <dt>Lokacije</dt>
          <dd>{author.location_count}</dd>
          <dt>Prosecna ocena</dt>
          <dd><RatingSummary average={author.average_rating} count={author.rating_count} /></dd>
          <dt>Najveci ulov</dt>
          <dd><BiggestCatch catchData={author.biggest_catch} /></dd>
        </dl>
      </div>

      <h2>Lokacije autora</h2>

      {user && favoritesError && (
        <p className="field-hint" role="status">
          Omiljene lokacije trenutno nisu dostupne: {favoritesError}{" "}
          <button type="button" className="button-secondary button-small" onClick={retryFavorites}>Pokusaj ponovo</button>
        </p>
      )}

      {loadError && (
        <div>
          <p className="form-error" role="alert">{loadError}</p>
          <button type="button" onClick={loadLocations}>Pokusaj ponovo</button>
        </div>
      )}

      {!loadError && !data && <p>Ucitavanje lokacija...</p>}

      {!loadError && data && (
        <>
          {data.total === 0 ? (
            <p>Autor jos nema objavljenih lokacija.</p>
          ) : (
            <p className="admin-count" aria-live="polite">Ukupno lokacija: {data.total}</p>
          )}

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
