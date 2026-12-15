const base = "/api/dashboard_share";
const days = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"];
const modes = {
  none: "Nur ansehen",
  guest: "Gastansicht bearbeiten",
  original: "Karten im Original bearbeiten",
};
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
      this.list();
    }
  }
  async api(body) {
    try {
      return await this._hass.callApi("POST", "dashboard_share/admin", body);
    } catch (e) {
      this.notice.textContent = e.body?.message || e.message || "Anfrage fehlgeschlagen.";
      this.notice.scrollIntoView({block:"nearest"});
      return null;
    }
  }
  async list(message = "") {
    this.notice.textContent = message;
    const result = await this.api({op:"list"});
    if (!result) {
      this.content.replaceChildren(btn("Erneut versuchen", () => this.list()));
      return;
    }
    this.catalog = result.boards;
    this.zone = result.zone;
    this.content.innerHTML = `
      <div class="bar"><h1>Freigaben</h1></div>
      <div class="card bar"><div><b>Gastanmeldung</b><br><a target="_blank" rel="noopener noreferrer"></a></div></div>
      <h2>Gastkonten</h2>`;
    const link = this.content.querySelector("a");
    link.href = base + "/guest";
    link.textContent = link.href;
    link.parentElement.parentElement.append(btn("Link kopieren", async () => {
      try {
        await navigator.clipboard.writeText(link.href);
        this.notice.textContent = "Gastlink kopiert.";
      } catch {
        this.notice.textContent = "Bitte den Link manuell kopieren.";
      }
    }));
    this.content.querySelector(".bar").append(btn("+ Gastkonto", () => this.form(), "primary"));
    if (!result.users.length) this.content.append(node("p","Noch keine Freigaben. Lege ein Gastkonto an und wähle die sichtbaren Entitäten."));
    for (const user of result.users) {
      const row = node("article","","card");
      const head = node("div","","bar");
      head.append(node("h3",user.username),node("span",user.active?"Aktiviert":"Gesperrt",user.active?"pill":"muted"));
      row.append(head,node("p",[user.first||"Offen", "bis",user.last||"offen","·",
        user.days.map(d=>days[d]).join(" "),user.start && user.start+"–"+user.end].join(" "),"muted"));
      for (const [key,g] of Object.entries(user.grants)) {
        row.append(node("p", [this.catalog[key]?.title || "Dashboard entfernt",g.entities.length+" Entitäten",
          modes[g.edit],g.details?"Mit Details":"Ohne Details"].join(" · ")));
      }
      const actions = node("div","","actions");
      const change = async op => {
        if (op === "delete" && !confirm("Gastkonto "+user.username+" und seine Freigaben löschen?")) return;
        if (await this.api({op, username:user.username,version:user.version})) this.list("Änderung gespeichert.");
      };
      actions.append(btn("Bearbeiten",()=>this.form(user)));
      if (user.active) actions.append(btn("Sperren",()=>change("disable")));
      actions.append(btn("Löschen",()=>change("delete"),"danger"));
      row.append(actions);
      this.content.append(row);
    }
  }
  form(user) {
    this.notice.textContent = "";
    this.content.innerHTML = `
      <form>
        <div class="bar"><h1></h1></div>
        <section class="card">
          <div class="fields">
            <label>Benutzername<input name="username" required minlength="2" maxlength="48" autocomplete="off"></label>
            <label>Kennwort<input name="password" type="password" minlength="12" maxlength="256" placeholder="Mindestens 12 Zeichen" autocomplete="new-password"></label>
          </div>
          <label class="tick"><input name="active" type="checkbox">Konto aktiviert</label>
        </section>
        <section class="card">
          <h2>Zugriffszeiten</h2>
          <p class="muted"></p>
          <div class="fields">
            <label>Ab Datum<input name="first" type="date"></label>
            <label>Bis einschließlich<input name="last" type="date"></label>
            <label>Von<input name="start" type="time"></label>
            <label>Bis (exklusiv)<input name="end" type="time"></label>
          </div>
          <div class="actions days"></div>
          <label>Sitzungsdauer in Minuten<input type="number" name="minutes" min="1" max="1440" required></label>
        </section>
        <h2>Dashboards und Rechte</h2>
        <p>Wähle die sichtbaren Entitäten bewusst aus. Gäste sehen Live-Werte in einer eigenen Kachelansicht. Auch einfache Zustände können persönliche Daten enthalten.</p>
        <div class="boards"></div>
        <div class="actions"><button type="submit" class="primary">Speichern</button></div>
      </form>`;
    const form = this.content.querySelector("form");
    const fields = form.elements;
    form.querySelector("h1").textContent = user ? "Konto bearbeiten" : "Neues Gastkonto";
    form.querySelector(".bar").append(btn("Abbrechen",()=>this.list()));
    form.querySelector(".muted").textContent = "Zeitzone "+this.zone+". Leere Felder lassen den Zeitraum offen. Bei Nachtzeiten zählt der Starttag. Das Enddatum gilt auch nachts.";
    for (const name of ["username","first","last","start","end"]) fields[name].value = user?.[name] || "";
    fields.username.readOnly = !!user;
    fields.password.required = !user;
    if (user) fields.password.placeholder = "Leer lassen zum Beibehalten";
    fields.active.checked = user?.active ?? true;
    fields.minutes.value = user?.minutes ?? 60;
    const selected = new Set(user?.days || [0,1,2,3,4,5,6]);
    days.forEach((day,i)=>form.querySelector(".days").append(tick(day,selected.has(i),on=>on?selected.add(i):selected.delete(i))));
    const grants = new Map();
    const boards = form.querySelector(".boards");
    if (!Object.keys(this.catalog).length) boards.append(node("p","Keine Lovelace-Dashboards gefunden."));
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
        const pending = node("p","Entitäten werden geladen …");
        choices.append(pending);
        const data = board && await this.api({op:"preview",board:key});
        if (!choices.contains(pending)) return;
        if (!data || !data.items.length) {
          pending.textContent = "Kein Inhalt verfügbar. Dashboard abwählen oder gespeicherte Entitätskarten prüfen.";
          return;
        }
        const available = new Set(data.items.map(i=>i.entity));
        const ids = new Set((old?.entities || []).filter(id=>available.has(id)));
        const grant = {edit:old?.edit || "none",details:old?.details || false,ids};
        grants.set(key,grant);
        const access = node("label","Bearbeitungsrecht");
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
            none:"Gäste können das Dashboard ansehen.",
            guest:"Eigene Namen und Reihenfolge gelten nur für dieses Konto.",
            original:"Achtung! Gäste dürfen ausgewählte ✎-Karten im Original für alle umbenennen und benachbarte ✎-Karten tauschen."
          }[grant.edit];
        };
        mode.onchange();
        access.append(mode);
        choices.replaceChildren(access,hint,tick("Entitäten anklickbar · Details anzeigen",grant.details,v=>grant.details=v));
        if (old && old.entities.length!==ids.size) choices.append(node("p","Nicht mehr verfügbare Entitäten entfallen beim Speichern."));
        const counter = node("b","");
        const update = () => counter.textContent = ids.size+" von "+available.size+" ausgewählt";
        const all = node("div","","bar");
        const rows = node("div","","rows");
        function render() {
          rows.replaceChildren();
          for (const item of data.items) {
            rows.append(tick(item.view+" · "+item.name+" ("+item.entity+")"+(item.editable && board.storage?" ✎":""),ids.has(item.entity),v=>{
              if (v) ids.add(item.entity); else ids.delete(item.entity);
              update();
            }));
          }
          update();
        }
        all.append(counter,btn("Alle / keine",()=>{
          if (ids.size === available.size) ids.clear();
          else available.forEach(id=>ids.add(id));
          render();
        }));
        choices.append(all,rows);
        render();
      };
      card.append(tick(board?.title || "Dashboard entfernt",!!old,toggle),choices);
      boards.append(card);
      if (old) toggle(true);
    }
    form.onsubmit = async ev => {
      ev.preventDefault();
      if ([...grants.values()].some(g=>!g?.ids.size)) {
        this.notice.textContent = "Für jedes gewählte Dashboard mindestens eine Entität auswählen.";
        this.notice.scrollIntoView();
        return;
      }
      const body = {op:"save",version:user?.version, ...Object.fromEntries(new FormData(form)),
        minutes:Number(fields.minutes.value),active:fields.active.checked,days:[...selected].sort(),
        grants:Object.fromEntries([...grants].map(([key,g])=>[key,{details:g.details,edit:g.edit,entities:[...g.ids]}]))};
      const submit = form.querySelector("[type=submit]");
      submit.disabled = true;
      if (await this.api(body)) await this.list("Gespeichert. Bisherige Sitzungen dieses Kontos wurden beendet.");
      submit.disabled = false;
    };
    this.content.scrollIntoView();
  }
}
if (!customElements.get("dashboard-share-admin")) customElements.define("dashboard-share-admin",ShareAdmin);
