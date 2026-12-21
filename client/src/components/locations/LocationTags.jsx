import { LOCATION_TAGS } from "../../services/config";

/** Oznake koje lokacija ima (nocni ribolov, besplatno...). Bez oznaka ne prikazuje nista. */
export default function LocationTags({ location }) {
  const active = LOCATION_TAGS.filter((tag) => location[tag.key]);
  if (active.length === 0) return null;
  return (
    <ul className="tag-list" aria-label="Oznake">
      {active.map((tag) => (
        <li key={tag.key} className="badge">{tag.label}</li>
      ))}
    </ul>
  );
}
