import {language,languages,translator} from "./language.js";
const base = "/api/dashboard_share";
function labels(locale) {
  const t=translator(locale);
  const days=Array.from({length:7},(_,i)=>new Intl.DateTimeFormat(locale,{weekday:"short",timeZone:"UTC"}).format(Date.UTC(2024,0,i+1)));
  const modes={none:t("view_only"),original:t("edit_original")};
  return {t,days,modes};
}
function node(tag, text, cls = "") {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = cls;
  return el;
}
function icon(name) {
  const el = document.createElement("ha-icon");
  el.setAttribute("icon","mdi:" + name);
  el.setAttribute("aria-hidden","true");
  return el;
}
function btn(label, fn, cls = "secondary", symbol) {
  const el = node("button", label, cls);
  el.type = "button";
  el.onclick = fn;
  if (symbol) el.prepend(icon(symbol));
  return el;
}
function searchField(label) {
  const input = document.createElement("input");
  input.type = "search";
  input.ariaLabel = input.placeholder = label;
  input.autocomplete = "off";
  input.onkeydown = ev => {
    if (ev.key==="Enter") ev.preventDefault();
  };
  return input;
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
        <header><ha-menu-button></ha-menu-button><img src="/api/dashboard_share/icon.png" alt="" width="36" height="36"><strong>Dashboard Share</strong></header>
        <main><div id="notice" role="status"></div><section id="content"></section></main>
      </div>`;
    this.content = this.root.querySelector("#content");
    this.notice = this.root.querySelector("#notice");
  }
  connectedCallback() {
    this.updateLinks=()=>this.refreshLinks();
    document.addEventListener("visibilitychange",this.updateLinks);
    this.linkTimer=setInterval(this.updateLinks,60000);
    this.updateLinks();
    // Home Assistant may assign hass before this module finishes loading.
    if (Object.hasOwn(this, "hass")) {
      const value = this.hass;
      delete this.hass;
      this.hass = value;
    }
  }
  disconnectedCallback() {
    clearInterval(this.linkTimer);
    document.removeEventListener("visibilitychange",this.updateLinks);
  }
  async refreshLinks() {
    const rows=this.content.querySelector(".guest-rows");
    if (!rows || document.hidden || this.loadingLinks) return;
    this.loadingLinks=true;
    try {
      const result=await this._hass.callApi("POST","dashboard_share/admin",{op:"origins",lang:this.locale});
      if (rows.isConnected) this.renderLinks(rows,result.origins);
    } catch {
      // Keep the last list during a reconnect. Retry on the next refresh.
    } finally {
      this.loadingLinks=false;
    }
  }
  set hass(value) {
    if (!value) return;
    this._hass = value;
    this.toggleAttribute("dark",!!value.themes?.darkMode);
    this.root.querySelector("ha-menu-button").hass = value;
    const locale=language(value.language);
    if (this.locale!==locale) {
      this.locale=locale;
      this.labels=labels(this.locale);
      this.refresh();
    }
  }
  refresh() {
    this.list().catch(()=>{
      this.notice.textContent = this.labels.t("failed");
      this.content.replaceChildren(btn(this.labels.t("retry"),()=>this.refresh()));
    });
  }
  async api(body) {
    try {
      return await this._hass.callApi("POST", "dashboard_share/admin", {...body,lang:this.locale});
    } catch (e) {
      this.notice.textContent = e.body?.message || e.message || this.labels.t("failed");
      this.notice.scrollIntoView({block:"nearest"});
      return null;
    }
  }
  async list(message = "", showLinks = false) {
    const {t}=this.labels;
    this.notice.textContent = message || t("loading");
    const result = await this.api({op:"list"});
    if (!result) {
      this.content.replaceChildren(btn(t("retry"), () => this.list("",showLinks)));
      return;
    }
    this.root.querySelector(".page").scrollTop = 0;
    this.notice.textContent = message;
    this.catalog = result.boards;
    this.zone = result.zone;
    const top = node("div","","bar");
    top.append(node("h1",t("shares")),btn(t("add_account"),()=>this.form(),"primary","plus"));
    const nav = node("nav","","views");
    const accounts = node("section","");
    const links = node("section","","card guest-links");
    const select = on => {
      accounts.hidden = on;
      links.hidden = !on;
      accountButton.setAttribute("aria-pressed",String(!on));
      linkButton.setAttribute("aria-pressed",String(on));
    };
    const accountButton = btn(t("accounts")+" ("+result.users.length+")",()=>select(false),"","account-group-outline");
    const linkButton = btn(t("links"),()=>select(true),"","link-variant");
    nav.append(accountButton,linkButton);
    links.append(node("h2",t("guest_link")),node("p",t("link_help"),"muted"));
    this.guestLinks(links,result.origins || []);
    this.content.replaceChildren(top,nav,accounts,links);
    select(showLinks);
    if (!result.users.length) {
      const intro = node("div","","card");
      intro.append(node("h2",t("empty")),node("p",t("intro")));
      accounts.append(intro);
      return;
    }

    const tools = node("div","","filters");
    const search = searchField(t("account_search"));
    search.value = this.query || "";
    const status = document.createElement("select");
    status.ariaLabel = t("account_filter");
    status.add(new Option(t("all_accounts"),"all"));
    status.add(new Option(t("enabled"),"enabled"));
    status.add(new Option(t("disabled"),"disabled"));
    status.add(new Option(t("has_sessions"),"sessions"));
    status.add(new Option(t("write_access"),"write"));
    const count = node("p","","muted");
    count.setAttribute("role","status");
    status.value = this.filterStatus || "all";
    tools.append(search,status,btn(t("refresh"),()=>this.list(),"secondary","refresh"));
    const rows = node("div","","card accounts");
    accounts.append(tools,count,rows);
    const entries = result.users.map(user=>{
      const row = this.accountRow(user);
      rows.append(row);
      const names = Object.keys(user.grants).map(key=>this.catalog[key]?.title);
      return {row,user,text:[user.username,...names].join(" ").toLowerCase()};
    });
    const filter = () => {
      this.query = search.value;
      this.filterStatus = status.value;
      const needle = search.value.trim().toLowerCase();
      let matches = 0;
      for (const {row,user,text} of entries) {
        const allowed = {
          all:true,enabled:user.active,disabled:!user.active,sessions:user.sessions>0,
          write:Object.values(user.grants).some(g=>g.control || g.edit==="original")
        };
        row.hidden = !allowed[status.value] || !text.includes(needle);
        if (!row.hidden) matches++;
      }
      rows.hidden = !matches;
      count.textContent = matches ? t("results",{count:matches,total:entries.length}) : t("no_results");
    };
    search.oninput = status.onchange = filter;
    filter();
  }
  accountRow(user) {
    const {t,days,modes}=this.labels;
    const row = node("article","","account");
    const head = node("div","","bar");
    const name = node("h3",user.username);
    name.prepend(icon("account-outline"));
    const state = node("span",user.active?t("enabled"):t("disabled"),user.active?"pill":"muted");
    head.append(name,state,node("span",t("sessions",{count:user.sessions ?? 0}),"muted session-count"));
    const range = user.first || user.last
      ? [user.first||t("open_from"),t("to"),user.last||t("open_until")].join(" ")
      : t("no_limit");
    const schedule = node("p",[range,user.days.length===7?t("daily"):user.days.map(d=>days[d]).join(" "),
      user.start ? user.start+"–"+user.end : t("all_day"),
      user.permanent?t("permanent"):t("minutes",{count:user.minutes})].join(" · "),"muted");
    schedule.prepend(icon("calendar-clock"));
    row.append(head,schedule);
    for (const [key,g] of Object.entries(user.grants)) {
      const summary = node("div","","grant-summary");
      const title = node("strong",this.catalog[key]?.title || t("removed"));
      const scope = g.tabs ? g.tabs.map(id=>id.slice(id.indexOf(":")+1)).join(", ") : t("whole");
      summary.append(title,node("span",[scope,t("entities",{count:g.entities.length})].join(" · "),"muted"));
      const rights = [!g.native?t("approval"):"",g.control?t("controls"):"",
        g.edit==="original"?modes.original:"",g.fp2?t("fp2_enabled"):"",
        g.details?t("details"):"",g.history?t("history"):""];
      const extras = Object.values(g.attributes || {}).reduce((sum,list)=>sum+list.length,0);
      if (extras) rights.push(t("attribute_count",{count:extras}));
      summary.append(node("span",rights.filter(Boolean).join(" · ") || t("display_only"),
        g.control || g.edit==="original" ? "write" : ""));
      row.append(summary);
    }
    const actions = node("div","","actions");
    const change = async op => {
      if (op === "delete" && !confirm(t("confirm_delete",{username:user.username}))) return;
      if (op === "revoke" && !confirm(t("confirm_revoke",{username:user.username}))) return;
      if (await this.api({op, username:user.username,version:user.version}))
        await this.list(op==="revoke"?t("revoked"):t("changed"));
    };
    actions.append(btn(t("edit"),()=>this.form(user),"secondary","pencil-outline"));
    if (user.sessions) actions.append(btn(t("revoke"),()=>change("revoke"),"secondary","logout"));
    if (user.active) actions.append(btn(t("disable"),()=>change("disable"),"secondary","lock-outline"));
    actions.append(btn(t("delete"),()=>change("delete"),"danger","delete-outline"));
    row.append(actions);
    return row;
  }
  renderLinks(section, origins) {
    section.origins=origins;
    const key=JSON.stringify([origins,this.linkLanguage]);
    if (section.linkKey===key) return;
    section.linkKey=key;
    section.replaceChildren();
    const {t}=this.labels;
    const names={local:t("local_link"),external:t("external_link"),cloud:"Home Assistant Cloud",
      cloudflare:"Cloudflare Tunnel",nginx:"NGINX",custom:t("custom_link"),current:t("current_link")};
    const icons={cloudflare:"cloud-outline",nginx:"web",local:"home-outline",cloud:"cloud-outline",external:"web",custom:"link-variant",current:"web"};
    const seen=new Set();
    for (const {kind,origin,custom} of [...origins,{kind:"current",origin:location.origin}]) {
      let url;
      try { url = new URL(origin); } catch { continue; }
      if (!["https:","http:"].includes(url.protocol) || url.origin!==origin || seen.has(origin)) continue;
      seen.add(origin);
      const row=node("div","","guest-url bar");
      const info=node("div","");
      const title=node("b",names[kind]);
      title.prepend(icon(icons[kind]));
      const link=node("a","");
      link.target="_blank";
      link.rel="noopener noreferrer";
      const guestURL=new URL(base+"/guest",url);
      if (this.linkLanguage) guestURL.searchParams.set("lang",this.linkLanguage);
      link.href=guestURL.href;
      link.textContent=link.href;
      info.append(title,link);
      const actions=node("div","","actions");
      const copy=btn(t("copy"), async ()=>{
        try {
          await navigator.clipboard.writeText(link.href);
          this.notice.textContent=t("copied");
        } catch {
          const range=document.createRange();
          range.selectNodeContents(link);
          const selection=window.getSelection();
          selection.removeAllRanges();
          selection.addRange(range);
          this.notice.textContent=t("manual_copy");
        }
        this.notice.scrollIntoView({block:"nearest"});
      },"secondary","content-copy");
      copy.setAttribute("aria-label",t("copy")+" · "+names[kind]+" · "+url.host);
      actions.append(copy);
      if (kind==="custom" || custom) {
        actions.append(btn(t("remove_link"),async()=>{
          if (confirm(t("confirm_remove_link",{origin})) && await this.api({op:"remove_origin",origin}))
            await this.list(t("link_removed"),true);
        },"danger","link-off"));
      }
      row.append(info,actions);
      section.append(row);
    }
  }
  guestLinks(section, origins) {
    const {t}=this.labels;
    section.querySelector("h2").prepend(icon("link-variant"));
    const rows=node("div","","guest-rows");
    this.renderLinks(rows,origins);
    const labelLanguage=node("label",t("link_language"),"link-language");
    const picker=document.createElement("select");
    picker.add(new Option(t("browser_language"),""));
    for (const [code,name] of languages) picker.add(new Option(name,code));
    picker.value=this.linkLanguage || "";
    picker.onchange=()=>{
      this.linkLanguage=picker.value;
      this.renderLinks(rows,rows.origins);
    };
    labelLanguage.append(picker);
    section.append(labelLanguage,rows);
    const details=node("details","");
    const form=node("form","","link-editor");
    const label=node("label",t("external_address"));
    const field=document.createElement("input");
    field.type="url";
    field.required=true;
    field.autocomplete="off";
    field.placeholder="https://ha.example.org";
    field.maxLength=512;
    label.append(field);
    const add=node("button",t("add_link"),"primary");
    add.type="submit";
    form.append(label,node("p",t("external_help"),"muted"),add);
    form.onsubmit=async ev=>{
      ev.preventDefault();
      add.disabled=true;
      if (await this.api({op:"add_origin",origin:field.value.trim()})) await this.list(t("link_added"),true);
      add.disabled=false;
    };
    details.append(node("summary",t("more_links")),form);
    section.append(details);
  }
  form(user) {
    const {t,days,modes}=this.labels;
    this.notice.textContent = "";
    this.content.innerHTML = `
      <form>
        <div class="bar"><h1></h1></div>
        <section class="card">
          <h2>${t("account_step")}</h2>
          <p class="muted">${t("account_help")}</p>
          <div class="fields">
            <label>${t("username")}<input name="username" required minlength="2" maxlength="48" autocomplete="off"></label>
            <label>${t("password")}<input name="password" type="password" minlength="12" maxlength="256" placeholder="${t("password_hint")}" autocomplete="new-password"></label>
          </div>
          <label class="tick"><input name="active" type="checkbox">${t("active")}</label>
        </section>
        <section class="card">
          <h2>${t("access_times")}</h2>
          <p class="muted timezone"></p><p>${t("time_help")}</p>
          <div class="fields">
            <label>${t("first")}<input name="first" type="date"></label>
            <label>${t("last")}<input name="last" type="date"></label>
            <label>${t("start")}<input name="start" type="time"></label>
            <label>${t("end")}<input name="end" type="time"></label>
          </div>
          <p class="time-error danger" role="alert"></p>
          <div class="actions presets"></div>
          <div class="days"></div>
          <div class="fields duration">
            <label>${t("duration")}<input type="number" name="minutes" min="1" max="1440" required></label>
            <label class="tick"><input type="checkbox" name="permanent"> ${t("permanent")}</label>
          </div>
        </section>
        <h2>${t("permissions")}</h2>
        <p>${t("choose")}</p><p class="disclosure">${t("disclosure")}</p>
        <div class="boards"></div>
        <footer class="save-bar"><span class="summary"></span>
          <button type="submit" class="primary save-action">${t("save")}</button>
        </footer>
      </form>`;
    const form = this.content.querySelector("form");
    const fields = form.elements;
    const sections = ["account-outline","calendar-clock","view-dashboard-outline"];
    form.querySelectorAll("h2").forEach((heading,i)=>heading.prepend(icon(sections[i])));
    form.querySelector(".disclosure").prepend(icon("alert-outline"));
    form.querySelector("[type=submit]").prepend(icon("content-save-outline"));
    form.querySelector("h1").textContent = user ? t("edit_account") : t("new_account");
    form.querySelector(".bar").append(btn(t("cancel"),()=>this.list()));
    form.querySelector(".timezone").textContent = t("timezone",{zone:this.zone});
    for (const name of ["username","first","last","start","end"]) fields[name].value = user?.[name] || "";
    fields.username.readOnly = !!user;
    fields.password.required = !user;
    if (user) fields.password.placeholder = t("keep_password");
    fields.active.checked = user?.active ?? true;
    fields.minutes.value = user?.minutes ?? 60;
    fields.permanent.checked = user?.permanent === true;
    fields.permanent.onchange = () => { fields.minutes.disabled = fields.permanent.checked; };
    fields.permanent.onchange();
    const timeError = form.querySelector(".time-error");
    const clearTimeError = () => { timeError.textContent = ""; };
    form.querySelector(".days").closest("section").addEventListener("input",clearTimeError);
    const selected = new Set(user?.days || [0,1,2,3,4,5,6]);
    days.forEach((day,i)=>form.querySelector(".days").append(tick(day,selected.has(i),on=>on?selected.add(i):selected.delete(i))));
    const dayBoxes = [...form.querySelectorAll(".days input")];
    const presets = [[t("daily"),[0,1,2,3,4,5,6]],[t("weekdays"),[0,1,2,3,4]],[t("weekend"),[5,6]]];
    for (const [label,indices] of presets) {
      form.querySelector(".presets").append(btn(label,()=>{
        clearTimeError();
        dayBoxes.forEach((box,i)=>{
          box.checked = indices.includes(i);
          box.onchange();
        });
      }));
    }
    const grants = new Map();
    const summary = form.querySelector(".summary");
    function summarize() {
      const count = [...grants.values()].reduce((sum,g)=>sum+(g?.ids.size || 0),0);
      summary.textContent = t("selection_summary",{boards:grants.size,count});
    }
    summarize();
    const boards = form.querySelector(".boards");
    if (!Object.keys(this.catalog).length) boards.append(node("p",t("no_boards")));
    for (const key of new Set([...Object.keys(user?.grants || {}), ...Object.keys(this.catalog)])) {
      const old = user?.grants[key];
      const board = this.catalog[key];
      const card = node("article","","card");
      const choices = node("div","");
      const toggle = async on => {
        choices.replaceChildren();
        grants.delete(key);
        if (on) grants.set(key,null);
        summarize();
        if (!on) return;
        const pending = node("p",t("loading"));
        choices.append(pending);
        const data = board && await this.api({op:"preview",board:key});
        if (!choices.contains(pending)) return;
        if (!data) {
          pending.textContent = t("unavailable");
          return;
        }
        const tabs = new Set(old?.tabs || []);
        const available = new Set(data.items.map(i=>i.entity));
        const ids = new Set((old?.entities || []).filter(id=>available.has(id)));
        const attributes=Object.fromEntries(data.items.map(item=>[item.entity,
          new Set((old?.attributes?.[item.entity]||[]).filter(key=>item.attributes.includes(key)))]));
        const grant = {fp2:!!old?.fp2 && data.fp2,tabs:old && !old.tabs ? null : tabs,attributes,edit:old?.edit==="original"?"original":"none",native:!!old?.native,history:!!old?.history,control:!!old?.control,details:old?.details || false,ids};
        grants.set(key,grant);
        const access = node("label",t("edit_right"));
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
            none:t("view_help"),
            original:t("edit_help")
          }[grant.edit];
        };
        mode.onchange();
        access.append(mode);
        const approval = tick(t("approve"),grant.native,v=>grant.native=v);
        const tabList = node("div","","tab-list");
        const whole = tick(t("all_tabs"),!grant.tabs,on=>{
          grant.tabs = on ? null : tabs;
          scopeChanged();
        });
        const scope = node("p","","disclosure");
        tabList.append(node("p",t("tabs_help"),"muted"));
        for (const tab of data.tabs) {
          const label = tick(tab.title+(tab.key?.startsWith("path:")?" · /"+tab.key.slice(5):""),tabs.has(tab.key),on=>{
            if(on) tabs.add(tab.key); else tabs.delete(tab.key);
            scopeChanged();
          });
          label.querySelector("input").disabled = !tab.key;
          tabList.append(label);
        }
        if ([...tabs].some(key=>!data.tabs.some(tab=>tab.key===key))) {
          tabs.clear();
          tabList.querySelectorAll("input").forEach(box=>box.checked=false);
          tabList.append(node("p",t("missing_tabs"),"danger"));
          grant.native = false;
          approval.querySelector("input").checked = false;
        }
        const fp2 = tick(t("allow_fp2"),grant.fp2,on=>{
          grant.fp2 = on;
          scopeChanged();
        });
        const fp2Help = node("p",t("fp2_help"),"muted");
        choices.replaceChildren(whole,tabList,scope,fp2,fp2Help,approval);
        function scopeChanged() {
          grant.native = false;
          approval.querySelector("input").checked = false;
          render();
        }
        const rights = node("details","","permissions");
        rights.open = grant.history || grant.control || grant.details || grant.edit==="original";
        rights.append(node("summary",t("extras")),access,hint,
          tick(t("allow_history"),grant.history,v=>grant.history=v),
          tick(t("allow_controls"),grant.control,v=>grant.control=v),
          tick(t("allow_details"),grant.details,v=>grant.details=v));
        if (old && old.entities.length!==ids.size) choices.append(node("p",t("missing_entities")));
        const counter = node("b","");
        const warning = node("p",t("no_live"),"muted");
        const search = searchField(t("entity_search"));
        const empty = node("p",t("no_results"),"muted");
        const rows = node("div","","rows");
        const all = node("div","","bar");
        counter.setAttribute("role","status");
        let matches = [];
        const toggleAll = btn("",()=>{
          const select = !matches.every(row=>ids.has(row.id));
          for (const row of matches) row.setChecked(select);
          update();
        });
        function update() {
          summarize();
          counter.textContent = t("selected",{count:ids.size,total:available.size});
          warning.hidden = !!ids.size;
          const clear = matches.every(row=>ids.has(row.id));
          toggleAll.hidden = !matches.length;
          toggleAll.textContent = search.value.trim()
            ? (clear ? t("clear_matches") : t("select_matches"))
            : (clear ? t("clear_all") : t("select_all"));
        }
        let entries = [];
        search.oninput = () => {
          const term = search.value.trim().toLowerCase();
          matches = entries.filter(row=>{
            row.el.hidden = !row.text.includes(term);
            return !row.el.hidden;
          });
          rows.scrollTop = 0;
          empty.hidden = !term || matches.length>0;
          update();
        };
        function render() {
          tabList.hidden = !grant.tabs;
          const names = data.tabs.filter(tab=>tabs.has(tab.key)).map(tab=>tab.title);
          scope.textContent = !grant.tabs ? t("all_tabs") : names.length
            ? t("shared_tabs",{names:names.join(", ")}) : t("missing_tabs");
          approval.querySelector("input").disabled = grant.tabs?.size===0;
          approval.querySelector("span").textContent = grant.tabs ? t("approve_tabs") : t("approve");
          fp2.hidden = fp2Help.hidden = !data.fp2 || (!!grant.tabs &&
            !data.tabs.some(tab=>tab.fp2 && tabs.has(tab.key)));
          if (fp2.hidden) grant.fp2 = fp2.querySelector("input").checked = false;
          const itemTabs = item=>grant.fp2 ? item.tabs : item.ordinary_tabs;
          const items = data.items.filter(item=>grant.tabs
            ? itemTabs(item).some(key=>tabs.has(key))
            : grant.fp2 || item.ordinary);
          available.clear();
          items.forEach(item=>available.add(item.entity));
          for (const id of ids) if (!available.has(id)) {
            ids.delete(id);
            attributes[id].clear();
          }
          search.hidden = !available.size;
          if (!available.size) search.value="";
          entries = [];
          rows.replaceChildren();
          for (const item of items) {
            const extra=document.createElement("details");
            extra.hidden=!ids.has(item.entity);
            const selectedAttributes=attributes[item.entity];
            extra.append(node("summary",t("attributes")));
            extra.append(node("p",t("attributes_help"),"muted"));
            for(const key of item.attributes) extra.append(tick(key,selectedAttributes.has(key),checked=>{
              if(checked) selectedAttributes.add(key); else selectedAttributes.delete(key);
            }));
            const view = data.tabs.filter(tab=>(!grant.tabs || tabs.has(tab.key)) &&
              itemTabs(item).includes(tab.key)).map(tab=>tab.title).join(" / ") || item.view;
            const el = node("div","","entity");
            const label = tick(item.name+(item.editable && board.storage?" ✎":""),ids.has(item.entity),on=>{
              setChecked(on);
              update();
            });
            label.querySelector("span").append(node("small",view+" · "+item.entity,"muted"));
            function setChecked(on) {
              label.querySelector("input").checked = on;
              extra.hidden = !on;
              if (on) ids.add(item.entity);
              else {
                ids.delete(item.entity);
                selectedAttributes.clear();
                extra.querySelectorAll("input").forEach(box=>box.checked=false);
              }
            }
            el.append(label);
            if(item.attributes.length) el.append(extra);
            entries.push({el,id:item.entity,setChecked,text:[item.name,view,item.entity].join(" ").toLowerCase()});
            rows.append(el);
          }
          search.oninput();
        }
        all.append(counter,toggleAll);
        choices.append(node("h3",t("live")),search,all,empty,warning,rows,rights);
        render();
      };
      card.append(tick(board?.title || t("removed"),!!old,toggle),choices);
      boards.append(card);
      if (old) toggle(true);
    }
    form.onsubmit = async ev => {
      ev.preventDefault();
      const invalid = (field,message)=>{
        this.notice.textContent = "";
        field.focus();
        field.scrollIntoView({block:"center"});
        timeError.textContent = message;
      };
      clearTimeError();
      const {start,end,first,last} = fields;
      if (!selected.size) return invalid(dayBoxes[0],t("choose_days"));
      if (first.value && last.value && first.value>last.value)
        return invalid(last,t("date_order"));
      if ((start.value || end.value) && (!start.value || !end.value || start.value===end.value))
        return invalid(start.value?end:start,t("time_pair"));
      if ([...grants.values()].some(g=>g?.tabs?.size===0)) {
        this.notice.textContent = t("missing_tabs");
        this.notice.scrollIntoView();
        return;
      }
      if (!grants.size || [...grants.values()].some(g=>!g?.native)) {
        this.notice.textContent = t("confirm");
        this.notice.scrollIntoView();
        return;
      }
      const body = {op:"save",version:user?.version, ...Object.fromEntries(new FormData(form)),
        minutes:Number(fields.minutes.value)||60,permanent:fields.permanent.checked,active:fields.active.checked,days:[...selected].sort(),
        grants:Object.fromEntries([...grants].map(([key,g])=>[key,{...(g.tabs?{tabs:[...g.tabs]}:{whole:true}),native:g.native,fp2:!!g.fp2,history:g.history,control:g.control,details:g.details,edit:g.edit,attributes:Object.fromEntries([...g.ids].filter(id=>g.attributes[id].size).map(id=>[id,[...g.attributes[id]]])),entities:[...g.ids]}]))};
      const submit = form.querySelector("[type=submit]");
      submit.disabled = true;
      if (await this.api(body)) {
        this.query = this.filterStatus = "";
        await this.list(!body.active ? t("inactive") : user ? t("saved") : t("created"), !user && body.active);
      }
      submit.disabled = false;
    };
    this.root.querySelector(".page").scrollTop = 0;
    fields.username.focus({preventScroll:true});
  }
}
if (!customElements.get("dashboard-share-admin")) customElements.define("dashboard-share-admin",ShareAdmin);
