"""Index Lovelace references for state and write permissions."""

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


def tab_catalog(config):
    """Use a unique path or title, never the position of a view."""
    tabs = []
    for index, view in enumerate(config.get("views", [])):
        if not isinstance(view, dict):
            continue
        path, title = view.get("path"), view.get("title")
        key = None
        if isinstance(path, str) and path:
            key = "path:" + path
        elif isinstance(title, str) and title:
            key = "title:" + title
        tabs.append(
            {"key": key, "title": title or path or f"#{index + 1}", "index": index}
        )
    counts = Counter(tab["key"] for tab in tabs)
    for tab in tabs:
        if counts[tab["key"]] != 1:
            tab["key"] = None
    return tabs


def scoped(config, grant):
    """Return only authorized views and their original positions for write-back."""
    if "tabs" not in grant:
        return config, None
    keys = grant["tabs"]
    check(
        isinstance(keys, list) and keys and all(isinstance(k, str) and k for k in keys),
        "invalid_tabs",
        403,
    )
    selected = set(keys)
    positions = [t["index"] for t in tab_catalog(config) if t["key"] in selected]
    check(
        len(positions) == len(keys) == len(selected) and "strategy" not in config,
        "invalid_tabs",
        403,
    )
    return {**config, "views": [config["views"][i] for i in positions]}, positions


def guest_cards(config, allow_fp2=False, entities=None):
    """Filter FP2 cards before indexing or sending a guest copy. Never edit storage."""

    def visit(value):
        if isinstance(value, list):
            return [visit(item) for item in value]
        if not isinstance(value, dict):
            return value
        kind = value.get("type")
        fp2 = isinstance(kind, str) and kind.lower().startswith("custom:fp2-")
        if fp2 and not allow_fp2:
            # A panel view still needs one card. Keep its slot but send no private fields.
            return {"type": "markdown", "content": "🔒"}
        result = {key: visit(item) for key, item in value.items()}
        if fp2 and entities is not None:
            plan = result.get("floorplan")
            if isinstance(plan, dict) and isinstance(plan.get("elements"), list):
                plan["elements"] = [
                    item
                    for item in plan["elements"]
                    if isinstance(item, dict)
                    and isinstance(item.get("entity"), str)
                    and item["entity"] in entities
                ]
        return result

    return visit(config)


def references(config):
    """Index configured entities independently of Lovelace rendering."""
    result = {}
    counts = Counter()
    overlays = {}

    def visit(node, view, siblings=None, position=None):
        if isinstance(node, str):
            node = {"entity": node}
        if not isinstance(node, dict) or any(
            isinstance(c, dict) and c.get("condition") == "user"
            for c in node.get("visibility") or []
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
        kind = node.get("type")
        if isinstance(kind, str) and kind.lower().startswith("custom:fp2-"):
            plan = node.get("floorplan")
            if isinstance(plan, dict) and isinstance(plan.get("elements"), list):
                for element in plan["elements"]:
                    if isinstance(element, dict) and isinstance(
                        element.get("entity"), str
                    ):
                        overlays.setdefault(element["entity"], view)
        # State dependencies of conditions, custom cards, subviews, graphs and badges.
        # Only direct entries in a cards array qualify for original edits.
        for key in (
            "card",
            "header",
            "footer",
            "entity_id",
            "camera_image",
            "weather_entity",
            "sensor",
            "media_player",
        ):
            child = node.get(key)
            if isinstance(child, (str, dict)):
                visit(child, view)
        for key in (
            "sections",
            "cards",
            "entities",
            "badges",
            "conditions",
            "visibility",
            "elements",
            "chips",
            "series",
            "entity_id",
            "triggers_update",
            "children",
        ):
            children = node.get(key)
            if isinstance(children, list):
                for position, child in enumerate(children):
                    visit(child, view, children if key == "cards" else None, position)

    for index, view in enumerate(config.get("views", [])):
        if not isinstance(view, dict) or view.get("visible", True) is not True:
            continue
        title = view.get("title")
        visit(view, title if isinstance(title, str) and title else f"#{index + 1}")
    # A floor-plan label is not a second editable card.
    for eid, view_title in overlays.items():
        if eid not in result:
            visit(eid, view_title)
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
        "neighbors",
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


def validate_grant(request, refs, storage):
    ids = request.get("entities")
    check(
        isinstance(ids, list)
        and len(ids) <= 500
        and all(isinstance(eid, str) and eid in refs for eid in ids)
        and len(set(ids)) == len(ids),
        "invalid_entities",
    )
    check(type(request.get("fp2", False)) is bool)
    mode = request.get("edit")
    check(mode in ("none", "original") and type(request.get("details")) is bool)
    if mode == "original":
        check(
            storage and any(refs[eid]["card"] is not None for eid in ids),
            "no_editable",
        )
    check(
        request.get("native") is True
        and all(
            type(request.get(right, False)) is bool
            for right in ("control", "history", "statistics", "camera")
        ),
        "approval_required",
    )
    return {
        "entities": ids,
        "edit": mode,
        "details": request["details"],
        "native": True,
        "fp2": request.get("fp2", False),
        "control": request.get("control", False),
        "history": request.get("history", False),
        "statistics": request.get("statistics", False),
        "camera": request.get("camera", False),
    }


def renamed_config(config, eid, new_name, old_name):
    """Accept just a plain label. Keep service targets and all other fields intact."""
    label = string(new_name, 60).strip()
    check(re.fullmatch(r"[\w .,+°%()/-]{1,60}", label), "invalid_label")
    updated = deepcopy(config)
    ref = references(updated).get(eid)
    check(
        ref and ref["card"] is not None and ref["label"] == old_name,
        "card_changed",
        409,
    )
    ref["card"]["name"] = label
    return updated
