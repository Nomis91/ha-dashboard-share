"""Scoped native Lovelace data and optional single-entity controls."""

import math
import re
from ipaddress import ip_address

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


def compressed(state, details, attributes, picture=None):
    keys = DISPLAY | EXTRA if details else DISPLAY
    if attributes:
        keys = keys | set(selectable(state)).intersection(attributes)
    shown = {k: v for k, v in state.attributes.items() if k in keys}
    if picture:
        shown["entity_picture"] = picture
    return {
        "s": state.state,
        "a": shown,
        "lc": state.last_changed.timestamp() if details else 0,
        "lu": state.last_updated.timestamp() if details else 0,
        "c": "guest",
    }


CANDIDATE = re.compile(
    r"candidate:\S+ \d+ (?i:udp|tcp) \d+ (\S+) \d+ typ [a-z]+(?: [!-~]+)*"
)
CODEC = re.compile(r"a=rtpmap:\d+ [^/]+/\d+(?:/\d+)?")


def outside(candidate):
    """Tell whether go2rtc may contact this address. Keep guests out of the home.

    Browsers hide local addresses behind random names. A guest at home still
    connects, because go2rtc answers the address a browser calls from.
    """
    found = CANDIDATE.fullmatch(candidate)
    if not found:
        # An empty candidate ends the list.
        return not candidate
    if re.fullmatch(r"[0-9a-f-]{36}\.local", found[1]):
        return True
    try:
        address = ip_address(found[1])
    except ValueError:
        return False
    return address.is_global and not (address.is_multicast or address.is_reserved)


def harmless(line):
    name = line.lower()
    if name.startswith("a=candidate"):
        return outside(line[2:])
    # A codec without a clock rate crashes go2rtc before 1.11.
    return not name.startswith("a=rtpmap") or CODEC.fullmatch(line)


def clean_offer(offer):
    """Drop lines that make go2rtc contact devices in the home or crash."""
    return "\r\n".join([*filter(harmless, offer.splitlines()), ""])


def receive_only(offer):
    """Let guests without control watch and listen, but never talk through a camera."""
    result = []
    media = undecided = False
    for line in [*offer.splitlines(), "m="]:
        name = line.lower()
        if line.startswith("m="):
            # Without a direction, a media section sends and receives.
            if undecided:
                result.append("a=recvonly")
            media = undecided = name.startswith(("m=audio", "m=video"))
        # Parsers accept a value behind the name, as in "a=sendrecv:x".
        elif media and name.startswith(("a=sendrecv", "a=recvonly")):
            undecided, line = False, "a=recvonly"
        elif media and name.startswith(("a=sendonly", "a=inactive")):
            undecided, line = False, "a=inactive"
        result.append(line)
    return "\r\n".join([*result[:-1], ""])


def bounded(value, minimum, maximum):
    check(
        type(value) in (float, int)
        and minimum <= value <= maximum
        and math.isfinite(value)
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
    if domain in ("light", "switch", "input_boolean", "fan") and op in (
        "toggle",
        "turn_on",
        "turn_off",
    ):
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
