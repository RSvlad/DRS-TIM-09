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

export const RATING_VALUES = [1, 2, 3, 4, 5];

/** Prosek sa zarezom: 4.7 -> "4,7". API ga vec zaokruzuje na 1 decimalu, pa se ovde samo formatira (bez drugog zaokruzivanja). */
export function formatRating(average) {
  return average.toFixed(1).replace(".", ",");
}

/** Broj ocena sa ispravnim oblikom reci: 1 ocena, 2 ocene, 5 ocena, 21 ocena, 22 ocene, 12 ocena. */
export function ratingCountLabel(count) {
  const last = count % 10;
  const lastTwo = count % 100;
  const few = last >= 2 && last <= 4 && (lastTwo < 12 || lastTwo > 14);
  return `${count} ${few ? "ocene" : "ocena"}`;
}

/** Datum i vreme iz API-ja ("2026-12-01T10:00:00") kao datum: 1. 12. 2026. */
export function formatDate(iso) {
  return iso ? new Date(iso).toLocaleDateString("sr-Latn-RS") : "";
}

/** Datum bez vremena ("2026-06-01"), bez pomeranja zbog vremenske zone. */
export function formatDay(day) {
  return day ? new Date(`${day}T00:00:00Z`).toLocaleDateString("sr-Latn-RS", { timeZone: "UTC" }) : "";
}

/** Tezina sa zarezom: 7.25 -> "7,25 kg". */
export function formatWeight(kg) {
  return `${String(kg).replace(".", ",")} kg`;
}

/** Duzina sa zarezom: 72.5 -> "72,5 cm". */
export function formatLength(cm) {
  return `${String(cm).replace(".", ",")} cm`;
}