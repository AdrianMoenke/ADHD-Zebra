// frontend/src/i18n/LanguageContext.tsx

import React, { createContext, useContext, useState, useCallback } from "react";
import { translations, type UILanguage, type ZeugnisLanguage, type Translations } from "./translations";

interface LanguageContextValue {
  uiLang: UILanguage;
  zeugnisLang: ZeugnisLanguage;
  t: Translations;
  setUiLang: (lang: UILanguage) => void;
  setZeugnisLang: (lang: ZeugnisLanguage) => void;
}

const LanguageContext = createContext<LanguageContextValue | null>(null);

export const LanguageProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  // Try to get saved language from localStorage, default to German
  const [uiLang, setUiLangState] = useState<UILanguage>(() => {
    const saved = localStorage.getItem("zebra-ui-lang");
    return (saved === "en" || saved === "de") ? saved : "de";
  });

  const [zeugnisLang, setZeugnisLangState] = useState<ZeugnisLanguage>("de");

  const setUiLang = useCallback((lang: UILanguage) => {
    setUiLangState(lang);
    localStorage.setItem("zebra-ui-lang", lang);
  }, []);

  const setZeugnisLang = useCallback((lang: ZeugnisLanguage) => {
    setZeugnisLangState(lang);
  }, []);

  const t = translations[uiLang];

  return (
    <LanguageContext.Provider value={{ uiLang, zeugnisLang, t, setUiLang, setZeugnisLang }}>
      {children}
    </LanguageContext.Provider>
  );
};

export const useLanguage = (): LanguageContextValue => {
  const context = useContext(LanguageContext);
  if (!context) {
    throw new Error("useLanguage must be used within a LanguageProvider");
  }
  return context;
};

export const useTranslation = () => {
  const { t } = useLanguage();
  return t;
};

