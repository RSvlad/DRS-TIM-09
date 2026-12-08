import { useCallback, useEffect, useState } from "react";

const STORAGE_KEY = "theme";

function readTheme() {
  return document.documentElement.dataset.theme === "dark" ? "dark" : "light";
}

/**
 * const { theme, toggleTheme } = useTheme(); tema se postavlja kao data-theme na <html>.
 * U localStorage se upisuje samo kada korisnik klikne, ne pri ucitavanju.
 */
export function useTheme() {
  const [theme, setTheme] = useState(readTheme);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  const toggleTheme = useCallback(() => {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // localStorage nedostupan (npr. privatni rezim): tema vazi samo do osvezavanja.
    }
  }, [theme]);

  return { theme, toggleTheme };
}
