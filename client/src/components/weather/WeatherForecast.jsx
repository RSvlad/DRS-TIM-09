/**
 * MESTO ZA PROGNOZU (#34, eksercina). Privremena komponenta: zameniti stvarnom, koja sama dohvata prognozu
 * i sama prikazuje ucitavanje/gresku, da ostatak stranice lokacije radi i kad prognoza ne radi.
 * Props: locationId, lat, lon.
 */
export default function WeatherForecast({ locationId, lat, lon }) {
  return (
    <section className="card placeholder-card" aria-labelledby="weather-title">
      <h2 id="weather-title">Prognoza</h2>
      <p className="field-hint">Prognoza povoljnosti ribolova stize uskoro (zadatak #34).</p>
    </section>
  );
}