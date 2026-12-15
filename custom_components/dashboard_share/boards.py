"""Project Lovelace onto explicit entity references. Never render arbitrary card data."""

import re
from collections import Counter
from copy import deepcopy

from .access import check, string

EDITABLE = {"tile", "entity", "button", "gauge", "sensor", "light"}
ENTITY = re.compile(r"[a-z0-9_]+\.[a-z0-9_]+")
DETAILS = (
    "temperature",
    "current_temperature",
    "current_humidity",
    "brightness",
    "battery_level",
    "device_class",
    "state_class",
    "hvac_action",
    "current_position",
    "last_triggered",
    "color_temp_kelvin",
    "percentage",
)


def references(config):
    """Walk presentation fields only. Skip conditional/hidden content and actions."""
    result = {}
    counts = Counter()

    def visit(node, view, siblings=None, position=None):
        if isinstance(node, str):
            node = {"entity": node}
        if (
            not isinstance(node, dict)
            or node.get("visibility")
            or node.get("conditions")
            or node.get("type") == "conditional"
            or node.get("entity_id")
        ):
            return
        eid = node.get("entity")
        if isinstance(eid, str) and ENTITY.fullmatch(eid):
            counts[eid] += 1
            label = node.get("name")
            if not isinstance(label, str):
                label = ""
            result.setdefault(
                eid,
                {
                    "view": view,
                    "label": label,
                    "siblings": siblings,
                    "position": position,
                    "card": node
                    if siblings is not None
                    and node.get("type") in EDITABLE
                    and isinstance(node.get("name", ""), str)
                    else None,
                },
            )
        for key in ("sections", "cards", "entities", "badges"):
            children = node.get(key)
            if isinstance(children, list):
                for position, child in enumerate(children):
                    visit(child, view, children if key == "cards" else None, position)

    for index, view in enumerate(config.get("views", [])):
        if (
            not isinstance(view, dict)
            or view.get("subview")
            or view.get("visible", True) is not True
        ):
            continue
        title = view.get("title")
        visit(
            view, title if isinstance(title, str) and title else f"Ansicht {index + 1}"
        )
    for eid, count in counts.items():
        if count > 1:
            result[eid]["card"] = None
    return result


def display_name(state, ref):
    return ref["label"] or str(state.attributes.get("friendly_name") or state.entity_id)


def tile(state, ref, index, mode, alias):
    item = {
        "index": index,
        "view": ref["view"],
        "name": alias or display_name(state, ref),
        "value": state.state,
        "unit": str(state.attributes.get("unit_of_measurement") or ""),
    }
    if mode == "original":
        item["editable"] = ref["card"] is not None
    return item


def neighbors(refs, eid, allowed):
    """Only allow immediate, approved siblings. Never cross a hidden card."""
    ref = refs[eid]
    if ref["card"] is None:
        return {}
    siblings = ref["siblings"]
    result = {}
    for direction, delta in (("up", -1), ("down", 1)):
        pos = ref["position"] + delta
        if not 0 <= pos < len(siblings):
            continue
        card = siblings[pos]
        if not isinstance(card, dict):
            continue
        other = card.get("entity")
        if (
            isinstance(other, str)
            and other in allowed
            and refs.get(other, {}).get("card") is card
        ):
            result[direction] = other
    return result


def moved_config(config, eid, other, allowed):
    updated = deepcopy(config)
    refs = references(updated)
    check(
        other in neighbors(refs, eid, allowed).values(),
        "Nur benachbarte freigegebene Karten lassen sich tauschen.",
        409,
    )
    cards = refs[eid]["siblings"]
    i, j = refs[eid]["position"], refs[other]["position"]
    cards[i], cards[j] = cards[j], cards[i]
    return updated


def details(state):
    return {
        "entity": state.entity_id,
        "changed": state.last_changed.isoformat(),
        "updated": state.last_updated.isoformat(),
        "attributes": {
            key: str(state.attributes[key])
            for key in DETAILS
            if key in state.attributes
        },
    }


def validate_grant(request, previous, refs, storage):
    ids = request.get("entities")
    check(
        isinstance(ids, list)
        and 1 <= len(ids) <= 500
        and all(isinstance(eid, str) and eid in refs for eid in ids)
        and len(set(ids)) == len(ids),
        "Je Dashboard 1–500 gültige Entitäten auswählen.",
    )
    mode = request.get("edit")
    check(
        mode in ("none", "guest", "original") and type(request.get("details")) is bool
    )
    if mode == "original":
        check(
            storage and any(refs[eid]["card"] is not None for eid in ids),
            "Keine direkt bearbeitbaren Karten im ausgewählten Storage-Dashboard.",
        )
    aliases = previous.get("aliases", {}) if mode == "guest" else {}
    return {
        "entities": ids,
        "edit": mode,
        "details": request["details"],
        "aliases": {k: v for k, v in aliases.items() if k in ids},
    }


def edit_guest(grant, request):
    order = request.get("order")
    names = request.get("names")
    ids = grant["entities"]
    check(
        isinstance(order, list)
        and all(type(i) is int for i in order)
        and sorted(order) == list(range(len(ids)))
    )
    check(isinstance(names, list) and len(names) == len(ids))
    aliases = {
        eid: string(label, 80).strip() for eid, label in zip(ids, names, strict=True)
    }
    return {
        **grant,
        "entities": [ids[i] for i in order],
        "aliases": {eid: v for eid, v in aliases.items() if v},
    }


def renamed_config(config, eid, new_name, old_name):
    """Accept just a plain label. Keep service targets and all other fields intact."""
    label = string(new_name, 60).strip()
    check(re.fullmatch(r"[\w .,+°%()/-]{1,60}", label), "Einfachen Kartennamen wählen.")
    updated = deepcopy(config)
    ref = references(updated).get(eid)
    check(
        ref and ref["card"] is not None and ref["label"] == old_name,
        "Karte wurde verändert. Bitte neu laden.",
        409,
    )
    ref["card"]["name"] = label
    return updated
