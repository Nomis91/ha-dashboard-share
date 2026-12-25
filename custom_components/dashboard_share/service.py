"""Permissions shared by all transports. No Home Assistant token reaches guests."""

import asyncio
import hmac
import json
import re
import secrets
from collections import defaultdict
from functools import partial

from . import boards, links, native
from .access import Denied, Sessions, check, password_hash, string, validate_rules
from .live import MAX_STREAMS, Live

CAMERA = (
    "camera_info",
    "camera_config",
    "camera_offer",
    "camera_candidate",
    "camera_events",
    "camera_close",
)


class Service:
    def __init__(self, source, store, accounts, now, executor):
        self.source = source
        self.store = store
        self.accounts = accounts
        self.now = now
        self.executor = executor
        self.sessions = Sessions()
        self.live = Live()
        self.revision_key = secrets.token_bytes(32)
        self.lock = asyncio.Lock()
        self.hash_lock = asyncio.Lock()
        # Statistics use two of Core's four database threads. Pictures can start an
        # encoder each, so every account loads eight at a time.
        self.reads = asyncio.Semaphore(2)
        self.pictures = defaultdict(partial(asyncio.Semaphore, 8))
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
            self.live.prune(self.sessions.tokens)

    async def admin(self, data):
        op = data.get("op")
        # Supervisor I/O must never hold the lock shared with guest requests.
        extra = (
            await self.source.app_origins()
            if op in ("list", "origins", "add_origin")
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
                return {
                    "boards": catalog,
                    "origins": links.list_origins(self.source, extra),
                    "zone": str(self.now().tzinfo),
                    "users": [
                        {k: v for k, v in a.items() if k != "password"}
                        for a in self.accounts.values()
                    ],
                }
            if op == "preview":
                key = string(data.get("board"))
                check(key in catalog)
                config = await self.source.load(key)
                refs = boards.references(config)
                tabs = boards.tab_catalog(config) if "strategy" not in config else []
                restricted = boards.guest_cards(config)
                ordinary = boards.references(restricted)
                ordinary_tabs = {eid: [] for eid in refs}
                membership = {eid: [] for eid in refs}
                for tab in tabs:
                    view = config["views"][tab["index"]]
                    safe_view = restricted["views"][tab["index"]]
                    tab["fp2"] = safe_view != view
                    for eid in boards.references({"views": [safe_view]}):
                        if eid in ordinary_tabs and tab["key"]:
                            ordinary_tabs[eid].append(tab["key"])
                    for eid in boards.references({"views": [view]}):
                        if eid in membership and tab["key"]:
                            membership[eid].append(tab["key"])
                return {
                    "tabs": tabs,
                    "fp2": restricted != config,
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
            if op in ("delete", "disable"):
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
                        "active": False,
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
                config, _ = boards.scoped(await self.source.load(key), grant)
                refs = boards.references(
                    boards.guest_cards(config, grant.get("fp2") is True)
                )
                available = {
                    k: v for k, v in refs.items() if self.source.state(k) is not None
                }
                account["grants"][key] = boards.validate_grant(
                    grant, available, catalog[key]["storage"]
                )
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
        token = self.sessions.issue(account, self.now(), digest)
        self.live.prune(self.sessions.tokens)
        return {"token": token}

    def authorized(self, token):
        check(self.running, status=503)
        try:
            return self.sessions.authorize(token, self.accounts, self.now())
        except Denied:
            self.live.prune(self.sessions.tokens)
            raise

    async def scope(self, token, board, right):
        """Recheck session, dashboard and right. Return what the guest may name."""
        async with self.lock:
            grant = self.authorized(token)["grants"].get(string(board), {})
            check(
                grant.get("native") is True
                and grant.get(right) is True
                and board in self.source.catalog(),
                "forbidden",
                403,
            )
            config, _ = boards.scoped(await self.source.load(board), grant)
            refs = boards.references(
                boards.guest_cards(config, grant.get("fp2") is True)
            )
            self.authorized(token)
            return grant, refs.keys() & set(grant["entities"])

    async def slow(self, slots, token, read):
        """Read outside the lock shared by all guests, but only a few at a time.

        A read goes on when the guest hangs up, so it keeps its slot until it ends.
        """

        async def run():
            self.authorized(token)
            return await read()

        def ended(task):
            slots.release()
            # Nobody may be left to hear about a failure.
            if not task.cancelled():
                task.exception()

        await slots.acquire()
        task = asyncio.ensure_future(run())
        task.add_done_callback(ended)
        await asyncio.wait([task])
        self.authorized(token)
        return task.result()

    async def statistics(self, data, token):
        _, allowed = await self.scope(token, data.get("board"), "statistics")
        requested = data.get("entities")
        check(
            isinstance(requested, list)
            and 1 <= len(requested) <= 4
            and all(isinstance(eid, str) and eid in allowed for eid in requested),
            "forbidden",
            403,
        )
        read = partial(self.source.statistics, requested, data)
        return {"result": await self.slow(self.reads, token, read)}

    async def picture(self, eid, query):
        """Return a still picture. The signed link stands in for the session."""
        token, board = self.live.opens(eid, query)
        _, allowed = await self.scope(token, board, "camera")
        check(eid in allowed, "forbidden", 403)
        size = {
            key: int(query[key])
            for key in ("width", "height")
            if re.fullmatch("[1-9][0-9]{0,2}|[1-3][0-9]{3}", query.get(key, ""))
        }
        slots = self.pictures[self.authorized(token)["username"]]
        return await self.slow(slots, token, partial(self.source.picture, eid, **size))

    async def camera(self, op, data, token):
        """Relay the WebRTC setup for approved cameras."""
        board = data.get("board")
        grant, allowed = await self.scope(token, board, "camera")
        if op == "camera_events":
            sessions = data.get("sessions")
            check(isinstance(sessions, list) and len(sessions) <= MAX_STREAMS)
            check(all(isinstance(session, str) for session in sessions))
            events = await self.live.events(token, board, allowed, sessions)
            self.authorized(token)
            return {"events": events}
        session = data.get("session")
        if op == "camera_close":
            self.live.own(token, session)
            self.live.end(session)
            return {}
        eid = string(data.get("entity"), 256)
        check(eid.startswith("camera.") and eid in allowed, "forbidden", 403)
        info = self.source.camera_info(eid)
        if op == "camera_info":
            # Only a guest with control may talk through a camera.
            info["two_way_audio"] = info["two_way_audio"] and grant["control"]
            return info
        check(info["frontend_stream_types"], "no_live_view")
        if op == "camera_config":
            return self.source.camera_config(eid)
        if op == "camera_offer":
            offer = native.clean_offer(string(data.get("offer"), 60000))
            if not grant["control"]:
                offer = native.receive_only(offer)
            session = self.live.open(token, board, eid)
            stream = self.live.own(token, session)
            stream.close = self.source.camera_offer(
                eid, offer, session, stream.events.append
            )
            return {"session": session}
        check(self.live.own(token, session).entity == eid, "forbidden", 403)
        candidate = data.get("candidate")
        check(isinstance(candidate, dict))
        if native.outside(string(candidate.get("candidate"), 1000)):
            await self.source.camera_candidate(eid, session, candidate)
        return {}

    async def guest(self, data, token, remote):
        op = data.get("op")
        if op == "login":
            return await self.login(data, remote)
        if op == "logout":
            self.sessions.tokens.pop(token, None)
            self.live.prune(self.sessions.tokens)
            return {}
        self.authorized(token)
        if op == "statistics":
            return await self.statistics(data, token)
        if op in CAMERA:
            return await self.camera(op, data, token)
        async with self.lock:
            user = self.authorized(token)
            grants = user["grants"]
            catalog = self.source.catalog()
            available = {
                k: catalog[k]["title"]
                for k in grants
                if k in catalog and grants[k].get("native") is True
            }
            if op == "list":
                return {"boards": available}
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
            original = await self.source.load(key)
            config, positions = boards.scoped(original, grant)
            visible = boards.guest_cards(config, grant.get("fp2") is True)
            refs = boards.references(visible)
            self.authorized(token)
            ids = grant["entities"]
            revision = hmac.digest(
                self.revision_key,
                json.dumps([key, grant, config], default=str).encode(),
                "sha256",
            ).hex()
            if op in ("open", "update"):
                metadata = await self.source.native(key) if op == "open" else {}
                self.authorized(token)
                states = {
                    eid: native.compressed(
                        state,
                        grant["details"],
                        grant.get("attributes", {}).get(eid),
                        self.live.link(token, key, eid)
                        if grant.get("camera") is True and eid.startswith("camera.")
                        else None,
                    )
                    for eid in ids
                    if eid in refs and (state := self.source.state(eid)) is not None
                }
                config_id = revision
                if op == "open":
                    metadata["config"] = boards.guest_cards(
                        config, grant.get("fp2") is True, set(states)
                    )
                return {
                    **metadata,
                    "config_id": config_id,
                    "title": available[key],
                    "states": states,
                    "details": grant["details"],
                    "edit": mode,
                    "control": grant["control"],
                    "history": grant["history"],
                    "statistics": grant.get("statistics") is True,
                    "camera": grant.get("camera") is True,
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
