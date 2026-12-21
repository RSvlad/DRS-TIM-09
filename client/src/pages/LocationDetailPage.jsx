import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import api from "../services/api";
import { useAuth } from "../hooks/useAuth";
import { useToast } from "../hooks/useToast";
import ConfirmDialog from "../components/ConfirmDialog";
import LocationTags from "../components/locations/LocationTags";
import FollowButton from "../components/follow/FollowButton";
import WeatherForecast from "../components/weather/WeatherForecast";
import LocationCatches from "../components/catches/LocationCatches";
import FavoriteButton from "../components/locations/FavoriteButton";
import LocationComments from "../components/comments/LocationComments";
import LocationRating from "../components/locations/LocationRating";
import RatingSummary from "../components/locations/RatingSummary";
import { SEASONS, TIMES_OF_DAY, assetUrl } from "../services/config";
import {
  difficultyLabel, formatCoordinates, formatHours, mapUrl, optionLabel, speciesNames, waterTypeLabel,
} from "../services/locations";

function formatDate(iso) {
  return iso ? new Date(iso).toLocaleDateString("sr-Latn-RS") : "";
}

/**
 * Stranica lokacije. Redosled: zaglavlje, osnovni podaci, prognoza, ulovi (komponente eksercine su samostalne:
 * same dohvataju podatke i same prikazuju ucitavanje i gresku), pa ocene, omiljene i komentari (#21-#23).
 */
