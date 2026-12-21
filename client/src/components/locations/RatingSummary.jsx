import { formatRating, ratingCountLabel } from "../../services/locations";

/** Prosek i broj ocena lokacije (iz GET /locations i GET /locations/:id). 0 ocena: "Jos nema ocena"; nepoznato: nista. */
export default function RatingSummary({ average, count }) {
  if (count == null) return null;
  if (count === 0) return <span className="rating-summary rating-none">Jos nema ocena</span>;
  return (
    <span
      className="rating-summary"
      aria-label={`Prosecna ocena ${formatRating(average)} od 5, ${ratingCountLabel(count)}`}
    >
      <span className="rating-star-icon" aria-hidden="true">{"\u2605"}</span>{" "}
      <strong aria-hidden="true">{formatRating(average)}</strong>{" "}
      <span className="field-hint" aria-hidden="true">({ratingCountLabel(count)})</span>
    </span>
  );
}