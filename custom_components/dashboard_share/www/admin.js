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
// Render only the current page. Selection and filtering use the full data set.
function pager(container,t,createRow,size=24) {
  const controls = node("div","","pager");
  const caption = node("span","","muted");
  caption.setAttribute("role","status");
  const previous = btn(t("page_before"),()=>draw(offset-size));
  const next = btn(t("page_after"),()=>draw(offset+size));
  controls.append(previous,caption,next);

  let items = [], offset = 0;
  function draw(start) {
    offset = Math.max(0,start);
    const end = Math.min(offset+size,items.length);
    container.replaceChildren(...items.slice(offset,end).map(createRow));
    container.scrollTop = 0;
    controls.hidden = items.length<=size;
    previous.disabled = !offset;
    next.disabled = end>=items.length;
    caption.textContent = t("page_range",{first:offset+1,last:end,total:items.length});
  }
  return list=>{
    if (!controls.parentNode) container.after(controls);
    items = list;
    draw(0);
  };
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
// Decode locally and re-encode pixels only. Never pass through file metadata or URLs.
async function snapshot(file) {
  if (!file || !["image/png","image/jpeg","image/webp"].includes(file.type) || file.size>8388608)
    throw Error();
  return encodePixels(await createImageBitmap(file));
}

function encodePixels(bitmap) {
  try {
    const canvas = document.createElement("canvas");
    for (const limit of [1280,960,720,480]) {
      const scale = Math.min(1,limit/Math.max(bitmap.width,bitmap.height));
      canvas.width = Math.max(1,Math.round(bitmap.width*scale));
      canvas.height = Math.max(1,Math.round(bitmap.height*scale));
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = "#fff";
      ctx.fillRect(0,0,canvas.width,canvas.height);
      ctx.drawImage(bitmap,0,0,canvas.width,canvas.height);
      const encoded = canvas.toDataURL("image/jpeg",0.85).split(",")[1];
      if (encoded && encoded.length<=185000) return encoded;
    }
    throw Error();
  } finally {
    bitmap.close();
  }
}

// Keep the full frame local. End screen sharing before displaying the crop editor.
async function captureCard(box,t,apply) {
  const stream = await navigator.mediaDevices.getDisplayMedia({video:true,audio:false});
  const video = document.createElement("video");
  let frame;
  try {
    video.muted = true;
    video.srcObject = stream;
    await video.play();
    frame = await createImageBitmap(video);
  } finally {
    stream.getTracks().forEach(track=>track.stop());
    video.srcObject = null;
  }
  if (!box.isConnected) return frame.close();
  const dialog = node("dialog","","crop");
  const surface = node("div","","crop-area");
  const canvas = node("canvas","");
  canvas.width = frame.width;
  canvas.height = frame.height;
  canvas.getContext("2d").drawImage(frame,0,0);
  frame.close();
  const selection = node("div","","crop-outline");
  selection.hidden = true;
  surface.append(canvas,selection);
  const title = node("h3",t("crop_title"));
  title.id = "crop-title";
  dialog.setAttribute("aria-labelledby",title.id);
  const cancel = btn(t("cancel"),()=>dialog.close());
  const accept = btn(t("crop_ok"),async()=>{
    const {x,y,width,height} = area;
    accept.disabled = true;
    try {
      const pixels = await createImageBitmap(canvas,x,y,width,height);
      if (box.isConnected && dialog.open) apply(encodePixels(pixels));
      else pixels.close();
      dialog.close();
    } catch {
      title.textContent = t("bad_shot");
    }
  },"primary");
  accept.disabled = true;
  let start,area;
  function point(ev) {
    const rect = canvas.getBoundingClientRect();
    return {
      x:Math.round(canvas.width*Math.max(0,Math.min(1,(ev.clientX-rect.left)/rect.width))),
      y:Math.round(canvas.height*Math.max(0,Math.min(1,(ev.clientY-rect.top)/rect.height)))
    };
  }
  canvas.onpointerdown = ev=>{
    if (!ev.isPrimary || ev.button!==0) return;
    canvas.setPointerCapture(ev.pointerId);
    area = null;
    start = point(ev);
    selection.hidden = accept.disabled = true;
  };
  canvas.onpointermove = ev=>{
    if (!start || !canvas.hasPointerCapture(ev.pointerId)) return;
    const end = point(ev);
    area = {x:Math.min(start.x,end.x),y:Math.min(start.y,end.y),
      width:Math.abs(end.x-start.x),height:Math.abs(end.y-start.y)};
    selection.hidden = false;
    selection.style.left = area.x/canvas.width*100+"%";
    selection.style.top = area.y/canvas.height*100+"%";
    selection.style.width = area.width/canvas.width*100+"%";
    selection.style.height = area.height/canvas.height*100+"%";
  };
  canvas.onpointerup = ev=>{
    if (!start || !canvas.hasPointerCapture(ev.pointerId)) return;
    canvas.onpointermove(ev);
    start = null;
    accept.disabled = !area || area.width<8 || area.height<8;
  };
  canvas.onpointercancel = ()=>{start = null;accept.disabled = true;};
  const controls = node("div","","actions");
  controls.append(cancel,accept);
  dialog.append(title,node("p",t("crop_help")),surface,controls);
  dialog.onclose = ()=>{canvas.width = canvas.height = 0;dialog.remove();};
  box.append(dialog);
  dialog.showModal();
}

function cardFallback(card,grant,t,changed) {
  const box = node("div","","snapshot");
  box.dataset.cardId = card.id;
  const title = card.view+" · "+card.type+" · "+card.slot;
  const file = document.createElement("input");
  file.type = "file";
  file.accept = "image/png,image/jpeg,image/webp";
  file.ariaLabel = t("choose_shot")+" · "+title;
  const preview = node("img","");
  preview.alt = t("shot_preview")+" · "+title;
  const message = node("p","","muted");
  message.setAttribute("role","status");
  const live = tick(t("trust_card"),false,on=>set(on?"live":null));
  const remove = btn(t("clear_shot"),()=>set(null));
  const pick = btn(t("choose_shot"),()=>file.click());
  const actions = node("div","","actions");
  if (navigator.mediaDevices?.getDisplayMedia) {
    actions.append(btn(t("capture_shot"),async()=>{
      try {
        await captureCard(box,t,set);
      } catch (error) {
        if (error.name!=="NotAllowedError" && error.name!=="AbortError")
          message.textContent = t("bad_shot");
      }
    },"secondary","camera-outline"));
  }
  actions.append(pick,remove);
  const detected = customElements.get(card.type.slice(7));
  box.append(node("strong",title),node("p",detected?t("card_known"):t("card_unknown"),"muted"),
    live,actions,preview,message);
  file.hidden = true;
  box.append(file);
  function set(value) {
    if (!box.isConnected) return;
    if (value) grant.cards[card.id] = value;
    else delete grant.cards[card.id];
    const grantPanel = box.parentNode;
    changed();
    const current = grantPanel.querySelector(`.snapshot[data-card-id="${card.id}"]`);
    current?.focus({preventScroll:true});
  }
  async function load(file) {
    try {
      const image = await snapshot(file);
      if (box.isConnected) set(image);
    } catch {
      message.textContent = t("bad_shot");
    }
  }
  file.onchange = ()=>{ if (file.files.length) load(file.files[0]); };
  box.tabIndex = 0;
  box.onpaste = ev=>{
    const image = ev.clipboardData?.files[0];
    if (image) {
      ev.preventDefault();
      load(image);
    }
  };
  const value = grant.cards[card.id];
  live.querySelector("input").checked = value==="live";
  remove.hidden = preview.hidden = !value || value==="live";
  if (!preview.hidden) preview.src = "data:image/jpeg;base64,"+value;
  message.textContent = !value ? t("locked_card") : value==="live" ? t("card_live") : t("shot_visible");
  return box;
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
    if (!rows || document.hidden || this.loadingLinks===rows) return;
    this.loadingLinks=rows;
    try {
      const result=await this._hass.callApi("POST","dashboard_share/admin",{op:"origins",lang:this.locale});
      if (rows.isConnected && Array.isArray(result?.origins)) this.renderLinks(rows,result.origins);
    } catch {
      if (rows.isConnected && !rows.origins.length) {
        const retry = btn(this.labels.t("retry"),()=>this.refreshLinks());
        rows.append(retry);
        rows.linkKey = null;
      }
    } finally {
      if (this.loadingLinks===rows) this.loadingLinks=null;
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
      this.notice.textContent = e?.body?.message || e?.message || this.labels.t("failed");
      this.notice.scrollIntoView({block:"nearest"});
      return null;
    }
  }
  async list(message = "", showLinks = false) {
    const {t}=this.labels;
    this.root.querySelector(".save-bar")?.remove();
    this.notice.textContent = message || t("loading_accounts");
    this.content.replaceChildren();
    const request = this.listRequest = {};
    const result = await this.api({op:"list",compact:true});
    if (request!==this.listRequest) return;
    if (!result || !Array.isArray(result.users) || !result.boards) {
      if (result) this.notice.textContent = t("failed");
      this.content.replaceChildren(btn(t("retry"), () => this.list("",showLinks)));
      return;
    }
    this.root.querySelector(".page").scrollTop = 0;
    this.notice.textContent = message;
    this.catalog = result.boards;
    this.zone = result.zone;
    const top = node("div","","bar");
    const create = btn(t("add_account"),()=>this.form(),"primary","plus");
    top.append(node("h1",t("shares")),create);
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
    this.refreshLinks();
    if (!result.users.length) {
      const intro = node("div","","card welcome");
      intro.append(node("h2",t("empty")),node("p",t("intro")));
      const route = node("ol","","first-steps");
      for (const [heading,hint] of [["account_step","account_intro"],["access_times","times_intro"],["permissions","scope_intro"]]) {
        const part = node("li","");
        part.append(node("strong",t(heading)),node("p",t(hint),"muted"));
        route.append(part);
      }
      create.ariaDescribedByElements = [route];
      intro.append(route);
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
    const display = pager(rows,t,entry=>this.accountRow(entry.user),12);
    const entries = result.users.map(user=>{
      const names = Object.keys(user.grants).map(key=>this.catalog[key]?.title);
      const write = Object.values(user.grants).some(g=>g.control || g.edit==="original");
      return {user,write,text:[user.username,...names].join(" ").toLowerCase()};
    });
    const filter = () => {
      this.query = search.value;
      this.filterStatus = status.value;
      const needle = search.value.trim().toLowerCase();
      const filtered = entries.filter(({user,write,text})=>{
        if (!text.includes(needle)) return false;
        switch (status.value) {
          case "enabled": return user.active;
          case "disabled": return !user.active;
          case "sessions": return user.sessions>0;
          case "write": return write;
          default: return true;
        }
      });
      const matches = filtered.length;
      rows.hidden = !matches;
      display(filtered);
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
    const edit = btn(t("edit"),async()=>{
      if (!user.has_cards) return this.form(user);
      edit.disabled = true;
      edit.textContent = t("opening");
      try {
        const result = await this.api({op:"editor",username:user.username,version:user.version});
        if (result && row.isConnected) this.form(result.user);
      } finally {
        edit.disabled = false;
        edit.replaceChildren(icon("pencil-outline"),t("edit"));
      }
    },"secondary","pencil-outline");
    actions.append(edit);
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
  form(user, guided = !user) {
    this.listRequest = null;
    const {t,days,modes}=this.labels;
    this.root.querySelector(".save-bar")?.remove();
    this.notice.textContent = "";
    this.content.innerHTML = `
      <form id="share-editor">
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
        <section>
          <h2>${t("permissions")}</h2>
          <p>${t("choose")}</p><p class="disclosure">${t("disclosure")}</p>
          <div class="boards"></div>
        </section>
      </form>`;
    const form = this.content.querySelector("form");
    // Keep actions outside the scrolling page, even when the panel is embedded.
    const footer = node("footer","","save-bar");
    const cancel = btn(t("cancel"),()=>this.list(),"cancel-action");
    const reset = btn(t("reset_form"),()=>{
      if (confirm(t("confirm_reset"))) this.form(user,false);
    });
    const summary = node("span","","summary");
    const submit = node("button","","primary save-action");
    submit.type = "submit";
    submit.setAttribute("form",form.id);
    footer.append(cancel,reset,summary,submit);
    this.root.append(footer);
    const fields = form.elements;
    const sections = ["account-outline","calendar-clock","view-dashboard-outline"];
    form.querySelectorAll("h2").forEach((heading,i)=>heading.prepend(icon(sections[i])));
    form.querySelector(".disclosure").prepend(icon("alert-outline"));
    form.querySelector("h1").textContent = user ? t("edit_account") : t("new_account");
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
    const review = node("aside","","review");
    const reviewTitle = node("strong",t("review_share"));
    const reviewList = node("ul","");
    review.append(reviewTitle,reviewList);
    form.querySelector(".boards").after(review);
    const catalog = this.catalog;
    function summarize() {
      const count = [...grants.values()].reduce((sum,g)=>sum+(g?.ids.size || 0),0);
      summary.textContent = t("selection_summary",{boards:grants.size,count});
      review.hidden = !grants.size;
      reviewList.replaceChildren();
      for (const [key,g] of grants) {
        const title = catalog[key]?.title || t("removed");
        const line = node("li","");
        line.append(node("strong",title));
        if (!g) line.append(node("span",t("pending_review"),"muted"));
        else {
          const scope = g.tabs ? t("tab_total",{count:g.tabs.size}) : t("whole");
          const elevated = [g.control?t("controls"):"",g.history?t("history"):"",
            g.details?t("details"):"",g.fp2?t("fp2_enabled"):"",
            g.edit==="original"?modes.original:""].filter(Boolean);
          line.append(node("span",[scope,t("entities",{count:g.ids.size})].join(" · "),"muted"),
            node("span",elevated.join(" · ") || t("display_only"),elevated.length?"write":""));
          if (!g.native) line.append(node("span",t("approval"),"danger"));
        }
        reviewList.append(line);
      }
    }
    summarize();
    const boards = form.querySelector(".boards");
    if (!Object.keys(this.catalog).length) boards.append(node("p",t("no_boards")));
    for (const key of new Set([...Object.keys(user?.grants || {}), ...Object.keys(this.catalog)])) {
      const saved = user?.grants[key];
      const board = this.catalog[key];
      const card = node("article","","card");
      const choices = node("div","");
      const refresh = btn(t("reload_board"),()=>toggle(true,true),"secondary","refresh");
      let draft = saved;
      const toggle = async (on,reloading=false) => {
        const previous = grants.get(key);
        if (!reloading) draft = saved;
        if (reloading && previous) draft = {
          ...previous, native:false, tabs:previous.tabs && [...previous.tabs],
          entities:[...previous.ids],
          attributes:Object.fromEntries([...previous.ids].map(id=>[id,[...(previous.attributes[id] || [])]]))
        };
        const old = draft;
        refresh.hidden = !on;
        refresh.disabled = on;
        choices.replaceChildren();
        grants.delete(key);
        if (on) grants.set(key,null);
        summarize();
        if (!on) return;
        const pending = node("p",t("loading"));
        choices.append(pending);
        const data = board && await this.api({op:"preview",board:key});
        if (!choices.isConnected || !choices.contains(pending)) return;
        refresh.disabled = false;
        if (!data || !Array.isArray(data.items) || !Array.isArray(data.tabs) || !Array.isArray(data.issues)) {
          pending.textContent = t("unavailable");
          if (board) choices.append(btn(t("retry"),()=>toggle(true,true)));
          return;
        }
        const tabs = new Set(old?.tabs || []);
        const available = new Set(data.items.map(i=>i.entity));
        const ids = new Set((old?.entities || []).filter(id=>available.has(id)));
        const attributes = Object.create(null);
        for (const item of data.items) {
          const keys = old?.attributes?.[item.entity];
          if (keys?.length) attributes[item.entity] = new Set(keys.filter(key=>item.attributes.includes(key)));
        }
        const grant = {fp2:!!old?.fp2 && data.fp2,tabs:old && !old.tabs ? null : tabs,attributes,edit:old?.edit==="original"?"original":"none",native:!!old?.native,history:!!old?.history,control:!!old?.control,details:old?.details || false,ids};
        grant.cards = Object.fromEntries((data.cards || []).filter(card=>old?.cards?.[card.id])
          .map(card=>[card.id,old.cards[card.id]]));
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
        const approval = tick(t("approve"),grant.native,v=>{grant.native=v;summarize();});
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
        const report = node("details","","diagnostics");
        const findings = node("ul","");
        const caption = node("summary","");
        report.append(caption,findings);
        report.open = true;
        const shots = node("div","","snapshots");
        choices.prepend(report,shots);
        if (reloading) choices.insertBefore(node("p",t("review_reload"),"disclosure"),report);
        function scopeChanged() {
          grant.native = false;
          approval.querySelector("input").checked = false;
          render();
        }
        const rights = node("details","","permissions");
        rights.open = grant.history || grant.control || grant.details || grant.edit==="original";
        const history = tick(t("allow_history"),grant.history,v=>grant.history=v);
        rights.append(node("summary",t("extras")),access,hint,history,
          tick(t("allow_controls"),grant.control,v=>grant.control=v),
          tick(t("allow_details"),grant.details,v=>grant.details=v));
        if (!data.history_available) {
          const historyBox = history.querySelector("input");
          historyBox.disabled = !grant.history;
          historyBox.onchange = () => {
            grant.history = false;
            historyBox.disabled = true;
          };
        }
        rights.addEventListener("change",summarize);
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
          const select = matches.length>ids.size || !matches.every(row=>ids.has(row.id));
          for (const {id} of matches) {
            if (select) ids.add(id);
            else {
              ids.delete(id);
              delete attributes[id];
            }
          }
          for (const el of rows.children) el.syncSelection();
          update();
        });
        function update() {
          summarize();
          counter.textContent = t("selected",{count:ids.size,total:available.size});
          warning.hidden = !!ids.size;
          const clear = matches.length<=ids.size && matches.every(row=>ids.has(row.id));
          toggleAll.hidden = !matches.length;
          toggleAll.textContent = search.value.trim()
            ? (clear ? t("clear_matches") : t("select_matches"))
            : (clear ? t("clear_all") : t("select_all"));
        }
        let entries = [];
        search.oninput = () => {
          const term = search.value.trim().toLowerCase();
          matches = term ? entries.filter(row=>row.text.includes(term)) : entries;
          display(matches);
          empty.hidden = !term || matches.length>0;
          update();
        };
        function entityRow({item,id,view}) {
          const el = node("div","","entity");
          const label = tick(item.name+(item.editable && board.storage?" ✎":""),ids.has(id),on=>{
            if (on) ids.add(id);
            else {
              ids.delete(id);
              delete attributes[id];
            }
            el.syncSelection();
            update();
          });
          const box = label.querySelector("input");
          label.querySelector("span").append(node("small",view+" · "+id,"muted"));
          el.append(label);
          el.syncSelection = () => {
            box.checked = ids.has(id);
            if (!box.checked) {
              el.querySelector("details")?.remove();
              return;
            }
            if (!item.attributes.length || el.childElementCount>1) return;
            const extra = node("details","");
            extra.append(node("summary",t("attributes")));
            extra.ontoggle = ()=>{
              if (!extra.open || extra.childElementCount>1 || !ids.has(id)) return;
              const selected = attributes[id] ??= new Set();
              extra.append(node("p",t("attributes_help"),"muted"));
              for (const key of item.attributes) extra.append(tick(key,selected.has(key),on=>{
                if (on) selected.add(key); else selected.delete(key);
              }));
            };
            el.append(extra);
          };
          el.syncSelection();
          return el;
        }
        const display = pager(rows,t,entityRow);
        function render() {
          tabList.hidden = !grant.tabs;
          findings.replaceChildren();
          const issues = data.issues.filter(issue=>!grant.tabs || !grant.tabs.size || tabs.has(issue.tab));
          for (const issue of issues) {
            findings.append(node("li",issue.view+" · "+issue.name+" — "+t(issue.code)));
          }
          if (!data.history_available) findings.append(node("li",t("history_offline")));
          report.hidden = !findings.childElementCount;
          caption.textContent = t("board_findings",{count:findings.childElementCount});
          const cards = (data.cards || []).filter(card=>!grant.tabs || tabs.has(card.tab));
          grant.activeCards = new Set(cards.map(card=>card.id));
          shots.hidden = !cards.length;
          shots.replaceChildren(node("h3",t("shot_title")),node("p",t("shot_help"),"muted"));
          for (const card of cards) shots.append(cardFallback(card,grant,t,scopeChanged));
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
            delete attributes[id];
          }
          search.hidden = !available.size;
          if (!available.size) search.value="";
          const titles = new Map(data.tabs.filter(tab=>!grant.tabs || tabs.has(tab.key))
            .map(tab=>[tab.key,tab.title]));
          entries = items.map(item=>{
            const locations = itemTabs(item);
            const view = (locations.length===1 ? titles.get(locations[0])
              : locations.map(key=>titles.get(key)).filter(Boolean).join(" / ")) || item.view;
            return {item,view,id:item.entity,text:[item.name,view,item.entity].join(" ").toLowerCase()};
          });
          search.oninput();
        }
        all.append(counter,toggleAll);
        choices.append(node("h3",t("live")),search,all,empty,warning,rows,rights);
        render();
      };
      const heading = node("div","","bar board-heading");
      refresh.hidden = !saved;
      heading.append(tick(board?.title || t("removed"),!!saved,toggle),refresh);
      card.append(heading,choices);
      boards.append(card);
      if (saved) toggle(true);
    }
    const steps = [...form.querySelectorAll(":scope > section")];
    const lastStep = steps.length - 1;
    let step = guided ? 0 : null;
    const guide = node("div","","bar guide");
    const help = node("p","","step-tip");
    const tips = ["account_tip","times_tip","scope_tip"];
    const progress = node("strong","");
    const stages = node("ol","","stages");
    const headings = steps.map(section=>section.querySelector("h2"));
    const markers = headings.map((heading,i)=>{
      const marker = node("li","");
      marker.append(node("b",String(i+1)),node("span",heading.textContent));
      stages.append(marker);
      return marker;
    });
    progress.setAttribute("role","status");
    const skip = btn(t("skip_guide"),()=>showStep(null));
    const back = btn(t("previous_step"),()=>showStep(step-1));
    guide.append(progress,skip);
    if (guided) {
      steps[0].before(guide,stages,help);
      summary.before(back);
    }
    const showStep = index => {
      step = index;
      guide.hidden = stages.hidden = help.hidden = index===null;
      if (index!==null) {
        help.textContent = t(tips[index]);
        help.id = "guide-tip";
        headings[index].setAttribute("aria-describedby",help.id);
      }
      for (const [i,marker] of markers.entries()) {
        if (i===index) marker.setAttribute("aria-current","step");
        else marker.removeAttribute("aria-current");
        marker.classList.toggle("complete",index!==null && i<index);
      }
      back.hidden = !index;
      reset.hidden = index!==null;
      summary.hidden = index!==null && index<lastStep;
      submit.replaceChildren();
      if (summary.hidden) submit.textContent = t("next_step");
      else submit.append(icon("content-save-outline"),t("save"));
      for (const [i,section] of steps.entries()) section.hidden = index!==null && index!==i;
      if (index!==null) progress.textContent = t("step_count",{current:index+1,total:steps.length});
      if (index===0 || index===null) fields.username.focus({preventScroll:true});
      else {
        const heading = headings[index];
        heading.tabIndex = -1;
        heading.focus({preventScroll:true});
      }
      this.root.querySelector(".page").scrollTop = 0;
      summarize();
    };
    showStep(step);
    // Hidden sections retain their values. Reveal a field before native validation focuses it.
    form.addEventListener("invalid",event=>{
      const index = steps.findIndex(section=>section.contains(event.target));
      if (step!==null && index>=0 && index<step) showStep(index);
    },true);
    form.onsubmit = async ev => {
      ev.preventDefault();
      if (submit.disabled) return;
      if (!user && !/^[a-z0-9][a-z0-9._-]{1,47}$/i.test(fields.username.value.trim())) {
        if (step!==null && step!==0) showStep(0);
        fields.username.setCustomValidity(t("username_format"));
        fields.username.reportValidity();
        fields.username.setCustomValidity("");
        return;
      }
      if (step===0) return showStep(1);
      const invalid = (field,message)=>{
        this.notice.textContent = "";
        if (step!==null && step!==1) showStep(1);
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
      if (step===1) return showStep(lastStep);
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
        grants:Object.fromEntries([...grants].map(([key,g])=>[key,{...(g.tabs?{tabs:[...g.tabs]}:{whole:true}),native:g.native,cards:Object.fromEntries(Object.entries(g.cards).filter(([id])=>g.activeCards.has(id))),fp2:!!g.fp2,history:g.history,control:g.control,details:g.details,edit:g.edit,attributes:Object.fromEntries([...g.ids].filter(id=>g.attributes[id]?.size).map(id=>[id,[...g.attributes[id]]])),entities:[...g.ids]}]))};
      if (new Blob([JSON.stringify(body)]).size>250000) {
        this.notice.textContent = t("shots_large");
        this.notice.scrollIntoView();
        return;
      }
      submit.disabled = back.disabled = skip.disabled = cancel.disabled = reset.disabled = true;
      const label = submit.textContent;
      submit.textContent = t("saving");
      try {
        if (!await this.api(body)) return;
        this.query = this.filterStatus = "";
        await this.list(!body.active ? t("inactive") : user ? t("saved") : t("created"), !user && body.active);
      } finally {
        submit.textContent = label;
        submit.disabled = back.disabled = skip.disabled = cancel.disabled = reset.disabled = false;
      }
    };
  }
}
if (!customElements.get("dashboard-share-admin")) customElements.define("dashboard-share-admin",ShareAdmin);
