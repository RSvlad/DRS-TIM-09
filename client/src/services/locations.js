import { DIFFICULTIES, WATER_TYPES } from "./config";

/** Oznaka za vrednost iz liste opcija `[{value, label}]`; nepoznata vrednost se prikazuje kakva jeste. */
export function optionLabel(options, value) {
  const option = options.find((o) => o.value === value);
  return option ? option.label : value;
}

export const waterTypeLabel = (value) => optionLabel(WATER_TYPES, value);
export const difficultyLabel = (value) => optionLabel(DIFFICULTIES, value);

/** Vrste riba su u sifarniku malim slovima ("som"); za prikaz prvo slovo je veliko. */
export function speciesNames(species) {
  return species.map((s) => s.name.charAt(0).toUpperCase() + s.name.slice(1)).join(", ");
}

/** Adresa tacke na OpenStreetMap-u (samo veza, bez ugradjene mape i bez biblioteka). */
export function mapUrl(latitude, longitude) {
  return `https://www.openstreetmap.org/?mlat=${latitude}&mlon=${longitude}#map=14/${latitude}/${longitude}`;
}

export function formatCoordinates(latitude, longitude) {
  return `${latitude.toFixed(5)}, ${longitude.toFixed(5)}`;
}

export function formatHours(hours) {
  return hours === 1 ? "1 sat" : `${hours} h`;
}
