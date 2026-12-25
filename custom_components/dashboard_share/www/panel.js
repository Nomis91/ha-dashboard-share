import {translator} from "./language.js";
// Load the installed HA application. Only the data connection belongs to Dashboard Share.
const host = window.parent;
if (host === window || !host.dashboardShare) throw Error("No guest session");
const { initial, locale, fetchData, service, subscribe, report } = host.dashboardShare(window);
const path = initial.path;
const t=translator(locale);
document.documentElement.lang = locale;
history.replaceState(null, "", "/" + path);
window.name="ha-main-window";
window.latestJS = true;
window.frontendVersion = initial.version;
let states = initial.states;
const listeners = new Set();
const empty = () => {};
// Stop input before a read-only card or badge handles it. Leave scrolling,
// dashboard tabs and the guest menu available. Permissions are enforced by Core.
if (!initial.details && !initial.control) {
  const cardSelector = "hui-card,hui-badge,ha-card,hui-state-badge-element,hui-state-label-element";
  window.addEventListener("pointermove", ev=>{
    const path = ev.composedPath();
    const cardIndex = path.findIndex(el=>el.matches?.(cardSelector));
    if (cardIndex < 0) return;
    // Apply inside shadow roots too, where cards can define their own cursor.
    for (const element of path.slice(0, cardIndex + 1)) {
      if (element.style && element.style.cursor !== "default") {
        element.style.setProperty("cursor","default","important");
      }
    }
  },true);
  function blockCardInput(ev) {
    if (ev.type.startsWith("key") && !["Enter"," ","Spacebar","ArrowUp","ArrowDown","ArrowLeft","ArrowRight","Home","End"].includes(ev.key)) return;
    if (!ev.composedPath().some(el=>el.matches?.(cardSelector))) return;
    ev.stopImmediatePropagation();
    if (ev.cancelable && !ev.type.startsWith("touch")) ev.preventDefault();
  }
  for (const type of ["pointerdown","pointerup","mousedown","mouseup","touchstart","touchend","click","dblclick","auxclick","contextmenu","keydown","keyup","action"]) {
    window.addEventListener(type,blockCardInput,{capture:true,passive:type.startsWith("touch")});
  }
}
const panel = {
  component_name:"lovelace", url_path:path, title:initial.title, icon:"mdi:view-dashboard",
  config:{mode:initial.mode || "storage"}, require_admin:false
};
const config = {
  latitude:0,longitude:0,elevation:0,location_name:initial.title,
  time_zone:initial.zone,unit_system:initial.units,language:locale,currency:initial.currency,
  components:["lovelace","frontend",...(initial.history?["history","recorder"]:[]),...new Set(Object.keys(states).map(k=>k.split(".")[0]))],
  version:initial.version,config_dir:"",whitelist_external_dirs:[],allowlist_external_dirs:[],
  allowlist_external_urls:[],config_source:"storage",safe_mode:false,recovery_mode:false,
  state:"RUNNING",external_url:null,internal_url:null,country:null
};
const user = {id:"guest",name:t("guest"),is_admin:false,is_owner:false,credentials:[],
  mfa_modules:[],is_active:true,system_generated:false};
// Home Assistant counts a request with an empty token as a failed login and may ban
// the address. Reject REST calls of cards and dialogs before they leave the browser.
const auth = {data:{hassUrl:location.origin,access_token:"",expires:0},accessToken:"",expired:true,
  refreshAccessToken:async()=>unsupported("REST")};
