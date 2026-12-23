import { useEffect, useState } from "react";
import api from "../../services/api";
import { formatDay } from "../../services/locations";

const POLL_MS = 2000;
const MAX_POLL_ATTEMPTS = 15;
// Obe usluge traze navodjenje izvora.
const SOURCES = {
  "open-meteo": { name: "Open-Meteo", url: "https://open-meteo.com" },
  "met-norway": { name: "MET Norway", url: "https://api.met.no" },
};
const DIRECTIONS = ["severa", "severoistoka", "istoka", "jugoistoka", "juga", "jugozapada", "zapada", "severozapada"];

function windDirection(degrees) {
  if (degrees == null || !Number.isFinite(degrees)) return "nije dostupno";
  return `${DIRECTIONS[Math.round(degrees / 45) % 8]} (${Math.round(degrees)}°)`;
}

function metric(value, unit) {
  return value == null ? "nije dostupno" : `${String(value).replace(".", ",")} ${unit}`;
}

function ScoreSummary({ item }) {
  if (!item) return <p>Ocena nije dostupna za ovaj dan.</p>;
  if (item.score == null) return <p>{item.recommendation}</p>;
  return (
    <>
      <p><strong>{item.score}/100 · {item.category}</strong></p>
      <p>{item.recommendation}</p>
    </>
  );
}

/** Prognoza i ocena lokacije. API i worker greske ostaju unutar ove kartice. */
export default function WeatherForecast({ locationId }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    let timer;
    let pollAttempts = 0;
    let hasForecast = false;
    setData(null);
    setError(null);

    const load = async () => {
      try {
        const response = await api.get(`/locations/${locationId}/forecast`);
        if (cancelled) return;
        setData(response.data);
        setError(null);
        hasForecast = response.data.available;
        if (hasForecast && ["queued", "running"].includes(response.data.score_status)) {
          schedulePoll();
        }
      } catch (err) {
        if (cancelled) return;
        if (hasForecast) schedulePoll();
        else setError(err.message || "Prognoza trenutno nije dostupna.");
      }
    };
    const schedulePoll = () => {
      if (cancelled) return;
      if (pollAttempts >= MAX_POLL_ATTEMPTS) {
        setData((current) => current ? {
          ...current,
          score_status: "unavailable",
          score_message: "Ocena ribolova trenutno nije dostupna.",
        } : current);
        return;
      }
      pollAttempts += 1;
      timer = window.setTimeout(load, POLL_MS);
    };
    load();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [locationId, attempt]);

  const retry = () => setAttempt((value) => value + 1);
  const forecast = data?.forecast;
  const forecastDays = forecast?.daily || [];
  const todayDate = forecast?.timezone ? dateInTimezone(forecast.timezone) : new Date().toISOString().slice(0, 10);
  const today = forecastDays.find((day) => day.date === todayDate);
  const visibleDays = forecastDays.filter((day) => day.date >= todayDate);
  const todayScore = data?.scores?.find((item) => item.date === today?.date);

  return (
    <section className="card weather-forecast" aria-labelledby="weather-title">
      <h2 id="weather-title">Prognoza</h2>
      {error && <p role="alert">{error} <button type="button" onClick={retry}>Pokusaj ponovo</button></p>}
      {!data && !error && <p>Ucitavanje prognoze...</p>}
      {data && !data.available && (
        <p role="status">{data.message || "Prognoza trenutno nije dostupna."} <button type="button" onClick={retry}>Pokusaj ponovo</button></p>
      )}
      {data?.available && (
        <>
          {data.stale && <p className="weather-stale" role="status">{data.message || "Podatak mozda nije aktuelan."}</p>}
          <dl className="location-facts">
            <dt>Trenutna temperatura</dt>
            <dd>{metric(forecast.current.temperature, forecast.units.temperature)}</dd>
            <dt>Vetar</dt>
            <dd>{metric(forecast.current.wind_speed, forecast.units.wind_speed)}, {windDirection(forecast.current.wind_direction)}</dd>
            <dt>Pritisak</dt>
            <dd>{metric(forecast.current.pressure, forecast.units.pressure)}</dd>
          </dl>

          <section className="weather-score" aria-label="Danasnja ocena ribolova">
            <h3>Danasnja ocena povoljnosti</h3>
            {data.score_status === "queued" || data.score_status === "running" ? (
              <p>Ocena se izracunava...</p>
            ) : data.score_status === "unavailable" ? (
              <p role="status">{data.score_message || "Ocena ribolova trenutno nije dostupna."}</p>
            ) : (
              <ScoreSummary item={todayScore} />
            )}
          </section>

          <h3>Prognoza po danima</h3>
          <div className="weather-days">
            {visibleDays.length === 0 && <p role="status">Prognoza za naredne dane nije dostupna.</p>}
            {visibleDays.map((day) => {
              const score = data.scores?.find((item) => item.date === day.date);
              return (
                <article className="weather-day" key={day.date}>
                  <h4>{formatDay(day.date)}</h4>
                  <p>Temperatura: {metric(day.temperature_min, forecast.units.temperature)} do {metric(day.temperature_max, forecast.units.temperature)}</p>
                  <p>Vetar: {metric(day.wind_speed_max, forecast.units.wind_speed)}, {windDirection(day.wind_direction)}</p>
                  <p>Pritisak: {metric(day.pressure, forecast.units.pressure)}</p>
                  {score ? <ScoreSummary item={score} /> : ["queued", "running"].includes(data.score_status)
                    ? <p>Ocena se izracunava...</p>
                    : <ScoreSummary item={null} />}
                </article>
              );
            })}
          </div>
          {SOURCES[forecast.source] && (
            <p className="field-hint">
              Izvor podataka: <a href={SOURCES[forecast.source].url} target="_blank" rel="noreferrer">{SOURCES[forecast.source].name}</a> (CC BY 4.0).
            </p>
          )}
          {forecast.fetched_at && (
            <p className="field-hint">
              Podatak preuzet {new Date(forecast.fetched_at).toLocaleString("sr-Latn-RS")}.
            </p>
          )}
        </>
      )}
    </section>
  );
}

function dateInTimezone(timeZone) {
  try {
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).formatToParts(new Date());
    const values = Object.fromEntries(parts.map(({ type, value }) => [type, value]));
    return `${values.year}-${values.month}-${values.day}`;
  } catch {
    return new Date().toISOString().slice(0, 10);
  }
}
