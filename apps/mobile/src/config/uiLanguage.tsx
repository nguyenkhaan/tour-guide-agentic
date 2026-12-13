import { createContext, useContext } from "react";

export type UiLanguage = "vi" | "en";
export const UiLanguageContext = createContext<{ language: UiLanguage; setLanguage: (language: UiLanguage) => void }>({ language: "vi", setLanguage: () => undefined });
export const useUiLanguage = () => useContext(UiLanguageContext);
