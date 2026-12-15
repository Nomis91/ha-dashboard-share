import {language,translator} from "./language.js";
const base = "/api/dashboard_share";
function labels(locale) {
  const t=translator(locale);
  const days=locale==="de"?["Mo","Di","Mi","Do","Fr","Sa","So"]:["Mon","Tue","Wed","Thu","Fri","Sat","Sun"];
  const modes={none:t("Nur ansehen","View only"),original:t("Karten im Original bearbeiten","Edit original cards")};
  return {t,days,modes};
}
function node(tag, text, cls = "") {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = cls;
  return el;
}
function btn(label, fn, cls = "secondary") {
  const el = node("button", label, cls);
  el.type = "button";
  el.onclick = fn;
  return el;
}
function tick(label, checked, onChange) {
  const el = node("label", "", "tick");
  const box = document.createElement("input");
  box.type = "checkbox";
  box.checked = checked;
  box.onchange = () => onChange(box.checked);
  el.append(box, node("span", label));
  return el;
}
class ShareAdmin extends HTMLElement {
  constructor() {
    super();
    this.root = this.attachShadow({mode:"open"});
    this.root.innerHTML = `
      <link rel="stylesheet" href="/api/dashboard_share/style.css">
      <div class="page">
        <header><ha-menu-button></ha-menu-button><strong>Dashboard Share</strong></header>
        <main><div id="notice" role="status"></div><section id="content"></section></main>
      </div>`;
    this.content = this.root.querySelector("#content");
    this.notice = this.root.querySelector("#notice");
  }
  set hass(value) {
    this._hass = value;
    this.root.querySelector("ha-menu-button").hass = value;
    if (!this.started) {
      this.started = true;
      this.locale=language(value.language);
      this.labels=labels(this.locale);
      this.list();
    }
  }
  async api(body) {
    try {
      return await this._hass.callApi("POST", "dashboard_share/admin", {...body,lang:this.locale});
    } catch (e) {
      this.notice.textContent = e.body?.message || e.message || this.labels.t("Anfrage fehlgeschlagen.","Request failed.");
      this.notice.scrollIntoView({block:"nearest"});
      return null;
    }
  }
  async list(message = "") {
    const {t,days,modes}=this.labels;
    this.notice.textContent = message;
    const result = await this.api({op:"list"});
    if (!result) {
      this.content.replaceChildren(btn(t("Erneut versuchen","Try again"), () => this.list()));
      return;
    }
    this.catalog = result.boards;
    this.zone = result.zone;
    this.content.innerHTML = `
      <div class="bar"><h1>${t("Freigaben","Shares")}</h1></div>
      <div class="card bar"><div><b>${t("Gastanmeldung","Guest sign-in")}</b><br><a target="_blank" rel="noopener noreferrer"></a></div></div>
      <h2>${t("Gastkonten","Guest accounts")}</h2>`;
    const link = this.content.querySelector("a");
    link.href = base + "/guest";
    link.textContent = link.href;
    link.parentElement.parentElement.append(btn(t("Link kopieren","Copy link"), async () => {
      try {
        await navigator.clipboard.writeText(link.href);
        this.notice.textContent = t("Gastlink kopiert.","Guest link copied.");
      } catch {
        this.notice.textContent = t("Bitte den Link manuell kopieren.","Please copy the link manually.");
      }
    }));
    this.content.querySelector(".bar").append(btn(t("+ Gastkonto","+ Guest account"), () => this.form(), "primary"));
    if (!result.users.length) this.content.append(node("p",t("Noch keine Freigaben. Lege ein Gastkonto an und wähle die sichtbaren Entitäten.","No shares yet. Create a guest account and select the available entities.")));
    for (const user of result.users) {
      const row = node("article","","card");
      const head = node("div","","bar");
      head.append(node("h3",user.username),node("span",user.active?t("Aktiviert","Enabled"):t("Gesperrt","Disabled"),user.active?"pill":"muted"));
      row.append(head,node("p",[user.first||t("Offen","Open"), t("bis","to"),user.last||t("offen","open"),"·",
        user.days.map(d=>days[d]).join(" "),user.start && user.start+"–"+user.end].join(" "),"muted"));
      for (const [key,g] of Object.entries(user.grants)) {
        row.append(node("p", [this.catalog[key]?.title || t("Dashboard entfernt","Dashboard removed"),g.entities.length+t(" Entitäten"," entities"),
          g.native?modes[g.edit]:t("Bestätigung erforderlich","Approval required"),g.details?t("Mit Details","With details"):t("Ohne Details","No details"),g.control?t("Steuerung erlaubt","Controls allowed"):"",g.history?t("24 h Verlauf","24 h history"):""].filter(Boolean).join(" · ")));
      }
      const actions = node("div","","actions");
      const change = async op => {
        if (op === "delete" && !confirm(t("Gastkonto ","Delete account ")+user.username+t(" und seine Freigaben löschen?"," and its shares?"))) return;
        if (await this.api({op, username:user.username,version:user.version})) this.list(t("Änderung gespeichert.","Changes saved."));
      };
      actions.append(btn(t("Bearbeiten","Edit"),()=>this.form(user)));
      if (user.active) actions.append(btn(t("Sperren","Disable"),()=>change("disable")));
      actions.append(btn(t("Löschen","Delete"),()=>change("delete"),"danger"));
      row.append(actions);
      this.content.append(row);
    }
  }
  form(user) {
    const {t,days,modes}=this.labels;
    this.notice.textContent = "";
    this.content.innerHTML = `
      <form>
        <div class="bar"><h1></h1></div>
        <section class="card">
          <div class="fields">
            <label>${t("Benutzername","Username")}<input name="username" required minlength="2" maxlength="48" autocomplete="off"></label>
            <label>${t("Kennwort","Password")}<input name="password" type="password" minlength="12" maxlength="256" placeholder="${t('Mindestens 12 Zeichen','At least 12 characters')}" autocomplete="new-password"></label>
          </div>
          <label class="tick"><input name="active" type="checkbox">${t("Konto aktiviert","Account enabled")}</label>
        </section>
        <section class="card">
          <h2>${t("Zugriffszeiten","Access times")}</h2>
          <p class="muted"></p>
          <div class="fields">
            <label>${t("Ab Datum","Start date")}<input name="first" type="date"></label>
            <label>${t("Bis einschließlich","End date (inclusive)")}<input name="last" type="date"></label>
            <label>${t("Von","From")}<input name="start" type="time"></label>
            <label>${t("Bis (exklusiv)","Until (exclusive)")}<input name="end" type="time"></label>
          </div>
          <div class="actions days"></div>
          <label>${t("Sitzungsdauer in Minuten","Session length in minutes")}<input type="number" name="minutes" min="1" max="1440" required></label>
        </section>
        <h2>${t("Dashboards und Rechte","Dashboards and permissions")}</h2>
        <p>${t("Gäste erhalten die gesamte Originalkonfiguration einschließlich verborgener Ansichten, Links, Kartentexte und späterer Änderungen. Prüfe sie vorab auf vertrauliche Inhalte. Die Entitätsauswahl begrenzt nur Live-Daten und erlaubte Aktionen.","Guests receive the entire original configuration including hidden views, links, card text and future changes. Check for private content first. The entity selection limits only live data and permitted actions.")}</p>
        <div class="boards"></div>
        <div class="actions"><button type="submit" class="primary">${t("Speichern","Save")}</button></div>
      </form>`;
    const form = this.content.querySelector("form");
    const fields = form.elements;
    form.querySelector("h1").textContent = user ? t("Konto bearbeiten","Edit account") : t("Neues Gastkonto","New guest account");
    form.querySelector(".bar").append(btn(t("Abbrechen","Cancel"),()=>this.list()));
    form.querySelector(".muted").textContent = t("Zeitzone ","Time zone ")+this.zone+t(". Leere Felder lassen den Zeitraum offen. Bei Nachtzeiten zählt der Starttag. Das Enddatum gilt auch nachts.",". Blank fields leave the period open. Overnight access uses the starting weekday. The end date still applies.");
    for (const name of ["username","first","last","start","end"]) fields[name].value = user?.[name] || "";
    fields.username.readOnly = !!user;
    fields.password.required = !user;
    if (user) fields.password.placeholder = t("Leer lassen zum Beibehalten","Leave blank to keep current password");
    fields.active.checked = user?.active ?? true;
    fields.minutes.value = user?.minutes ?? 60;
    const selected = new Set(user?.days || [0,1,2,3,4,5,6]);
    days.forEach((day,i)=>form.querySelector(".days").append(tick(day,selected.has(i),on=>on?selected.add(i):selected.delete(i))));
    const grants = new Map();
    const boards = form.querySelector(".boards");
    if (!Object.keys(this.catalog).length) boards.append(node("p",t("Keine Lovelace-Dashboards gefunden.","No Lovelace dashboards found.")));
    for (const key of new Set([...Object.keys(user?.grants || {}), ...Object.keys(this.catalog)])) {
      const old = user?.grants[key];
      const board = this.catalog[key];
      const card = node("article","","card");
      const choices = node("div","");
      const toggle = async on => {
        choices.replaceChildren();
        grants.delete(key);
        if (!on) return;
        grants.set(key,null);
        const pending = node("p",t("Entitäten werden geladen …","Loading entities …"));
        choices.append(pending);
        const data = board && await this.api({op:"preview",board:key});
        if (!choices.contains(pending)) return;
        if (!data) {
          pending.textContent = t("Kein Inhalt verfügbar. Dashboard abwählen oder gespeicherte Entitätskarten prüfen.","Dashboard unavailable. Check its configuration or deselect it.");
          return;
        }
        const available = new Set(data.items.map(i=>i.entity));
        const ids = new Set((old?.entities || []).filter(id=>available.has(id)));
        const attributes=Object.fromEntries(data.items.map(item=>[item.entity,
          new Set((old?.attributes?.[item.entity]||[]).filter(key=>item.attributes.includes(key)))]));
        const grant = {attributes,edit:old?.edit==="original"?"original":"none",native:!!old?.native,history:!!old?.history,control:!!old?.control,details:old?.details || false,ids};
        grants.set(key,grant);
        const access = node("label",t("Bearbeitungsrecht","Editing permission"));
        const mode = document.createElement("select");
        for (const [value,name] of Object.entries(modes)) {
          if (value !== "original" || (board.storage && data.items.some(i=>i.editable))) mode.add(new Option(name,value));
        }
        mode.value = grant.edit;
        const hint = node("p","","muted");
        mode.onchange = () => {
          grant.edit = mode.value || "none";
          mode.value = grant.edit;
          hint.textContent = {
            none:t("Gäste können das Dashboard ansehen.","Guests can view the dashboard."),
            original:t("Achtung! Gäste dürfen ausgewählte ✎-Karten im Original für alle umbenennen und benachbarte ✎-Karten tauschen.","Guests can rename selected ✎ cards and swap adjacent ✎ cards on the original for everyone.")
          }[grant.edit];
        };
        mode.onchange();
        access.append(mode);
        choices.replaceChildren(tick(t("Vollständige Lovelace-Konfiguration freigeben","Share complete Lovelace configuration"),grant.native,v=>grant.native=v),access,hint,
          tick(t("Verlauf der letzten 24 Stunden anzeigen","Show history for the last 24 hours"),grant.history,v=>grant.history=v),
          tick(t("Schalten und Lichtsteuerung sowie Zahlen- und Auswahlhelfer erlauben","Allow switching, light controls, number and select helpers"),grant.control,v=>grant.control=v),
          tick(t("Entitäten anklickbar · Details anzeigen","Clickable entities · Show details"),grant.details,v=>grant.details=v));
        if (old && old.entities.length!==ids.size) choices.append(node("p",t("Nicht mehr verfügbare Entitäten entfallen beim Speichern.","Unavailable entities will be removed on save.")));
        const counter = node("b","");
        const update = () => counter.textContent = ids.size+t(" von "," of ")+available.size+t(" ausgewählt"," selected");
        const all = node("div","","bar");
        const rows = node("div","","rows");
        function render() {
          rows.replaceChildren();
          for (const item of data.items) {
            const extra=document.createElement("details");
            extra.hidden=!ids.has(item.entity);
            const selectedAttributes=attributes[item.entity];
            extra.append(node("summary",t("Zusätzliche Attribute","Additional attributes")));
            extra.append(node("p",t("Nur benötigte Werte freigeben. Sie sind auch bei ausgeschaltetem Detaildialog einsehbar.","Approve only required fields. Guests can inspect them even when the detail dialog is disabled."),"muted"));
            for(const key of item.attributes) extra.append(tick(key,selectedAttributes.has(key),checked=>{
              if(checked) selectedAttributes.add(key); else selectedAttributes.delete(key);
            }));
            rows.append(tick(item.view+" · "+item.name+" ("+item.entity+")"+(item.editable && board.storage?" ✎":""),ids.has(item.entity),v=>{
              if (v) ids.add(item.entity); else ids.delete(item.entity);
              extra.hidden=!v;
              update();
            }));
            if(item.attributes.length) rows.append(extra);
          }
          update();
        }
        all.append(counter,btn(t("Alle / keine","All / none"),()=>{
          if (ids.size === available.size) ids.clear();
          else available.forEach(id=>ids.add(id));
          render();
        }));
        choices.append(all,rows);
        render();
      };
      card.append(tick(board?.title || t("Dashboard entfernt","Dashboard removed"),!!old,toggle),choices);
      boards.append(card);
      if (old) toggle(true);
    }
    form.onsubmit = async ev => {
      ev.preventDefault();
      if (!grants.size || [...grants.values()].some(g=>!g?.native)) {
        this.notice.textContent = t("Wähle mindestens ein Dashboard und bestätige jede vollständige Freigabe.","Choose at least one dashboard and confirm each full configuration share.");
        this.notice.scrollIntoView();
        return;
      }
      const body = {op:"save",version:user?.version, ...Object.fromEntries(new FormData(form)),
        minutes:Number(fields.minutes.value),active:fields.active.checked,days:[...selected].sort(),
        grants:Object.fromEntries([...grants].map(([key,g])=>[key,{native:g.native,history:g.history,control:g.control,details:g.details,edit:g.edit,attributes:Object.fromEntries([...g.ids].filter(id=>g.attributes[id].size).map(id=>[id,[...g.attributes[id]]])),entities:[...g.ids]}]))};
      const submit = form.querySelector("[type=submit]");
      submit.disabled = true;
      if (await this.api(body)) await this.list(t("Gespeichert. Bisherige Sitzungen dieses Kontos wurden beendet.","Saved. All previous sessions for this account have ended."));
      submit.disabled = false;
    };
    this.content.scrollIntoView();
  }
}
if (!customElements.get("dashboard-share-admin")) customElements.define("dashboard-share-admin",ShareAdmin);
