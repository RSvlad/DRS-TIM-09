import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import api from "../services/api";
import { useAuth } from "../hooks/useAuth";
import { useSpecies } from "../hooks/useSpecies";
import { useToast } from "../hooks/useToast";
import FormField from "../components/FormField";
import * as check from "../services/validation";
import {
  DIFFICULTIES, IMAGE_TYPES, LOCATION_LIMITS, LOCATION_TAGS, MAX_IMAGE_MB, SEASONS, TIMES_OF_DAY, WATER_TYPES,
  assetUrl,
} from "../services/config";

const EMPTY_FORM = {
  name: "", latitude: "", longitude: "",
  water_type: "", season: "", time_of_day: "", difficulty: "",
  trip_duration_hours: "", recommended_anglers: "",
  equipment: "", technique: "",
  species_ids: [],
  is_night_fishing: false, is_free: false, kid_friendly: false, permit_required: false,
};

function toForm(location) {
  return {
    ...EMPTY_FORM,
    ...Object.fromEntries(Object.keys(EMPTY_FORM).map((key) => [key, location[key] ?? EMPTY_FORM[key]])),
    latitude: String(location.latitude),
    longitude: String(location.longitude),
    trip_duration_hours: String(location.trip_duration_hours),
    recommended_anglers: String(location.recommended_anglers),
    species_ids: location.species.map((s) => s.id),
  };
}

/** Provera forme (ista pravila kao u engine-u); vraca {polje: poruka} samo za polja sa greskom. */
function validateForm(form, image) {
  const { durationHours, anglers, species } = LOCATION_LIMITS;
  const errors = {
    name: check.text(form.name, { max: LOCATION_LIMITS.name }),
    latitude: check.numberInRange(form.latitude, { min: -90, max: 90 }),
    longitude: check.numberInRange(form.longitude, { min: -180, max: 180 }),
    water_type: check.oneOf(form.water_type, WATER_TYPES),
    season: check.oneOf(form.season, SEASONS),
    time_of_day: check.oneOf(form.time_of_day, TIMES_OF_DAY),
    difficulty: check.oneOf(form.difficulty, DIFFICULTIES),
    trip_duration_hours: check.integerInRange(form.trip_duration_hours, durationHours),
    recommended_anglers: check.integerInRange(form.recommended_anglers, anglers),
    equipment: check.text(form.equipment, { max: LOCATION_LIMITS.text }),
    technique: check.text(form.technique, { max: LOCATION_LIMITS.text }),
    species_ids: check.selection(form.species_ids, species),
    image: image ? check.imageFile(image, { types: IMAGE_TYPES, maxMb: MAX_IMAGE_MB }) : null,
  };
  return Object.fromEntries(Object.entries(errors).filter(([, message]) => message));
}

function toPayload(form) {
  const { latitude, longitude, trip_duration_hours: hours, recommended_anglers: anglers } = form;
  return {
    ...form,
    name: form.name.trim(),
    equipment: form.equipment.trim(),
    technique: form.technique.trim(),
    latitude: check.parseNumber(latitude),
    longitude: check.parseNumber(longitude),
    trip_duration_hours: Number(hours),
    recommended_anglers: Number(anglers),
  };
}

