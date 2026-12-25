"""Pictures and live views of approved cameras, bound to one guest session."""

import asyncio
import hmac
import json
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from .access import check
from .http_api import BASE

LINK_SECONDS = 300
IDLE_SECONDS = 30
WAIT_SECONDS = 10
MAX_STREAMS = 12
ENDED = {"type": "error", "code": "live_view_ended"}


@dataclass(eq=False)
class Stream:
    token: str
    board: str
    entity: str
    new: bool = True
    timer: asyncio.TimerHandle | None = None
    close: Callable[[], None] | None = None
    events: list = field(default_factory=list)


class Live:
    """Home Assistant only relays the setup. Video runs from camera to browser."""

    def __init__(self):
        self.secret = secrets.token_bytes(32)
        self.views = {}
        self.streams = {}

    def sign(self, *parts):
        return hmac.digest(self.secret, json.dumps(parts).encode(), "sha256").hex()

    def link(self, token, board, eid):
        """An image cannot send the session header, so sign it for a few minutes.

        Like Home Assistant's own camera links it changes every five minutes, but
        it opens one camera of one share and ends with the guest session.
        """
        view = self.sign(token, board)[:32]
        self.views[view] = (token, board)
        until = str((int(time.time()) // LINK_SECONDS + 2) * LINK_SECONDS)
        sig = self.sign(view, eid, until)
        return f"{BASE}/camera/{eid}?view={view}&until={until}&sig={sig}"

    def opens(self, eid, query):
        view, until, sig = (query.get(key, "") for key in ("view", "until", "sig"))
        check(
            hmac.compare_digest(
                self.sign(view, eid, until).encode(), sig.encode(errors="replace")
            )
            and time.time() < int(until)
            and view in self.views,
            "forbidden",
            403,
        )
        return self.views[view]

    def of(self, token):
        return {key: s for key, s in self.streams.items() if s.token == token}

    def open(self, token, board, eid):
        check(len(self.of(token)) < MAX_STREAMS, "live_limit", 429)
        session = secrets.token_urlsafe(24)
        self.streams[session] = Stream(token, board, eid)
        self.keep(session)
        return session

    def own(self, token, session):
        stream = self.streams.get(session) if isinstance(session, str) else None
        check(stream and stream.token == token, "forbidden", 403)
        return stream

    def keep(self, session):
        """A closed browser cannot sign off. End its live views after a short time."""
        stream = self.streams[session]
        if stream.timer:
            stream.timer.cancel()
        stream.timer = asyncio.get_running_loop().call_later(
            IDLE_SECONDS, self.end, session
        )

    def end(self, session):
        if stream := self.streams.pop(session, None):
            stream.timer.cancel()
            if stream.close:
                stream.close()

    def prune(self, tokens):
        """End everything whose guest session is gone."""
        for session, stream in list(self.streams.items()):
            if stream.token not in tokens:
                self.end(session)
        self.views = {k: v for k, v in self.views.items() if v[0] in tokens}

    async def events(self, token, board, allowed, sessions):
        """One request waits for all live views of a page.

        A request per camera would use up the few connections a browser opens.
        """
        for session in self.of(token).keys() & set(sessions):
            stream = self.streams[session]
            stream.new = False
            if stream.board == board and stream.entity in allowed:
                self.keep(session)
            else:
                self.end(session)
        deadline = time.monotonic() + WAIT_SECONDS
        while time.monotonic() < deadline:
            mine = self.of(token)
            if not set(sessions) <= mine.keys() or any(
                mine[session].events for session in sessions
            ):
                break
            await asyncio.sleep(0.1)
            # A view opened meanwhile has an answer. Let the page ask for it as well.
            if any(stream.new and stream.events for stream in self.of(token).values()):
                break
        mine = self.of(token)
        result = {}
        for session in sessions:
            if session not in mine:
                result[session] = [ENDED]
            elif events := mine[session].events:
                result[session] = events[:]
                events.clear()
        return result
