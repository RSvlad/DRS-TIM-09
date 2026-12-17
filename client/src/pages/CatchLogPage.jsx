import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import api from "../services/api";
import FormField from "../components/FormField";
import { useSpecies } from "../hooks/useSpecies";
import { useToast } from "../hooks/useToast";
import { IMAGE_TYPES, MAX_IMAGE_MB, assetUrl } from "../services/config";
import { todayIso } from "../services/validation";
import * as check from "../services/validation";

const emptyForm = () => ({ species_id: "", location_id: "", weight_kg: "", length_cm: "", caught_at: todayIso() });

function catchDate(value) {
  if (!value) return "Polje je obavezno.";
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value) || Number.isNaN(Date.parse(value))) {
    return "Datum mora biti u formatu GGGG-MM-DD.";
  }
  if (value > todayIso()) return "Datum ne moze biti u buducnosti.";
  return null;
}

function validate(form, image) {
  return Object.fromEntries(Object.entries({
    species_id: form.species_id ? null : "Izaberite vrstu ribe.",
    location_id: form.location_id ? null : "Izaberite lokaciju.",
    weight_kg: check.numberInRange(form.weight_kg, { min: 0.000001, max: 999999999 }),
    length_cm: check.numberInRange(form.length_cm, { min: 0.000001, max: 999999999 }),
    caught_at: catchDate(form.caught_at),
    image: image ? check.imageFile(image, { types: IMAGE_TYPES, maxMb: MAX_IMAGE_MB }) : null,
  }).filter(([, message]) => message));
}

function formFromCatch(item) {
  return {
    species_id: String(item.species.id),
    location_id: String(item.location.id),
    weight_kg: String(item.weight_kg),
    length_cm: String(item.length_cm),
    caught_at: item.caught_at,
  };
}

function CatchCard({ item, onEdit, onDelete }) {
  return (
    <article className="location-card catch-card">
      {item.image_url && <img className="catch-image" src={assetUrl(item.image_url)} alt={`Ulovi: ${item.species.name}`} />}
      <div className="location-card-body">
        <h2>{item.species.name.charAt(0).toUpperCase() + item.species.name.slice(1)}</h2>
        <p className="location-card-meta">{item.weight_kg} kg · {item.length_cm} cm · {new Date(`${item.caught_at}T12:00:00`).toLocaleDateString("sr-Latn-RS")}</p>
        <p><Link to={`/locations/${item.location.id}`}>{item.location.name}</Link></p>
        <div className="location-actions">
          <button type="button" className="button-secondary" onClick={() => onEdit(item)}>Izmeni</button>
          <button type="button" className="button-danger" onClick={() => onDelete(item)}>Obrisi</button>
        </div>
      </div>
    </article>
  );
}

