// frontend/src/utils/useDevMode.ts
import { useEffect, useState } from "react";

const STORAGE_KEY = "zebra-dev-mode";

function readStoredDevMode(): boolean {
  if (typeof window === "undefined") return false;
  return window.localStorage.getItem(STORAGE_KEY) === "true";
}

export function useDevMode() {
  const [isDevMode, setIsDevMode] = useState(readStoredDevMode);

  useEffect(() => {
    if (typeof window === "undefined") return;
    window.localStorage.setItem(STORAGE_KEY, String(isDevMode));
  }, [isDevMode]);

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      const key = event.key.toLowerCase();
      if ((event.ctrlKey || event.metaKey) && event.shiftKey && key === "d") {
        event.preventDefault();
        setIsDevMode((prev) => !prev);
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, []);

  return { isDevMode, setIsDevMode };
}