/** Forma za novu lokaciju (/locations/new) i izmenu (/locations/:id/edit); samo autor. */
export default function LocationFormPage() {
  const { id } = useParams();
  const isEdit = Boolean(id);
  const { user } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const { species: allSpecies, error: speciesError, retry: retrySpecies } = useSpecies();

  const [form, setForm] = useState(EMPTY_FORM);
  const [current, setCurrent] = useState(null); // lokacija koja se menja (samo za izmenu)
  const [loadError, setLoadError] = useState(null);
  const [image, setImage] = useState(null);
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!isEdit) return undefined;
    let cancelled = false;
    setLoadError(null);
    api
      .get(`/locations/${id}`)
      .then(({ data }) => {
        if (cancelled) return;
        setCurrent(data.location);
        setForm(toForm(data.location));
      })
      .catch((err) => {
        if (!cancelled && err.status !== 401) setLoadError(err.status === 404 ? "Lokacija ne postoji." : err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [id, isEdit]);

  const setField = (name, value) => {
    setForm((f) => ({ ...f, [name]: value }));
    setErrors((e) => ({ ...e, [name]: undefined }));
  };
  const onChange = (event) => setField(event.target.name, event.target.value);
  const onTagChange = (event) => setField(event.target.name, event.target.checked);

  const toggleSpecies = (speciesId) => {
    const ids = form.species_ids.includes(speciesId)
      ? form.species_ids.filter((v) => v !== speciesId)
      : [...form.species_ids, speciesId];
    setField("species_ids", ids);
  };

  const onImageChange = (event) => {
    setImage(event.target.files[0] || null);
    setErrors((e) => ({ ...e, image: undefined }));
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    const found = validateForm(form, image);
    setErrors(found);
    setFormError(null);
    if (Object.keys(found).length > 0) {
      setFormError("Ispravite oznacena polja.");
      return;
    }

    setSubmitting(true);
    try {
      const payload = toPayload(form);
      const { data } = isEdit ? await api.put(`/locations/${id}`, payload) : await api.post("/locations", payload);
      const saved = data.location;

      if (image) {
        try {
          const body = new FormData();
          body.append("file", image);
          await api.put(`/locations/${saved.id}/image`, body);
        } catch (err) {
          // Podaci su vec sacuvani; slika se moze dodati kroz izmenu.
          toast.error(`Lokacija je sacuvana, ali slika nije: ${err.message}`);
          navigate(`/locations/${saved.id}`);
          return;
        }
      }
      toast.success(isEdit ? "Lokacija je izmenjena." : "Lokacija je napravljena.");
      navigate(`/locations/${saved.id}`);
    } catch (err) {
      if (err.status === 401) return; // sesija je istekla, korisnik ide na prijavu
      if (err.details) {
        setErrors(err.details);
        setFormError("Ispravite oznacena polja.");
      } else {
        setFormError(err.message);
      }
    } finally {
      setSubmitting(false);
    }
  };

  if (isEdit && loadError) {
    return (
      <section>
        <p className="form-error" role="alert">{loadError}</p>
        <Link to="/locations">Nazad na lokacije</Link>
      </section>
    );
  }
  if (isEdit && !current) return <p>Ucitavanje...</p>;
  if (isEdit && current.author.id !== user.id) {
    return (
      <section>
        <p className="form-error" role="alert">Samo autor lokacije moze da je menja.</p>
        <Link to={`/locations/${current.id}`}>Nazad na lokaciju</Link>
      </section>
    );
  }

  const field = (name) => ({ name, error: errors[name] });

  return (
    <section className="auth-card auth-card-wide location-form">
      <h1>{isEdit ? "Izmena lokacije" : "Nova lokacija"}</h1>
      <form onSubmit={handleSubmit} noValidate>
        {formError && <p className="form-error" role="alert">{formError}</p>}

        <FormField {...field("name")} label="Naziv">
          {(props) => <input {...props} type="text" maxLength={LOCATION_LIMITS.name} value={form.name} onChange={onChange} />}
        </FormField>

        <div className="field-row">
          <FormField {...field("latitude")} label="Geografska sirina" hint="Od -90 do 90, npr. 44.8486">
            {(props) => <input {...props} type="text" inputMode="decimal" value={form.latitude} onChange={onChange} />}
          </FormField>
          <FormField {...field("longitude")} label="Geografska duzina" hint="Od -180 do 180, npr. 20.4111">
            {(props) => <input {...props} type="text" inputMode="decimal" value={form.longitude} onChange={onChange} />}
          </FormField>
        </div>

        <div className="field-row">
          <FormField {...field("water_type")} label="Tip vode">
            {(props) => (
              <select {...props} value={form.water_type} onChange={onChange}>
                <option value="">Izaberite...</option>
                {WATER_TYPES.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
              </select>
            )}
          </FormField>
          <FormField {...field("difficulty")} label="Tezina">
            {(props) => (
              <select {...props} value={form.difficulty} onChange={onChange}>
                <option value="">Izaberite...</option>
                {DIFFICULTIES.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
              </select>
            )}
          </FormField>
        </div>

        <div className="field-row">
          <FormField {...field("season")} label="Sezona">
            {(props) => (
              <select {...props} value={form.season} onChange={onChange}>
                <option value="">Izaberite...</option>
                {SEASONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
              </select>
            )}
          </FormField>
          <FormField {...field("time_of_day")} label="Doba dana">
            {(props) => (
              <select {...props} value={form.time_of_day} onChange={onChange}>
                <option value="">Izaberite...</option>
                {TIMES_OF_DAY.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
              </select>
            )}
          </FormField>
        </div>

        <div className="field-row">
          <FormField
            {...field("trip_duration_hours")}
            label="Trajanje (sati)"
            hint={`Od ${LOCATION_LIMITS.durationHours.min} do ${LOCATION_LIMITS.durationHours.max}`}
          >
            {(props) => <input {...props} type="text" inputMode="numeric" value={form.trip_duration_hours} onChange={onChange} />}
          </FormField>
          <FormField
            {...field("recommended_anglers")}
            label="Preporuceni broj ribolovaca"
            hint={`Od ${LOCATION_LIMITS.anglers.min} do ${LOCATION_LIMITS.anglers.max}`}
          >
            {(props) => <input {...props} type="text" inputMode="numeric" value={form.recommended_anglers} onChange={onChange} />}
          </FormField>
        </div>

        <FormField {...field("equipment")} label="Oprema i mamci">
          {(props) => (
            <textarea {...props} rows={3} maxLength={LOCATION_LIMITS.text} value={form.equipment} onChange={onChange} />
          )}
        </FormField>
        <FormField {...field("technique")} label="Tehnika">
          {(props) => (
            <textarea {...props} rows={3} maxLength={LOCATION_LIMITS.text} value={form.technique} onChange={onChange} />
          )}
        </FormField>

        <fieldset className="check-group" aria-describedby={errors.species_ids ? "species-error" : undefined}>
          <legend>Ciljna riba (najmanje {LOCATION_LIMITS.species.min}, najvise {LOCATION_LIMITS.species.max})</legend>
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
                checked={form.species_ids.includes(s.id)}
                disabled={form.species_ids.length >= LOCATION_LIMITS.species.max && !form.species_ids.includes(s.id)}
                onChange={() => toggleSpecies(s.id)}
              />
              {s.name.charAt(0).toUpperCase() + s.name.slice(1)}
            </label>
          ))}
          {errors.species_ids && <p className="field-error" id="species-error">{errors.species_ids}</p>}
        </fieldset>

        <fieldset className="check-group">
          <legend>Oznake</legend>
          {LOCATION_TAGS.map((tag) => (
            <label key={tag.key} className="check">
              <input type="checkbox" name={tag.key} checked={form[tag.key]} onChange={onTagChange} />
              {tag.label}
            </label>
          ))}
        </fieldset>

        <FormField
          name="image"
          label="Slika"
          error={errors.image}
          hint={`JPEG, PNG, GIF ili WebP, najvise ${MAX_IMAGE_MB} MB.${isEdit && current.image_url ? " Izbor nove slike menja postojecu." : ""}`}
        >
          {(props) => <input {...props} type="file" accept={IMAGE_TYPES.join(",")} onChange={onImageChange} />}
        </FormField>
        {isEdit && current.image_url && !image && (
          <img className="location-image-preview" src={assetUrl(current.image_url)} alt="Trenutna slika lokacije" />
        )}

        <button type="submit" disabled={submitting}>
          {submitting ? "Cuvanje..." : isEdit ? "Sacuvaj izmene" : "Napravi lokaciju"}
        </button>
        <p className="auth-alt">
          <Link to={isEdit ? `/locations/${id}` : "/locations"}>Otkazi</Link>
        </p>
      </form>
    </section>
  );
}
