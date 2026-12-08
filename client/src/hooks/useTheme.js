import { useCallback, useEffect, useState } from "react";

const STORAGE_KEY = "theme";

function readTheme() {
  return document.documentElement.dataset.theme === "dark" ? "dark" : "light";
}

/** const { theme, toggleTheme } = useTheme(); tema se cuva u localStorage i postavlja kao data-theme na <html>. */
export function useTheme() {
  const [theme, setTheme] = useState(readTheme);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem(STORAGE_KEY, theme);
    } catch {
      // localStorage nedostupan (npr. privatni rezim): tema vazi samo do osvezavanja.
    }
  }, [theme]);

  const toggleTheme = useCallback(() => {
    setTheme((t) => (t === "dark" ? "light" : "dark"));
  }, []);

  return { theme, toggleTheme };
}
