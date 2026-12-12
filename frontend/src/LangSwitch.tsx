import { LANGS, getLang, setLang, t, type Lang } from "./i18n";

/** Selector de idioma (ES / EN). Cambiarlo recarga la vista con los textos del otro idioma. */
export default function LangSwitch({ className = "" }: { className?: string }) {
  return (
    <div className={`langswitch ${className}`} role="group" aria-label={t("Idioma")}>
      {LANGS.map((l) => (
        <button key={l.code} className={getLang() === l.code ? "on" : ""} aria-pressed={getLang() === l.code} title={l.label}
                onClick={() => setLang(l.code as Lang)}>{l.short}</button>
      ))}
    </div>
  );
}
