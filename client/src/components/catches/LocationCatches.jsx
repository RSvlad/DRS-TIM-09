/**
 * MESTO ZA ULOVE (#28, eksercina). Privremena komponenta: zameniti stvarnom (rekord, lista i forma za ulov),
 * koja sama dohvata podatke i sama prikazuje ucitavanje/gresku. Props: locationId.
 */
export default function LocationCatches({ locationId }) {
  return (
    <section className="card placeholder-card" aria-labelledby="catches-title">
      <h2 id="catches-title">Ulovi</h2>
      <p className="field-hint">Rekordni ulov i lista ulova stizu uskoro (zadatak #28).</p>
    </section>
  );
}