/** Dnevnik ulova prijavljenog ribolovca/autora: forma za unos i lista licnih zapisa. */
export default function CatchLogPage() {
  const toast = useToast();
  const { species, error: speciesError, retry: retrySpecies } = useSpecies();
  const [items, setItems] = useState([]);
  const [pagination, setPagination] = useState({ page: 1, pages: 1, total: 0 });
  const [page, setPage] = useState(1);
  const [locations, setLocations] = useState([]);
  const [locationQuery, setLocationQuery] = useState("");
  const [form, setForm] = useState(emptyForm);
  const defaultDate = useRef(null);
  const dateChangedByUser = useRef(false);
  const editingRef = useRef(false);
  const [editing, setEditing] = useState(null);
  const [image, setImage] = useState(null);
  const [errors, setErrors] = useState({});
  const [pageError, setPageError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);

  if (defaultDate.current === null) defaultDate.current = form.caught_at;

  useEffect(() => {
    const refreshDefaultDate = () => {
      const today = todayIso();
      const previous = defaultDate.current;
      if (today === previous) return;
      defaultDate.current = today;
      if (!dateChangedByUser.current && !editingRef.current) {
        setForm((current) => current.caught_at === previous ? { ...current, caught_at: today } : current);
      }
    };
    const refreshWhenVisible = () => {
      if (document.visibilityState === "visible") refreshDefaultDate();
    };
    const timer = window.setInterval(refreshDefaultDate, 60_000);
    window.addEventListener("focus", refreshDefaultDate);
    document.addEventListener("visibilitychange", refreshWhenVisible);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", refreshDefaultDate);
      document.removeEventListener("visibilitychange", refreshWhenVisible);
    };
  }, []);

  const load = useCallback(async () => {
    setPageError(null);
    setLoading(true);
    try {
      const { data } = await api.get("/catches", { params: { page, per_page: 20 } });
      setItems(data.items);
      setPagination({ page: data.page, pages: data.pages, total: data.total });
    } catch (err) {
      if (err.status !== 401) setPageError(err.message);
    } finally {
      setLoading(false);
    }
  }, [page]);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    let cancelled = false;
    api.get("/locations", { params: { q: locationQuery, per_page: 100 } })
      .then(({ data }) => { if (!cancelled) setLocations(data.items); })
      .catch((err) => { if (!cancelled && err.status !== 401) setPageError(err.message); });
    return () => { cancelled = true; };
  }, [locationQuery]);

  const resetForm = () => {
    editingRef.current = false;
    dateChangedByUser.current = false;
    setEditing(null);
    setForm(emptyForm());
    setLocationQuery("");
    setImage(null);
    setErrors({});
  };

  const beginEdit = (item) => {
    editingRef.current = true;
    dateChangedByUser.current = true;
    setEditing(item);
    setForm(formFromCatch(item));
    setLocationQuery(item.location.name);
    setImage(null);
    setErrors({});
    document.getElementById("catch-form-title")?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const locationOptions = editing?.location && !locations.some((entry) => entry.id === editing.location.id)
    ? [editing.location, ...locations]
    : locations;

  const handleSubmit = async (event) => {
    event.preventDefault();
    setPageError(null);
    const found = validate(form, image);
    setErrors(found);
    if (Object.keys(found).length) return;

    setBusy(true);
    try {
      const payload = {
        species_id: Number(form.species_id),
        location_id: Number(form.location_id),
        weight_kg: check.parseNumber(form.weight_kg),
        length_cm: check.parseNumber(form.length_cm),
        caught_at: form.caught_at,
      };
      const { data } = editing
        ? await api.put(`/catches/${editing.id}`, payload)
        : await api.post("/catches", payload);

      if (image) {
        const body = new FormData();
        body.append("file", image);
        try {
          await api.put(`/catches/${data.catch.id}/image`, body);
        } catch (err) {
          // Zapis ulova je uspesan; zadrzi ga u formi da se upload moze ponoviti bez duplikata.
          editingRef.current = true;
          dateChangedByUser.current = true;
          setEditing(data.catch);
          setItems((current) => editing
            ? current.map((item) => item.id === data.catch.id ? data.catch : item)
            : [data.catch, ...current].slice(0, 20));
          if (!editing) setPage(1);
          toast.error(`Ulov je sacuvan, ali slika nije: ${err.message}`);
          return;
        }
      }
      toast.success(editing ? "Ulov je izmenjen." : "Ulov je sacuvan.");
      resetForm();
      if (page === 1) await load();
      else setPage(1);
    } catch (err) {
      if (err.status !== 401) {
        if (err.details) setErrors(err.details);
        else setPageError(err.message);
      }
    } finally {
      setBusy(false);
    }
  };

  const removeCatch = async (item) => {
    if (!window.confirm(`Obrisati ulov vrste ${item.species.name} sa lokacije ${item.location.name}?`)) return;
    try {
      await api.delete(`/catches/${item.id}`);
      setItems((current) => current.filter((entry) => entry.id !== item.id));
      setPagination((current) => ({ ...current, total: Math.max(0, current.total - 1) }));
      if (editing?.id === item.id) resetForm();
      toast.success("Ulov je obrisan.");
      if (items.length === 1 && page > 1) setPage(page - 1);
      else await load();
    } catch (err) {
      if (err.status !== 401) setPageError(err.message);
    }
  };

  const removeImage = async () => {
    try {
      const { data } = await api.delete(`/catches/${editing.id}/image`);
      setEditing(data.catch);
      setItems((current) => current.map((item) => item.id === data.catch.id ? data.catch : item));
      toast.success("Slika ulova je uklonjena.");
    } catch (err) {
      if (err.status !== 401) setPageError(err.message);
    }
  };

  const setField = (event) => {
    const { name, value } = event.target;
    setForm((current) => ({ ...current, [name]: value }));
    setErrors((current) => ({ ...current, [name]: undefined }));
  };
  const field = (name) => ({ name, error: errors[name] });

  return (
    <section className="catch-log">
      <div className="page-header"><h1>Moji ulovi</h1></div>
      {pageError && <p className="form-error" role="alert">{pageError}</p>}

      <section className="auth-card auth-card-wide catch-form" aria-labelledby="catch-form-title">
        <h2 id="catch-form-title">{editing ? "Izmena ulova" : "Zabelezi ulov"}</h2>
        <form onSubmit={handleSubmit} noValidate>
          <div className="field-row">
            <FormField {...field("species_id")} label="Vrsta ribe">
              {(props) => (
                <select {...props} value={form.species_id} onChange={setField}>
                  <option value="">Izaberite...</option>
                  {species.map((entry) => <option key={entry.id} value={entry.id}>{entry.name}</option>)}
                </select>
              )}
            </FormField>
            <FormField {...field("location_id")} label="Lokacija">
              {(props) => (
                <select {...props} value={form.location_id} onChange={(event) => {
                  setField(event);
                  setLocationQuery(locations.find((entry) => String(entry.id) === event.target.value)?.name || "");
                }}>
                  <option value="">Izaberite lokaciju...</option>
                  {locationOptions.map((entry) => <option key={entry.id} value={entry.id}>{entry.name}</option>)}
                </select>
              )}
            </FormField>
          </div>
          <FormField name="location-search" label="Pretrazi lokaciju" hint="Unesi deo naziva; ulov mozes vezati za bilo koju lokaciju.">
            {(props) => <input {...props} type="search" value={locationQuery} onChange={(event) => {
              setLocationQuery(event.target.value);
              setForm((current) => ({ ...current, location_id: "" }));
              setErrors((current) => ({ ...current, location_id: undefined }));
            }} />}
          </FormField>
          {speciesError && <p className="field-error" role="alert">{speciesError} <button type="button" className="button-small" onClick={retrySpecies}>Pokusaj ponovo</button></p>}
          <div className="field-row">
            <FormField {...field("weight_kg")} label="Tezina (kg)">
              {(props) => <input {...props} type="text" inputMode="decimal" value={form.weight_kg} onChange={setField} />}
            </FormField>
            <FormField {...field("length_cm")} label="Duzina (cm)">
              {(props) => <input {...props} type="text" inputMode="decimal" value={form.length_cm} onChange={setField} />}
            </FormField>
          </div>
          <div className="field-row">
            <FormField {...field("caught_at")} label="Datum ulova">
              {(props) => <input {...props} type="date" max={todayIso()} value={form.caught_at} onChange={(event) => {
                dateChangedByUser.current = true;
                setField(event);
              }} />}
            </FormField>
            <FormField {...field("image")} label="Slika (opciono)" hint={`JPEG, PNG, GIF ili WebP, najvise ${MAX_IMAGE_MB} MB.`}>
              {(props) => <input {...props} type="file" accept={IMAGE_TYPES.join(",")} onChange={(event) => {
                setImage(event.target.files[0] || null);
                setErrors((current) => ({ ...current, image: undefined }));
              }} />}
            </FormField>
          </div>
          {editing?.image_url && <p className="catch-image-controls"><img className="catch-image-preview" src={assetUrl(editing.image_url)} alt="Trenutna slika ulova" /> <button type="button" className="button-secondary" onClick={removeImage}>Ukloni sliku</button></p>}
          <div className="location-actions">
            <button type="submit" disabled={busy || Boolean(speciesError)}>{busy ? "Cuvanje..." : editing ? "Sacuvaj izmene" : "Sacuvaj ulov"}</button>
            {editing && <button type="button" className="button-secondary" onClick={resetForm} disabled={busy}>Otkazi izmenu</button>}
          </div>
        </form>
      </section>

      <h2>Zabelezani ulovi</h2>
      {loading ? <p>Ucitavanje ulova...</p> : items.length ? (
        <div className="location-grid">{items.map((item) => <CatchCard key={item.id} item={item} onEdit={beginEdit} onDelete={removeCatch} />)}</div>
      ) : <p>Jos nemas zabelezenih ulova.</p>}
      {pagination.pages > 1 && (
        <nav className="pagination" aria-label="Stranice ulova">
          <button type="button" className="button-secondary" disabled={page <= 1 || loading} onClick={() => setPage((current) => current - 1)}>Prethodna</button>
          <span>Strana {pagination.page} od {pagination.pages} · ukupno {pagination.total}</span>
          <button type="button" className="button-secondary" disabled={page >= pagination.pages || loading} onClick={() => setPage((current) => current + 1)}>Sledeca</button>
        </nav>
      )}
    </section>
  );
}
