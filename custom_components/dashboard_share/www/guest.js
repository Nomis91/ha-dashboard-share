import {language,translator,languages} from "./language.js";
const $=s=>document.querySelector(s);
const login=$("#login"), dashboard=$("#dashboard"), notice=$("#notice"), menu=$("dialog");
let token="", current="", serial=0, timer, live, t;
for (const [code,name] of languages) $("#lang").add(new Option(name,code));
function localize(locale) {
  $("#lang").value=document.documentElement.lang=locale;
  t=translator(locale);
  $("#close").ariaLabel=t("close");
  $("#lang").ariaLabel=t("language");
  $("h1").textContent=t("access");
  $("#guest-help").textContent=t("guest_help");
  $("label span").textContent=t("username");
  $("label:nth-of-type(2) span").textContent=t("password");
  $("#login button").textContent=t("sign_in");
  $("#logout").textContent=t("sign_out");
  notice.textContent="";
}
localize(language(new URLSearchParams(location.search).get("lang") ?? navigator.language));
$("#lang").onchange=()=>localize($("#lang").value);
function reset(message="") {
  ++serial;
  clearTimeout(timer);
  token=current="";
  delete window.dashboardShare;
  live=null;
  menu.close();
  $("#mount").replaceChildren();
  $("nav").replaceChildren();
  $("#tools").replaceChildren();
  $("#status").textContent="";
  dashboard.hidden=true;
  $("main").hidden=$("header").hidden=false;
  login.reset();
  notice.textContent=message;
}
function button(text,fn) {
  const el=document.createElement("button");
  el.textContent=text; el.type="button"; el.onclick=fn;
  el.className="secondary";
  return el;
}
function report() {
  $("#status").textContent=t("unsupported");
}
// The card shows the problem itself. Neither open the menu nor end the session.
const quiet=["statistics","camera_info","camera_config","camera_offer","camera_candidate","camera_events","camera_close"];
async function request(op, body={}) {
  const seq=serial;
  try {
    const response=await fetch("/api/dashboard_share/session", {
      method:"POST",keepalive:op==="logout",credentials:"omit",cache:"no-store",signal:AbortSignal.timeout(15000),
      headers:{"Content-Type":"application/json","X-Guest-Session":token},
      body:JSON.stringify({...body,op,lang:$("#lang").value,board:current,revision:body.revision??live?.revision})
    });
    const data=await response.json();
    if (seq!==serial) return null;
    if (response.ok) return data;
    if (op==="control" && response.status===403 && data.code==="forbidden") return null;
    if (quiet.includes(op)) return null;
    const message=data.message||t("denied");
    if (!token) notice.textContent=message;
    else if (["control","rename","move","forecast","history"].includes(op)) {
      $("#status").textContent=message;
      if (!menu.open) menu.showModal();
    } else reset(message);
  } catch {
    if(seq===serial && !quiet.includes(op)) reset(t("disconnected"));
  }
  return null;
}
$("#logout").onclick=()=>{request("logout");reset()};
$("#close").onclick=()=>menu.close();
$("#options").onclick=async()=>{
  menu.showModal();
  if (live?.edit!=="original") return;
  const data=await request("read");
  if (!data) return;
  const tools=$("#tools");
  tools.replaceChildren();
  const hint=document.createElement("p");
  hint.textContent=t("original_warning");
  tools.append(hint);
  for (const item of data.items.filter(item=>item.editable)) {
    const row=document.createElement("div");
    row.className="actions";
    row.append(item.name);
    const save=async(op,values)=>{
      if(await request(op,{...values,revision:data.revision,index:item.index})) select(current);
    };
    row.append(button(t("rename"),()=>{
      const name=prompt(t("card_name"),item.name);
      if(name && name!==item.name) save("rename",{label:item.label,name});
    }));
    for (const [dir,symbol] of [["up","↑"],["down","↓"]]) if(item[dir]!==undefined)
      row.append(button(symbol,()=>save("move",{other:item[dir]})));
    tools.append(row);
  }
};
window.addEventListener("pagehide",()=>{if(token) request("logout");reset()});
login.onsubmit=async ev=>{
  ev.preventDefault();
  const btn=login.querySelector("button");
  btn.disabled=true;
  const data=await request("login",Object.fromEntries(new FormData(login)));
  btn.disabled=false;
  login.reset();
  if(!data) return;
  token=data.token;
  const list=await request("list");
  if(!list) return;
  const entries=Object.entries(list.boards);
  if(!entries.length) return reset(t("no_shares"));
  for(const [key,title] of entries) $("nav").append(button(title,()=>select(key)));
  await select(entries[0][0]);
};
async function select(key) {
  const seq=++serial;
  current=key;
  clearTimeout(timer);
  menu.close();
  $("#mount").replaceChildren();
  $("#tools").replaceChildren();
  $("#status").textContent="";
  const initial=await request("open");
  if(!initial||seq!==serial) return;
  live=initial;
  $("main").hidden=$("header").hidden=true;
  dashboard.hidden=false;
  const frame=document.createElement("iframe");
  frame.title=live.title;
  let notify;
  window.dashboardShare=win=>{
    if(win!==frame.contentWindow||seq!==serial) throw Error("Expired");
    return {fetchData:(op,args)=>["history","forecast",...quiet].includes(op)?request(op,args):null,initial:structuredClone(live),locale:$("#lang").value,service:args=>request("control",args),
      subscribe:fn=>{notify=fn},report};
  };
  frame.src="/api/dashboard_share/panel.html";
  $("#mount").append(frame);
  const poll=async()=>{
    const result=await request("update");
    if(!result||seq!==serial) return;
    if(result.config_id!==live.config_id) return select(key);
    notify?.(result.states);
    timer=setTimeout(poll,4000);
  };
  timer=setTimeout(poll,4000);
}
