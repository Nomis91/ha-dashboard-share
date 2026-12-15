// Catalogs are supplied by the integration, never by a user-selected path.
const response = await fetch(new URL("./languages.json",import.meta.url), {
  credentials:"omit", cache:"no-store"
});
if (!response.ok) throw Error("Dashboard Share translations unavailable");
const catalogs = await response.json();
export const languages = Object.entries(catalogs).map(([code,c])=>[code,c.name]);
export function language(value) {
  if (typeof value !== "string") return "en";
  const tag=value.trim().replaceAll("_","-").toLowerCase();
  if (!/^[a-z]{2,3}(-[a-z0-9]{2,8})*$/.test(tag)) return "en";
  if (Object.hasOwn(catalogs,tag)) return tag;
  const base=tag.split("-")[0];
  return Object.hasOwn(catalogs,base)?base:"en";
}
export function translator(locale) {
  const ui=catalogs[language(locale)].ui;
  return (key,values={})=>(ui[key] || catalogs.en.ui[key] || key)
    .replace(/\{(\w+)\}/g,(match,field)=>values[field]??match);
}
