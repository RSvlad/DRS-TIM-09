import { useState } from "react";
import FormField from "../FormField";
import { useSpecies } from "../../hooks/useSpecies";
import api from "../../services/api";
import { todayIso } from "../../services/validation";

const emptyForm = () => ({ species_id: "", weight_kg: "", length_cm: "", caught_at: todayIso() });

export default function CatchEntryForm({ locationId, onCreated }) {
  const { species, error: speciesError, retry } = useSpecies();
  const [form, setForm] = useState(emptyForm);
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);

  const change = (event) => {
    const { name, value } = event.target;
    setForm((current) => ({ ...current, [name]: value }));
    setErrors((current) => ({ ...current, [name]: null, general: null }));
  };

  const submit = async (event) => {
    event.preventDefault();
    const next = {};
    if (!form.species_id) next.species_id = "Izaberite vrstu ribe.";
    for (const field of ["weight_kg", "length_cm"]) {
      if (!Number.isFinite(Number(form[field])) || Number(form[field]) <= 0) next[field] = "Unesite pozitivan broj.";
    }
    if (!form.caught_at || form.caught_at > todayIso()) next.caught_at = "Unesite datum koji nije u buducnosti.";
    setErrors(next);
    if (Object.keys(next).length) return;
    setBusy(true);
    try {
      await api.post("/catches", {
        location_id: Number(locationId),
        species_id: Number(form.species_id),
        weight_kg: Number(form.weight_kg),
        length_cm: Number(form.length_cm),
        caught_at: form.caught_at,
      });
      setForm(emptyForm());
      onCreated();
    } catch (err) {
      setErrors({ ...err.details, general: err.message || "Ulov nije sacuvan." });
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} noValidate>
      {speciesError && <p role="alert">Vrste riba nisu dostupne. <button type="button" onClick={retry}>Pokusaj ponovo</button></p>}
      <FormField name="catch-species" label="Vrsta ribe" error={errors.species_id}>
        {(props) => (
          <select {...props} name="species_id" value={form.species_id} onChange={change}>
            <option value="">Izaberite vrstu</option>
            {species.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select>
        )}
      </FormField>
      {[
        ["weight_kg", "Tezina (kg)"],
        ["length_cm", "Duzina (cm)"],
      ].map(([name, label]) => (
        <FormField key={name} name={`catch-${name}`} label={label} error={errors[name]}>
          {(props) => <input {...props} name={name} type="number" min="0" step="any" value={form[name]} onChange={change} />}
        </FormField>
      ))}
      <FormField name="catch-date" label="Datum ulova" error={errors.caught_at}>
        {(props) => <input {...props} name="caught_at" type="date" max={todayIso()} value={form.caught_at} onChange={change} />}
      </FormField>
      {errors.general && <p role="alert">{errors.general}</p>}
      <button type="submit" disabled={busy || Boolean(speciesError)}>{busy ? "Cuvanje..." : "Zabelezi ulov"}</button>
    </form>
  );
}
