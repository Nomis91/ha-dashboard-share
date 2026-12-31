"""Permissions shared by all transports. No Home Assistant token reaches guests."""

import asyncio
import hmac
import json
import secrets

from . import boards, links, native
from .access import Sessions, check, password_hash, string, validate_rules


class Service:
    def __init__(self, source, store, accounts, now, executor):
        self.source = source
        self.store = store
        self.accounts = accounts
        self.now = now
        self.executor = executor
        self.sessions = Sessions()
        self.revision_key = secrets.token_bytes(32)
        self.lock = asyncio.Lock()
        self.hash_lock = asyncio.Lock()
        self.running = True

    async def hash(self, password, salt=None):
        async with self.hash_lock:
            return await self.executor(password_hash, password, salt)

    async def commit(self, user, account, revoke=True):
        check(self.running, status=503)
        updated = self.accounts.copy()
        if account is None:
            del updated[user]
        else:
            updated[user] = account
        await self.store.async_save(updated)
        self.accounts = updated
        if revoke:
            self.sessions.revoke(user)

    async def admin(self, data):
        op = data.get("op")
        # Supervisor I/O must never hold the lock shared with guest requests.
        compact = op == "list" and data.get("compact") is True
        extra = (
            await self.source.app_origins()
            if not compact and op in ("list", "origins", "add_origin")
            else ()
        )
        async with self.lock:
            check(self.running, status=503)
            if op in ("add_origin", "remove_origin"):
                return links.change_origin(self.source, data, extra)
            if op == "origins":
                return {"origins": links.list_origins(self.source, extra)}
            catalog = self.source.catalog()
            if op == "list":
                now = self.now()
                counts = self.sessions.counts(self.accounts, now)
                return {
                    "boards": catalog,
                    "origins": []
                    if compact
                    else links.list_origins(self.source, extra),
                    "zone": str(now.tzinfo),
                    "users": [
                        {
                            **{
                                k: v
                                for k, v in a.items()
                                if k not in ("password", "grants")
                            },
                            "grants": {
                                key: {k: v for k, v in grant.items() if k != "cards"}
                                for key, grant in a["grants"].items()
                            }
                            if compact
                            else a["grants"],
                            "has_cards": any(
                                g.get("cards") for g in a["grants"].values()
                            ),
                            "sessions": counts[a["username"]],
                        }
                        for a in self.accounts.values()
                    ],
                }
            if op == "preview":
                key = string(data.get("board"))
                check(key in catalog)
                config = await self.source.load(key, refresh=True)
                refs = boards.references(config)
                tabs = boards.tab_catalog(config) if "strategy" not in config else []
                restricted = boards.guest_cards(config)
                has_fp2 = restricted != config
                ordinary = boards.references(restricted) if has_fp2 else refs
                ordinary_tabs = {eid: [] for eid in refs}
                membership = {eid: [] for eid in refs}
                for tab in tabs:
                    view = config["views"][tab["index"]]
                    safe_view = restricted["views"][tab["index"]]
                    tab["fp2"] = has_fp2 and safe_view != view
                    view_refs = boards.references({"views": [view]})
                    safe_refs = (
                        boards.references({"views": [safe_view]})
                        if tab["fp2"]
                        else view_refs
                    )
                    for eid in safe_refs:
                        if eid in ordinary_tabs and tab["key"]:
                            ordinary_tabs[eid].append(tab["key"])
                    for eid in view_refs:
                        if eid in membership and tab["key"]:
                            membership[eid].append(tab["key"])
                return {
                    "cards": boards.card_options(restricted),
                    "issues": boards.diagnostics(config, self.source, tabs),
                    "history_available": self.source.history_available(),
                    "tabs": tabs,
                    "fp2": has_fp2,
                    "items": [
                        {
                            "entity": eid,
                            "name": boards.display_name(state, ref),
                            "view": ref["view"],
                            "tabs": membership[eid],
                            "ordinary": eid in ordinary,
                            "ordinary_tabs": ordinary_tabs[eid],
                            "editable": ref["card"] is not None,
                            "attributes": native.selectable(state),
                        }
                        for eid, ref in refs.items()
                        if (state := self.source.state(eid)) is not None
                    ],
                }
            user = string(data.get("username"))
            existing = self.accounts.get(user)
            if op == "editor":
                check(
                    existing and existing["version"] == data.get("version"),
                    "entry_changed",
                    409,
                )
                return {"user": {k: v for k, v in existing.items() if k != "password"}}
            if op in ("delete", "disable", "revoke"):
                check(
                    existing and existing["version"] == data.get("version"),
                    "entry_changed",
                    409,
                )
                await self.commit(
                    user,
                    None
                    if op == "delete"
                    else {
                        **existing,
                        # Rotate the version even on logout so a pending login
                        # against the previous account cannot issue a new token.
                        "active": False if op == "disable" else existing["active"],
                        "version": secrets.token_hex(12),
                    },
                )
                return {}
            check(op == "save")
            account = validate_rules(data)
            user = account["username"]
            existing = self.accounts.get(user)
            check(
                data.get("version") == (existing and existing["version"]),
                "user_changed",
                409,
            )
            grants = data.get("grants")
            check(
                isinstance(grants, dict) and 1 <= len(grants) <= 30,
                "choose_dashboard",
            )
            account["grants"] = {}
            for key, grant in grants.items():
                check(key in catalog and isinstance(grant, dict))
                # Saving without an explicit scope must never grant the entire board.
                if "tabs" not in grant:
                    check(grant.get("whole") is True, "invalid_tabs", 409)
                else:
                    check("whole" not in grant, "invalid_tabs", 409)
                config, _ = boards.scoped(
                    await self.source.load(key, refresh=True), grant
                )
                cards = grant.get("cards", {})
                boards.validate_cards(boards.guest_cards(config), cards)
                refs = boards.references(
                    boards.guest_cards(config, grant.get("fp2") is True)
                )
                available = {
                    k: v for k, v in refs.items() if self.source.state(k) is not None
                }
                account["grants"][key] = boards.validate_grant(
                    grant, available, catalog[key]["storage"]
                )
                if cards:
                    account["grants"][key]["cards"] = cards
                if "tabs" in grant:
                    account["grants"][key]["tabs"] = grant["tabs"]
                attrs = grant.get("attributes", {})
                check(isinstance(attrs, dict))
                for eid, keys in attrs.items():
                    check(eid in grant["entities"] and isinstance(keys, list))
                    allowed = native.selectable(self.source.state(eid))
                    check(all(isinstance(k, str) and k in allowed for k in keys))
                account["grants"][key]["attributes"] = attrs
            password = string(data.get("password", ""), 256)
            if not existing or password:
                check(
                    len(password.strip()) >= 12,
                    "password_short",
                )
                account["password"] = await self.hash(password)
            else:
                account["password"] = existing["password"]
            account["version"] = secrets.token_hex(12)
            await self.commit(user, account)
            return {}

    async def login(self, data, remote):
        self.sessions.throttle(remote)
        user = string(data.get("username"), 48).strip().lower()
        password = string(data.get("password"), 256)
        account = self.accounts.get(user)
        saved = account["password"] if account else self.sessions.dummy
        digest = await self.hash(password, saved["salt"])
        check(self.running and account is self.accounts.get(user), status=403)
        return {"token": self.sessions.issue(account, self.now(), digest)}

    def authorized(self, token):
        check(self.running, status=503)
        return self.sessions.authorize(token, self.accounts, self.now())

    async def guest(self, data, token, remote):
        op = data.get("op")
        if op == "login":
            return await self.login(data, remote)
        if op == "logout":
            self.sessions.tokens.pop(token, None)
            return {}
        self.authorized(token)
        async with self.lock:
            user = self.authorized(token)
            grants = user["grants"]
            catalog = self.source.catalog()
            available = {
                k: catalog[k]["title"]
                for k in grants
                if k in catalog and grants[k].get("native") is True
            }
            # Optionally open the first permitted board under the same authorization
            # checks as a subsequent switch. Older clients still get the list alone.
            first = op == "list" and data.get("open_first") is True
            if op == "list" and (not first or not available):
                return {"boards": available}
            if first:
                key = next(iter(available))
                op = "open"
            else:
                key = string(data.get("board"))
            check(key in available, status=403)
            grant = grants[key]
            mode = grant["edit"]
            if op == "detail":
                check(grant["details"], status=403)
            elif op == "control":
                check(grant.get("control") is True, status=403)
            elif op in ("rename", "move"):
                check(mode == "original" and catalog[key]["storage"], status=403)
            else:
                check(op in ("read", "open", "update", "history", "forecast"))
            original = await self.source.load(key, refresh=op == "open")
            config, positions = boards.scoped(original, grant)
            visible = boards.guest_cards(config, grant.get("fp2") is True)
            choices = grant.get("cards", {})
            filtered = boards.custom_cards(visible, choices)
            refs = boards.references(filtered)
            self.authorized(token)
            ids = grant["entities"]
            revision = hmac.digest(
                self.revision_key,
                json.dumps([key, grant, config], default=str).encode(),
                "sha256",
            ).hex()
            if op in ("open", "update"):
                metadata = await self.source.native(key) if op == "open" else {}
                assets = await self.source.assets()
                self.authorized(token)
                states = {
                    eid: native.compressed(
                        state, grant["details"], grant.get("attributes", {}).get(eid)
                    )
                    for eid in ids
                    if eid in refs and (state := self.source.state(eid)) is not None
                }
                # Rebuild cards when a permitted entity disappears or returns.
                # Live values themselves only need an incremental update.
                history = grant["history"] and self.source.history_available()
                config_id = hmac.digest(
                    self.revision_key,
                    json.dumps(
                        [revision, sorted(states), assets, history, available[key]],
                        default=str,
                        sort_keys=True,
                    ).encode(),
                    "sha256",
                ).hex()
                if op == "open":
                    metadata.update(assets)
                    if (
                        filtered != visible
                        and not any(
                            choices.get(card["id"]) == "live"
                            for card in boards.card_options(visible)
                        )
                        and not (
                            grant.get("fp2")
                            and boards.guest_cards(filtered) != filtered
                        )
                    ):
                        metadata["resources"] = []
                        metadata["modules"] = []
                    metadata["config"] = boards.custom_cards(
                        boards.guest_cards(
                            config, grant.get("fp2") is True, set(states)
                        ),
                        choices,
                    )
                return {
                    **metadata,
                    **({"boards": available, "first_board": key} if first else {}),
                    "config_id": config_id,
                    "title": available[key],
                    "states": states,
                    "details": grant["details"],
                    "edit": mode,
                    "control": grant["control"],
                    "history": history,
                    "revision": revision,
                }
            if op == "history":
                requested = data.get("entities")
                check(
                    grant["history"]
                    and isinstance(requested, list)
                    and 1 <= len(requested) <= 16
                    and all(
                        isinstance(eid, str) and eid in ids and eid in refs
                        for eid in requested
                    ),
                    status=403,
                )
                result = await self.source.history(requested)
                self.authorized(token)
                return {"states": result}
            if op == "forecast":
                eid = string(data.get("entity"), 256)
                kind = data.get("kind")
                check(
                    eid.startswith("weather.")
                    and eid in ids
                    and eid in refs
                    and kind in ("hourly", "daily", "twice_daily"),
                    status=403,
                )
                result = await self.source.forecast(eid, kind)
                self.authorized(token)
                return {"type": kind, "forecast": result}
            if op == "control":
                eid = string(data.get("entity"), 256)
                check(
                    eid in ids
                    and eid in refs
                    and (state := self.source.state(eid)) is not None,
                    status=403,
                )
                await self.source.control(*native.action(state, data))
                return {}
            if op == "read":
                items = []
                indices = {eid: i for i, eid in enumerate(ids)}
                order = refs.keys() if mode == "original" else ids
                for eid in order:
                    if eid not in indices:
                        continue
                    if eid not in refs or (state := self.source.state(eid)) is None:
                        continue
                    item = boards.tile(state, refs[eid], indices[eid], mode, None)
                    if mode == "original" and item["editable"]:
                        item["label"] = refs[eid]["label"]
                        for direction, other in boards.neighbors(
                            refs, eid, indices
                        ).items():
                            if self.source.state(other) is not None:
                                item[direction] = indices[other]
                    items.append(item)
                return {
                    "items": items,
                    "edit": mode,
                    "details": grant["details"],
                    "revision": revision,
                    "complete": len(items) == len(ids),
                }
            check(
                revision == data.get("revision"),
                "view_changed",
                409,
            )
            i = data.get("index")
            check(type(i) is int and 0 <= i < len(ids) and ids[i] in refs, status=403)
            eid = ids[i]
            state = self.source.state(eid)
            check(state is not None, "entity_missing", 404)
            if op == "detail":
                return boards.details(state)
            if op == "move":
                j = data.get("other")
                check(
                    type(j) is int
                    and 0 <= j < len(ids)
                    and self.source.state(ids[j]) is not None,
                    status=403,
                )
                check(
                    ids[j] in boards.neighbors(refs, eid, ids).values(),
                    "neighbors",
                    409,
                )
                updated = boards.moved_config(config, eid, ids[j], ids)
            elif op == "rename":
                updated = boards.renamed_config(
                    config, eid, data.get("name"), data.get("label")
                )
            else:
                check(False, "forbidden", 403)
            self.authorized(token)
            if positions is not None:
                views = list(original["views"])
                for pos, view in zip(positions, updated["views"], strict=True):
                    views[pos] = view
                updated = {**original, "views": views}
            await self.source.save(key, original, updated)
            return {}