const userData = {language:locale,showAdvanced:false,default_panel:path};
function unsupported(type) {
  throw Object.assign(new Error(t("unsupported_op")+" · "+type),{code:"unauthorized"});
}
// Substitute only explicit state reads. Never send guest expressions to HA's template engine.
const templateListeners=new Set();
function render(text) {
  const value=text.replace(/\{\{\s*states\(\s*['"]([a-z0-9_]+\.[a-z0-9_]+)['"]\s*\)\s*\}\}/g,
      (_,id)=>states[id]?.s??"unknown").replace(
        /\{\{\s*state_attr\(\s*['"]([a-z0-9_]+\.[a-z0-9_]+)['"]\s*,\s*['"]([\w-]+)['"]\s*\)\s*\}\}/g,
        (_,id,key)=>states[id] && Object.hasOwn(states[id].a,key)?String(states[id].a[key]):"None");
  if (/\{[{%#]/.test(value)) report("template");
  return value;
}
const historyListeners=new Set();
async function historyData(msg) {
  const ids=(msg.entity_ids||[]).filter(id=>Object.hasOwn(states,id));
  if(!initial.history||!ids.length) return {};
  const result={};
  for(let i=0;i<ids.length;i+=16){
    const data=await fetchData("history",{entities:ids.slice(i,i+16)});
    if(data?.states) Object.assign(result,data.states);
  }
  const start=Date.parse(msg.start_time)/1000||0;
  const end=Date.parse(msg.end_time)/1000||Infinity;
  for(const id of Object.keys(result))
    result[id]=result[id].filter(r=>r.lu>=start && r.lu<=end);
  return result;
}
// One request waits for the answers of all live views on the page.
const live=new Map();
let listening=false;
async function listen() {
  if(listening) return;
  listening=true;
  for(let failed=0;live.size && failed<5;){
    const next=await fetchData("camera_events",{sessions:[...live.keys()]});
    failed=next?0:failed+1;
    if(!next) await new Promise(done=>setTimeout(done,2000));
    for(const [session,events] of Object.entries(next?.events||{})) for(const event of events) {
      live.get(session)?.(event.type==="error"?{...event,message:t("no_live")}:event);
      if(event.type==="error") live.delete(session);
    }
  }
  listening=false;
}
async function camera(msg,op,args={}) {
  if(!initial.camera||!Object.hasOwn(states,msg.entity_id)) return unsupported(msg.type);
  return await fetchData("camera_"+op,{entity:msg.entity_id,...args}) ?? unsupported(msg.type);
}
async function statistics(msg,kind,ids) {
  const entities=(ids||[]).filter(id=>Object.hasOwn(states,id));
  if(!initial.statistics||!entities.length) return unsupported(msg.type);
  const parts=[];
  for(let i=0;i<entities.length;i+=4){
    const data=await fetchData("statistics",{...msg,kind,entities:entities.slice(i,i+4)});
    if(!data) return unsupported(msg.type);
    parts.push(data.result);
  }
  return kind==="metadata"?parts.flat():Object.assign({},...parts);
}
const conn = {
  connected:true,haVersion:initial.version,options:{auth},
  addEventListener:empty,removeEventListener:empty,suspendReconnectUntil:empty,
  suspend:empty,close:empty,sendMessage:empty,ping:async()=>{},
  subscribeEvents:async()=>empty,
  async subscribeMessage(callback,msg) {
    switch (msg.type) {
      case "subscribe_entities":
        listeners.add(callback);
        callback({a:states});
        return ()=>listeners.delete(callback);
      case "frontend/subscribe_user_data": callback({value:userData}); break;
      case "frontend/subscribe_system_data": callback({value:{}}); break;
      case "frontend/subscribe_extra_js": break;
      case "weather/subscribe_forecast":{
        if(!Object.hasOwn(states,msg.entity_id)) return unsupported(msg.type);
        const load=async()=>{
          const data=await fetchData("forecast",{entity:msg.entity_id,kind:msg.forecast_type});
          if(data) callback(data);
        };
        await load();
        const timer=setInterval(load,900000);
        return ()=>clearInterval(timer);
      }
      case "history/stream":{
        const past=await historyData(msg);
        callback({states:past,start_time:Date.parse(msg.start_time)/1000,end_time:Date.now()/1000});
        if(msg.end_time || !initial.history) return empty;
        const update=changed=>{
          const values={};
          for(const [id,state] of Object.entries(changed))
            if(msg.entity_ids.includes(id)) values[id]=[{s:state.s,lu:Date.now()/1000}];
          if(Object.keys(values).length) callback({states:values});
        };
        historyListeners.add(update);
        return ()=>historyListeners.delete(update);
      }
      case "camera/webrtc/offer":{
        const {session}=await camera(msg,"offer",{offer:msg.offer});
        live.set(session,callback);
        callback({type:"session",session_id:session});
        listen();
        return ()=>{if(live.delete(session)) fetchData("camera_close",{session})};
      }
      case "render_template":{
        if (typeof msg.template!=="string") return unsupported(msg.type);
        const update=()=>callback({result:render(msg.template),listeners:{all:false,domains:[],entities:[],time:false}});
        update();
        templateListeners.add(update);
        return ()=>templateListeners.delete(update);
      }
      default: console.debug("Guest subscription",msg.type);
    }
    return empty;
  },
  async sendMessagePromise(msg) {
    switch (msg.type) {
      case "auth/current_user": return user;
      case "get_config": return config;
      case "get_panels": return {[path]:panel};
      case "get_services": return {};
      case "lovelace/info": return {mode:"storage",resource_mode:"storage"};
      case "lovelace/resources": return initial.resources;
      case "lovelace/config":
        if (msg.url_path && msg.url_path!==path) return unsupported(msg.type);
        return structuredClone(initial.config);
      case "frontend/get_themes": return initial.themes;
      case "frontend/get_translations": case "frontend/get_icons": return {resources:{}};
      case "brands/access_token":return {access_token:"",expires_in:3600};
      case "frontend/get_version": return {version:initial.version};
      case "frontend/get_user_data": return {value:userData};
      case "frontend/get_system_data": return {value:{}};
      case "config/entity_registry/list_for_display":
        return {entities:Object.keys(states).map(ei=>({ei,pl:ei.split(".")[0],lb:[]})),entity_categories:{}};
      case "config/device_registry/list": case "config/area_registry/list":
      case "config/floor_registry/list": case "config/label_registry/list":
      case "config/entity_registry/list": case "repairs/list_issues":
      case "config_entries/get": case "lovelace/dashboards/list": return [];
      case "history/history_during_period":return historyData(msg);
      case "auth/sign_path":{
        // Cards ask Home Assistant to sign the still picture. Use the guest link instead.
        const id=/^\/api\/camera_proxy\/(camera\.\w+)$/.exec(msg.path)?.[1];
        const picture=states[id]?.a.entity_picture;
        return picture?{path:picture+"&t="+Date.now()}:unsupported(msg.type);
      }
      case "camera/capabilities": return camera(msg,"info");
      case "camera/webrtc/get_client_config": return camera(msg,"config");
      case "camera/webrtc/candidate":
        return camera(msg,"candidate",{session:msg.session_id,candidate:msg.candidate});
      case "recorder/statistic_during_period": return statistics(msg,"period",[msg.statistic_id]);
      case "recorder/statistics_during_period": return statistics(msg,"series",msg.statistic_ids);
      case "recorder/get_statistics_metadata": return statistics(msg,"metadata",msg.statistic_ids);
      case "recorder/info":return {recording:initial.history,migration_in_progress:false};
      case "call_service":{
        const args = {...msg.service_data};
        const target = msg.target || {};
        let id = target.entity_id ?? args.entity_id;
        if (Array.isArray(id) && id.length===1) id = id[0];
        if (Object.keys(target).some(k=>k!=="entity_id") || !Object.hasOwn(states,id) || !initial.control) {
          return;
        }
        delete args.entity_id;
        await service({domain:msg.domain,service:msg.service,entity:id,data:args});
        return {context:{id:"guest"},response:null};
      }
      default:
        console.debug("Guest request",msg.type);
        return unsupported(msg.type);
    }
  }
};
subscribe(next=>{
  const removed = Object.keys(states).filter(k=>!(k in next));
  const added = Object.fromEntries(Object.entries(next).filter(([id,state])=>
    JSON.stringify(state)!==JSON.stringify(states[id])));
  states=next;
  if (removed.length || Object.keys(added).length) {
    for(const update of templateListeners) update();
    for(const update of historyListeners) update(added);
    for (const listener of listeners) listener({a:added,r:removed});
  }
});
function guard(ev) {
  const id = ev.detail?.entityId ?? ev.detail?.dialogParams?.entityId;
  if (!initial.details || (id && !Object.hasOwn(states,id))) {
    ev.stopImmediatePropagation();
    ev.preventDefault();
  }
}
window.addEventListener("hass-more-info",guard,true);
window.addEventListener("show-dialog",ev=>{
  if (/more-info/.test(ev.detail?.dialogTag||"")) guard(ev);
},true);
window.hassConnection=Promise.resolve({auth,conn});
window.__haLoadExtraModules=()=>initial.modules.forEach(url=>import(url).catch(()=>report("module")));
await import(initial.app);
const root = document.createElement("home-assistant");
document.body.appendChild(root);

// Home Assistant renders the shell asynchronously in nested shadow roots.
function waitForChild(container, selector) {
  return new Promise(resolve => {
    const observer = new MutationObserver(find);
    function find() {
      const child = container.querySelector(selector);
      if (!child) return;
      observer.disconnect();
      resolve(child);
    }
    observer.observe(container, {childList:true, subtree:true});
    find();
  });
}

async function hideGuestSidebarItems() {
  await root.updateComplete;
  const main = await waitForChild(root.shadowRoot, "home-assistant-main");
  await customElements.whenDefined("home-assistant-main");
  await main.updateComplete;
  const sidebar = await waitForChild(main.shadowRoot, "ha-sidebar");
  await customElements.whenDefined("ha-sidebar");
  await sidebar.updateComplete;
  const style = document.createElement("style");
  style.textContent = '#sidebar-notifications, #sidebar-profile, a[href="/profile"] { display: none !important; }';
  sidebar.shadowRoot.append(style);
}
void hideGuestSidebarItems();
