export const language = value => String(value||navigator.language).toLowerCase().startsWith("de")?"de":"en";
export const translator = locale => (de,en)=>locale==="de"?de:en;