export default function LocationDetailPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();

  const [location, setLocation] = useState(null);
  const [error, setError] = useState(null); // {status, message}
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState(null);
  const [isFavorite, setIsFavorite] = useState(null); // null dok se ne ucita ili ako korisnik nije prijavljen
  const [favoriteFailed, setFavoriteFailed] = useState(false);
  const [favoriteAttempt, setFavoriteAttempt] = useState(0);
  const requestId = useRef(0);
  const idRef = useRef(id); // trenutna lokacija: zakasneli odgovor za staru se ignorise
  idRef.current = id;

  const load = useCallback(async () => {
    const current = ++requestId.current;
    setError(null);
    setLocation(null);
    try {
      const { data } = await api.get(`/locations/${id}`);
      if (current === requestId.current) setLocation(data.location);
    } catch (err) {
      if (current === requestId.current && err.status !== 401) setError({ status: err.status, message: err.message });
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  // Da li je lokacija moja omiljena, cita se posebno: detalj je javan, pa to ne sadrzi. Odgovor nosi i svez broj.
  const userId = user ? user.id : null;
  useEffect(() => {
    setIsFavorite(null);
    setFavoriteFailed(false);
    if (userId === null) return undefined;
    let cancelled = false;
    api.get(`/locations/${id}/favorite`)
      .then(({ data }) => {
        if (cancelled) return;
        setIsFavorite(Boolean(data.is_favorite));
        if (data.favorites_count != null) {
          setLocation((current) =>
            current && String(current.id) === String(id) ? { ...current, favorites_count: data.favorites_count } : current);
        }
      })
      // Srce ostaje onemoguceno, uz poruku i dugme za ponovni pokusaj; ostatak stranice radi.
      .catch((err) => { if (!cancelled && err.status !== 401) setFavoriteFailed(true); });
    return () => { cancelled = true; };
  }, [id, userId, favoriteAttempt]);

  const retryFavorite = () => setFavoriteAttempt((n) => n + 1);

  const handleDelete = async () => {
    setDeleting(true);
    setDeleteError(null);
    try {
      await api.delete(`/locations/${location.id}`);
      toast.success("Lokacija je obrisana.");
      navigate("/locations", { replace: true });
    } catch (err) {
      if (err.status === 404) {
        toast.info("Lokacija je vec obrisana.");
        navigate("/locations", { replace: true });
      } else if (err.status !== 401) {
        setDeleteError(err.message);
      }
    } finally {
      setDeleting(false);
    }
  };

  if (error) {
    return (
      <section>
        <p className="form-error" role="alert">
          {error.status === 404 ? "Lokacija ne postoji." : error.message}
        </p>
        {error.status !== 404 && <button type="button" onClick={() => { retryFavorite(); load(); }}>Pokusaj ponovo</button>}{" "}
        <Link to="/locations">Nazad na lokacije</Link>
      </section>
    );
  }
  if (!location) return <p>Ucitavanje...</p>;

  const isOwner = Boolean(user) && user.id === location.author.id;
  // Posle davanja ili brisanja ocene zaglavlje dobija novi prosek bez ponovnog ucitavanja lokacije.
  // Odgovor za drugu lokaciju (korisnik je otisao dok se ocena cuvala) ili za vec ucitanu novu ne sme da je dira.
  const handleRatingChange = (ratedId, { average_rating: average, rating_count: count }) =>
    setLocation((current) =>
      current && current.id === ratedId ? { ...current, average_rating: average, rating_count: count } : current
    );
  // Odgovor za drugu lokaciju (korisnik je otisao dok se cuvalo) ne sme da dira trenutnu.
  const handleFavoriteChange = (changedId, body) => {
    if (String(changedId) !== String(idRef.current)) return;
    setIsFavorite(body.is_favorite);
    setLocation((current) =>
      current && current.id === changedId ? { ...current, favorites_count: body.favorites_count } : current);
  };
  const { latitude, longitude } = location;

  return (
    <section className="location-detail">
      <p><Link to="/locations">&larr; Sve lokacije</Link></p>

      <header className="location-header">
        {location.image_url && (
          <img className="location-image" src={assetUrl(location.image_url)} alt={`Lokacija ${location.name}`} />
        )}
        <div>
          <h1>{location.name}</h1>
          <p className="profile-meta">
            Autor: <Link to={`/autori/${location.author.id}`}>{location.author.first_name} {location.author.last_name}</Link> · Dodato {formatDate(location.created_at)}
          </p>
          <p className="location-card-rating">
            <RatingSummary average={location.average_rating} count={location.rating_count} />
          </p>
          <LocationTags location={location} />
          <div className="location-actions">
            <FavoriteButton
              locationId={location.id}
              isFavorite={user ? isFavorite : false}
              count={location.favorites_count}
              onChange={handleFavoriteChange}
            />
            {user && favoriteFailed && (
              <span className="field-hint" role="status">
                Omiljene trenutno nisu dostupne.{" "}
                <button type="button" className="button-secondary button-small" onClick={retryFavorite}>Pokusaj ponovo</button>
              </span>
            )}
            <FollowButton locationId={location.id} />
            {isOwner && (
              <>
                <Link to={`/locations/${location.id}/edit`} className="button-link">Izmeni</Link>
                <button type="button" className="button-danger" onClick={() => { setDeleteError(null); setConfirmDelete(true); }}>
                  Obrisi
                </button>
              </>
            )}
          </div>
        </div>
      </header>

      <section className="card" aria-labelledby="facts-title">
        <h2 id="facts-title">Osnovni podaci</h2>
        <dl className="location-facts">
          <dt>Tip vode</dt><dd>{waterTypeLabel(location.water_type)}</dd>
          <dt>Tezina</dt><dd>{difficultyLabel(location.difficulty)}</dd>
          <dt>Ciljna riba</dt><dd>{speciesNames(location.species)}</dd>
          <dt>Sezona</dt><dd>{optionLabel(SEASONS, location.season)}</dd>
          <dt>Doba dana</dt><dd>{optionLabel(TIMES_OF_DAY, location.time_of_day)}</dd>
          <dt>Trajanje</dt><dd>{formatHours(location.trip_duration_hours)}</dd>
          <dt>Preporuceno ribolovaca</dt><dd>{location.recommended_anglers}</dd>
          <dt>Koordinate</dt>
          <dd>
            {formatCoordinates(latitude, longitude)}{" "}
            <a href={mapUrl(latitude, longitude)} target="_blank" rel="noopener noreferrer">
              Otvori na mapi
            </a>
          </dd>
        </dl>
        <h3>Oprema i mamci</h3>
        <p className="location-text">{location.equipment}</p>
        <h3>Tehnika</h3>
        <p className="location-text">{location.technique}</p>
      </section>

      <WeatherForecast locationId={location.id} lat={latitude} lon={longitude} />
      <LocationCatches key={location.id} locationId={location.id} />
      <LocationRating location={location} onSummaryChange={handleRatingChange} />
      <LocationComments locationId={location.id} />

      <ConfirmDialog
        open={confirmDelete}
        title="Brisanje lokacije"
        confirmLabel="Obrisi lokaciju"
        busyLabel="Brisanje..."
        busy={deleting}
        error={deleteError}
        onCancel={() => { if (!deleting) setConfirmDelete(false); }}
        onConfirm={handleDelete}
      >
        <p>Da li ste sigurni da zelite da obrisete lokaciju <strong>{location.name}</strong>?</p>
        <p className="field-hint">Lokacija sa zabelezenim ulovima ne moze da se obrise. U suprotnom se brise i njena slika.</p>
      </ConfirmDialog>
    </section>
  );
}
