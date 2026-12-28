// Minimal consumer of panel.js for the synthetic browser fixture only.
// No HA imports. Interactions go through the real guest connection and HTTP API.
const {conn} = await window.hassConnection;
const ask = (type, options = {}) => conn.sendMessagePromise({type, ...options});
const config = await ask("lovelace/config");
const {language} = await ask("get_config");
for (const {url} of await ask("lovelace/resources")) await import(url);

function add(parent, name, text = "") {
  const element = document.createElement(name);
  element.textContent = text;
  parent.append(element);
  return element;
}
customElements.define("ha-sidebar", class extends HTMLElement {
  connectedCallback() {
    const shadow = this.attachShadow({mode:"open"});
    for (const id of ["notifications", "profile"]) add(shadow, "a", id).id = "sidebar-" + id;
  }
});
customElements.define("home-assistant-main", class extends HTMLElement {
  connectedCallback() { add(this.attachShadow({mode:"open"}), "ha-sidebar"); }
});
customElements.define("home-assistant", class extends HTMLElement {
  async connectedCallback() {
    this.hass = {language};
    const root = this.attachShadow({mode:"open"});
    add(root, "home-assistant-main");
    const nav = add(root, "nav");
    const content = add(root, "main");
    const states = {};
    let tile;
    await conn.subscribeMessage(({a, r = []}) => {
      Object.assign(states, a);
      for (const key of r) delete states[key];
      if (tile) tile.textContent = Number(states[tile.id]?.s).toLocaleString(language);
    }, {type:"subscribe_entities"});
    const show = view => {
      content.replaceChildren();
      for (const card of view.cards ?? view.sections.flatMap(section => section.cards)) {
        const wrapper = add(content, "hui-card");
        if (card.type === "tile" && states[card.entity]) {
          tile = add(wrapper, "hui-tile-card", Number(states[card.entity].s).toLocaleString(language));
          tile.id = card.entity;
          tile.onclick = () => {
            const event = new CustomEvent("hass-more-info", {
              cancelable:true, detail:{entityId:card.entity}
            });
            if (!window.dispatchEvent(event)) return;
            const dialog = add(content, "dialog");
            add(dialog, "button", "Schließen").onclick = () => dialog.close();
            dialog.showModal();
          };
        } else if (card.type === "entities") {
          const id = card.entities[0];
          const row = add(wrapper, "hui-entities-card");
          const toggle = add(row, "button");
          toggle.role = "switch";
          toggle.ariaChecked = String(states[id]?.s === "on");
          add(toggle, "span", id).className = "switch";
          toggle.onclick = () => ask("call_service", {
            domain:id.split(".")[0], service:"toggle", target:{entity_id:id}
          });
        } else if (card.type === "picture") {
          add(wrapper,"img").src = card.image;
        } else if (card.type.startsWith("custom:")) {
          const el = add(wrapper, card.type.slice(7));
          el.setConfig?.(card);
        } else if (card.type === "markdown") {
          conn.subscribeMessage(({result}) => wrapper.textContent = result,
            {type:"render_template", template:card.content});
        }
      }
    };
    for (const view of config.views) {
      const tab = add(nav, "button", view.title);
      tab.role = "tab";
      tab.onclick = () => show(view);
    }
    show(config.views[0]);
  }
});
