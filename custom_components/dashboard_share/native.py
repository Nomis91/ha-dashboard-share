"""Scoped native Lovelace data and optional single-entity controls."""

import math
import re

from .access import check

# These fields are displayed by native cards even outside the more-info dialog.
DISPLAY = set(
    """
friendly_name icon unit_of_measurement device_class state_class supported_features
brightness color_mode supported_color_modes rgb_color hs_color xy_color color_temp_kelvin
min_color_temp_kelvin max_color_temp_kelvin min max step mode options
temperature current_temperature current_humidity hvac_modes hvac_action min_temp max_temp
target_temp_step target_temp_high target_temp_low preset_modes preset_mode fan_modes fan_mode
current_position percentage percentage_step wind_speed wind_speed_unit wind_bearing
humidity pressure pressure_unit visibility visibility_unit temperature_unit precipitation_unit
attribution media_title media_artist media_duration media_position volume_level is_volume_muted
""".split()
)
# Additional built-in fields require the detail permission.
EXTRA = set(
    "last_triggered battery_level color_temp remaining duration finishes_at next_dawn next_dusk next_rising next_setting".split()
)


PRIVATE = re.compile(
    r"token|secret|password|credential|api_?key|auth|cookie|entity_picture|url|signature|session|address",
    re.I,
)


def selectable(state):
    """Offer extra scalar values. Recheck types and names on every read."""
    return sorted(
        k
        for k, v in state.attributes.items()
        if k not in DISPLAY
        and isinstance(k, str)
        and not PRIVATE.search(k)
        and (
            type(v) in (bool, int, float)
            or (
                isinstance(v, str)
                and len(v) <= 1024
                and "://" not in v
                and not PRIVATE.search(v)
            )
        )
    )


def compressed(state, details, attributes):
    keys = DISPLAY | EXTRA if details else DISPLAY
    if attributes:
        keys = keys | set(selectable(state)).intersection(attributes)
    return {
        "s": state.state,
        "a": {k: v for k, v in state.attributes.items() if k in keys},
        "lc": state.last_changed.timestamp() if details else 0,
        "lu": state.last_updated.timestamp() if details else 0,
        "c": "guest",
    }


def bounded(value, minimum, maximum):
    check(
        type(value) in (float, int)
        and minimum <= value <= maximum
        and math.isfinite(value)
    )


SWITCHABLE = ("light", "switch", "input_boolean", "fan")
SWITCH_ACTIONS = ("toggle", "turn_on", "turn_off")


def permitted_service(domain, op):
    return (domain in SWITCHABLE and op in SWITCH_ACTIONS) or (domain, op) in (
        ("input_number", "set_value"),
        ("input_select", "select_option"),
    )


def action(state, request):
    """No generic service forwarding, templates, areas, device targets or scripts."""
    eid = state.entity_id
    domain = eid.split(".", 1)[0]
    op = request.get("service")
    args = request.get("data", {})
    check(
        isinstance(args, dict)
        and isinstance(op, str)
        and request.get("domain") == domain,
        status=403,
    )
    args = args.copy()
    check(permitted_service(domain, op), status=403)
    if domain in SWITCHABLE:
        if domain == "light" and op == "turn_on":
            for k, hi in (
                ("brightness", 255),
                ("brightness_pct", 100),
                ("color_temp_kelvin", 10000),
            ):
                if k in args:
                    bounded(args[k], 0, hi)
                    if k == "color_temp_kelvin":
                        check(args[k] >= 1000)
            check(set(args) <= {"brightness", "brightness_pct", "color_temp_kelvin"})
        else:
            check(not args)
    elif domain == "input_number" and op == "set_value":
        check(set(args) == {"value"})
        bounded(args["value"], state.attributes["min"], state.attributes["max"])
    elif domain == "input_select" and op == "select_option":
        check(
            set(args) == {"option"}
            and args["option"] in state.attributes.get("options", ())
        )
    else:
        check(False, status=403)
    return domain, op, {"entity_id": eid, **args}
