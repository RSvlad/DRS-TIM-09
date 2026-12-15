import { useCallback, useEffect, useState } from "react";
import api from "../services/api";

/** Sifarnik vrsta riba (GET /locations/species) za filter i formu. `retry` ponovo ucitava posle greske. */
export function useSpecies() {
  const [species, setSpecies] = useState([]);
  const [error, setError] = useState(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    api
      .get("/locations/species")
      .then(({ data }) => {
        if (!cancelled) setSpecies(data.items);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  const retry = useCallback(() => {
    setError(null);
    setAttempt((n) => n + 1);
  }, []);

  return { species, error, retry };
}
