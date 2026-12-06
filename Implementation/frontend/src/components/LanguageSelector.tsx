// frontend/src/components/LanguageSelector.tsx

import React from "react";
import { useLanguage, type UILanguage, type ZeugnisLanguage } from "../i18n";

export const LanguageSelector: React.FC = () => {
  const { uiLang, zeugnisLang, t, setUiLang, setZeugnisLang } = useLanguage();

  return (
    <div className="flex items-center gap-4 p-3 bg-slate-100 rounded-xl text-sm">
      <span className="font-medium text-slate-700">🌐</span>
      
      {/* UI Language */}
      <div className="flex items-center gap-2">
        <label className="text-xs text-slate-600">{t.uiLanguage}:</label>
        <select
          value={uiLang}
          onChange={(e) => setUiLang(e.target.value as UILanguage)}
          className="border rounded px-2 py-1 text-xs bg-white"
        >
          <option value="de">{t.german}</option>
          <option value="en">{t.english}</option>
        </select>
      </div>

      <div className="border-l border-slate-300 h-6" />

      {/* Zeugnis Language */}
      <div className="flex items-center gap-2">
        <label className="text-xs text-slate-600">{t.zeugnisLanguage}:</label>
        <select
          value={zeugnisLang}
          onChange={(e) => setZeugnisLang(e.target.value as ZeugnisLanguage)}
          className="border rounded px-2 py-1 text-xs bg-white"
          title="Only German available for school reports"
        >
          <option value="de">{t.german}</option>
          {/* Only German available for Zeugnis */}
        </select>
      </div>
    </div>
  );
};

