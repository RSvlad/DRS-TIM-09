import { useCallback, useEffect, useState } from "react";

const STORAGE_KEY = "script";

function readScript() {
  return document.documentElement.dataset.script === "cyrillic" ? "cyrillic" : "latin";
}

/**
 * const { script, toggleScript } = useScript(); pismo se postavlja kao data-script na <html>.
 * U localStorage se upisuje samo kada korisnik klikne, ne pri ucitavanju. Promena je samo na klijentu.
 */
export function useScript() {
  const [script, setScript] = useState(readScript);

  useEffect(() => {
    document.documentElement.dataset.script = script;
  }, [script]);

  const toggleScript = useCallback(() => {
    const next = script === "cyrillic" ? "latin" : "cyrillic";
    setScript(next);
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // localStorage nedostupan (npr. privatni rezim): pismo vazi samo do osvezavanja.
    }
  }, [script]);

  return { script, toggleScript };
}
