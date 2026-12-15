const $ = s => document.querySelector(s);
const login = $("#login"), board = $("#dashboard"), modal = $("dialog"), notice = $("#notice");
let token = "", current = "", snapshot, editing = false, generation = 0, timer;
function el(tag, text, cls="") {
  const item = document.createElement(tag);
  item.textContent = text;
  item.className = cls;
  return item;
}
function button(text, fn, cls="secondary") {
  const item = el("button",text,cls);
  item.type = "button";
  item.onclick = fn;
  return item;
}
function reset(message="") {
  generation++;
  clearTimeout(timer);
  token = current = "";
  editing = false;
  snapshot = null;
  modal.close();
  for (const selector of ["nav","#modal","#tools","#tiles","#dashboard h1","#updated"]) $(selector)?.replaceChildren();
  board.hidden = $("#logout").hidden = true;
  login.hidden = false;
  login.reset();
  notice.textContent = message;
}
async function request(op, body={}) {
  const id = generation;
  try {
    const response = await fetch("/api/dashboard_share/session", {
      method:"POST", credentials:"omit", cache:"no-store", signal:AbortSignal.timeout(10000),
      headers:{"Content-Type":"application/json","X-Guest-Session":token},
      body:JSON.stringify({op,board:current,revision:snapshot?.revision,...body})
    });
    const data = await response.json();
    if (generation !== id) return null;
    if (!response.ok) {
      if (token && [401,403,503].includes(response.status)) reset(data.message);
      else notice.textContent = data.message;
      return null;
    }
    return data;
  } catch {
    if (generation === id) reset("Verbindung unterbrochen. Bitte neu anmelden.");
    return null;
  }
}
$("#logout").onclick = () => { request("logout"); reset(); };
window.addEventListener("pagehide",()=>reset());
login.onsubmit = async ev => {
  ev.preventDefault();
  notice.textContent = "";
  const submit = login.querySelector("button");
  submit.disabled = true;
  const data = await request("login",Object.fromEntries(new FormData(login)));
  login.reset();
  submit.disabled = false;
  if (!data) return;
  token = data.token;
  login.hidden = true;
  $("#logout").hidden = false;
  const list = await request("list");
  if (!list) return;
  const entries = Object.entries(list.boards);
  if (!entries.length) return reset("Keine Dashboards verfügbar.");
  board.hidden = false;
  for (const [key,title] of entries) {
    if (entries.length > 1) $("nav").append(button(title,()=>select(key,title)));
  }
  select(...entries[0]);
};
function select(key,title) {
  generation++;
  clearTimeout(timer);
  current = key;
  snapshot = null;
  editing = false;
  notice.textContent = "";
  $("#dashboard h1").textContent = title;
  $("#tiles").replaceChildren();
  $("#tools").replaceChildren();
  $("#updated").textContent = "";
  refresh();
}
async function refresh() {
  const id = generation;
  clearTimeout(timer);
  const data = await request("read");
  if (generation !== id || !token) return;
  if (!data) {
    modal.close();
    $("#tiles").replaceChildren();
    $("#tools").replaceChildren();
    $("#updated").textContent = "";
    snapshot = null;
    editing = false;
  } else if (!editing) {
    if (JSON.stringify(data) !== JSON.stringify(snapshot)) {
      modal.close();
      snapshot = data;
      draw();
    }
    $("#updated").textContent = "Aktualisiert um "+new Date().toLocaleTimeString("de-DE");
  }
  timer = setTimeout(refresh,10000);
}
function draw() {
  const area = $("#tiles"), tools = $("#tools");
  area.replaceChildren();
  tools.replaceChildren();
  if (!snapshot.items.length) area.append(el("p","Keine Entitäten verfügbar."));
  if (snapshot.edit==="guest" && snapshot.complete)
    tools.append(button("Bearbeiten",layout));
  if (snapshot.edit==="original") tools.append(el("span","✎ Änderungen am Original","muted"));
  let previous, grid;
  for (const item of snapshot.items) {
    if (previous!==item.view) {
      previous=item.view;
      grid=el("div","","grid");
      area.append(el("h2",previous),grid);
    }
    const card = el("article","","tile card");
    const content = el(snapshot.details?"button":"div","","contents");
    const value = el("strong",item.value);
    value.append(el("small"," "+item.unit));
    content.append(el("span",item.name,"muted"),value);
    if (snapshot.details) {
      content.append(el("span","Details ›","detail"));
      content.onclick = () => detail(item);
    }
    card.append(content);
    if (item.editable) {
      card.append(button("Umbenennen",()=>rename(item)));
      for (const [direction,icon] of [["up","↑"],["down","↓"]]) {
        if (item[direction] === undefined) continue;
        const move = button(icon,async()=>{
          if (!confirm("Die beiden Karten im Original für alle tauschen?")) return;
          if (await request("move",{index:item.index,other:item[direction]})) {
            notice.textContent = "Reihenfolge im Original geändert.";
            refresh();
          }
        });
        move.setAttribute("aria-label",direction==="up"?"Nach oben":"Nach unten");
        card.append(move);
      }
    }
    grid.append(card);
  }
}
async function detail(item) {
  const data = await request("detail",{index:item.index});
  if (!data) return;
  const info = $("#modal");
  info.replaceChildren(el("h2",item.name),el("p",data.entity,"muted"),el("h3",item.value+" "+item.unit));
  for (const [k,v] of Object.entries({
      "Letzte Änderung":new Date(data.changed).toLocaleString("de-DE"),
      "Aktualisiert":new Date(data.updated).toLocaleString("de-DE"),
      ...data.attributes
  })) info.append(el("p",k+" · "+v));
  modal.showModal();
}
async function rename(item) {
  const name = prompt("Name der Karte im Original für alle ändern",item.name);
  if (!name || name===item.name) return;
  if (await request("rename",{index:item.index,label:item.label,name})) {
    notice.textContent="Karte im Original umbenannt.";
    refresh();
  }
}
function layout() {
  editing = true;
  const rows = $("#tiles");
  rows.replaceChildren();
  const values = snapshot.items.map(item => {
    const row = el("div","","card bar");
    const label = el("label",item.view);
    const input = document.createElement("input");
    input.value = item.name;
    input.maxLength = 80;
    label.append(input);
    row.append(label,button("↑",()=>{
      if (row.previousElementSibling) rows.insertBefore(row,row.previousElementSibling);
    }),button("↓",()=>{
      if (row.nextElementSibling) rows.insertBefore(row.nextElementSibling,row);
    }));
    rows.append(row);
    return {row,input};
  });
  $("#tools").replaceChildren(button("Abbrechen",()=>{editing=false;draw();}),button("Speichern",async()=>{
    const order = Array.from(rows.children,row=>values.findIndex(v=>v.row===row));
    const names = values.map(v=>v.input.value);
    if (await request("layout",{order,names})) {
      notice.textContent = "Gastansicht gespeichert.";
      select(current,$("#dashboard h1").textContent);
    }
  },"primary"));
}
