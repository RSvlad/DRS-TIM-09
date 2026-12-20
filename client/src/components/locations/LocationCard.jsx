import { Link } from "react-router-dom";
import { assetUrl } from "../../services/config";
import { difficultyLabel, speciesNames, waterTypeLabel } from "../../services/locations";
import FavoriteButton from "./FavoriteButton";
import LocationTags from "./LocationTags";
import RatingSummary from "./RatingSummary";

/**
 * Kartica lokacije u listi (stavka iz GET /locations). `isFavorite` (true, false ili null dok se ucitava) i
 * `onFavoriteChange` dolaze sa stranice koja zna koje su lokacije omiljene (#22).
 */
export default function LocationCard({ location, isFavorite = false, onFavoriteChange }) {
  const { id, name, image_url: imageUrl, water_type: waterType, difficulty, species, author } = location;
  const url = `/locations/${id}`;
  return (
    <article className="location-card">
      {/* Slika je samo ukras (naslov je veza), pa je izvan redosleda tastature. */}
      <Link to={url} className="location-card-image" tabIndex={-1} aria-hidden="true">
        {imageUrl ? (
          <img src={assetUrl(imageUrl)} alt="" loading="lazy" />
        ) : (
          <span className="location-card-noimage">Nema slike</span>
        )}
      </Link>
      <div className="location-card-body">
        <h2><Link to={url}>{name}</Link></h2>
        <p className="location-card-meta">{waterTypeLabel(waterType)} · Tezina: {difficultyLabel(difficulty).toLowerCase()}</p>
        <p className="location-card-rating">
          <RatingSummary average={location.average_rating} count={location.rating_count} />
        </p>
        <p className="location-card-favorite">
          <FavoriteButton
            locationId={id}
            isFavorite={isFavorite}
            count={location.favorites_count}
            onChange={onFavoriteChange}
          />
        </p>
        <p className="location-card-species">{speciesNames(species)}</p>
        <LocationTags location={location} />
        <p className="field-hint">Autor: <Link to={`/autori/${author.id}`}>{author.first_name} {author.last_name}</Link></p>
      </div>
    </article>
  );
}
