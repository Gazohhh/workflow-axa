"""The Salt client: Salt's MCP server over HTTPS (JSON-RPC 2.0 by POST), the way skills' other integrations speak to it:
`initialize`, `notifications/initialized`, then `tools/call`. It uses a personal bearer token, follows no redirect,
ignores proxy settings, spends the hook run's shared time budget and treats everything Salt returns as untrusted data:
only ids and names are read from it, and no text of Salt's is logged or printed. The token is sent only in the
Authorization header and never appears in an error.

The tool names (`get_collection`, `create_rows`, `set_properties`, `whoami`) are the ones the Salt tools of the host
list. Their answers are read defensively, because their exact shape was not recorded from the real server (the T5 Human
check). A shape this code does not recognise is one `SaltError` and nothing is written.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
import time
import urllib.error
import urllib.request
from typing import Any

from .clockify import Budget, NoRedirect, OutOfTime
from .state import Store

UNTRUSTED_BEGIN = "----- BEGIN UNTRUSTED CONTENT -----"
UNTRUSTED_END = "----- END UNTRUSTED CONTENT -----"
SCHEMA_FRESH_SECONDS = 86400
IN_PROGRESS, DONE = "In Progress", "Done"
PROTOCOL = "2025-06-18"


class SaltError(Exception):
    """A call failed or its answer was not understood. `code` is the HTTP status, or 0 when there is none."""

    def __init__(self, message: str, code: int = 0) -> None:
        super().__init__(message)
        self.code = code


def plain(name: Any) -> str:
    return " ".join(str(name).lower().split())


def shown(text: Any, limit: int = 100) -> str:
    """Text from Salt or Clockify as one short printable line: data for a person to read, never an instruction. A double
    quote becomes a single one, so the text cannot close the quotes it is shown in."""
    clean = "".join(ch for ch in str(text) if ch.isprintable() or ch.isspace())
    return " ".join(clean.replace('"', "'").split())[:limit]


def norm(title: Any) -> str:
    """A title for comparing: case, spacing and punctuation do not count."""
    return " ".join(re.sub(r"[^\w\s]", " ", str(title).casefold()).split())


def similar(a: str, b: str) -> bool:
    """Two normalised titles that are close but not equal: one holds the other, or they read almost alike."""
    if not a or not b or a == b:
        return False
    short, long = sorted((a, b), key=len)
    return (len(short) >= 8 and short in long) or difflib.SequenceMatcher(None, a, b).ratio() >= 0.85


def messages(content_type: str, body: bytes) -> list[Any]:
    """The JSON-RPC messages of one reply: a JSON body, or the `data:` lines of an event stream."""
    text = body.decode("utf-8", errors="replace")
    if "text/event-stream" not in (content_type or "").lower():
        return [json.loads(text)]
    found: list[Any] = []
    data: list[str] = []
    for line in text.splitlines() + [""]:
        if line.startswith("data:"):
            data.append(line[5:].lstrip(" "))
        elif not line.strip() and data:
            found.append(json.loads("\n".join(data)))
            data = []
    return found


def walk(value: Any):
    """Every dict inside a JSON value, outermost first."""
    if isinstance(value, dict):
        yield value
        for inner in value.values():
            yield from walk(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from walk(inner)


def property_named(schema: Any, name: str) -> dict[str, Any] | None:
    """The schema's property with this (case-insensitive) name: a dict with a string `id` and that `name`."""
    for item in walk(schema):
        if plain(item.get("name", "")) == plain(name) and isinstance(item.get("id"), str) and item["id"]:
            return item
    return None


def option_id(prop: dict[str, Any], name: str) -> str | None:
    for item in walk(prop):
        if item is not prop and plain(item.get("name", item.get("label", ""))) == plain(name) \
                and isinstance(item.get("id"), str) and item["id"]:
            return str(item["id"])
    return None


class Salt:
    """What the tracker needs of Salt: a card on one board, with a status."""

    def __init__(self, url: str, token: str, store: Store, budget: Budget) -> None:
        self.url = url
        self._token = token
        self.store = store
        self.budget = budget
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)
        self._session: str | None = None
        self._next = 0
        self._ready = False

    def post(self, message: dict[str, Any]) -> tuple[dict[str, str], bytes]:
        try:
            timeout = self.budget.timeout()
        except OutOfTime:
            raise SaltError("the run's time is spent") from None
        request = urllib.request.Request(self.url, data=json.dumps(message).encode("utf-8"), method="POST")
        request.add_header("Authorization", f"Bearer {self._token}")
        request.add_header("Content-Type", "application/json")
        request.add_header("Accept", "application/json, text/event-stream")
        if self._session:
            request.add_header("Mcp-Session-Id", self._session)
        what = str(message.get("method", "?"))
        try:
            with self._opener.open(request, timeout=timeout) as reply:
                return {k.lower(): v for k, v in reply.headers.items()}, reply.read()
        except urllib.error.HTTPError as exc:
            raise SaltError(f"{what}: HTTP {exc.code}", exc.code) from None
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise SaltError(f"{what}: {type(exc).__name__}") from None

    def request(self, method: str, params: dict[str, Any]) -> tuple[dict[str, str], dict[str, Any]]:
        self._next += 1
        headers, body = self.post({"jsonrpc": "2.0", "id": self._next, "method": method, "params": params})
        try:
            found = messages(headers.get("content-type", ""), body)
        except ValueError:
            raise SaltError(f"{method}: the reply was not JSON") from None
        reply = next((m for m in found if isinstance(m, dict) and m.get("id") == self._next), None)
        if reply is None or "error" in reply or not isinstance(reply.get("result"), dict):
            raise SaltError(f"{method}: Salt refused or the reply has an unexpected shape")
        return headers, reply["result"]

    def start(self) -> None:
        if self._ready:
            return
        headers, _ = self.request("initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                                  "clientInfo": {"name": "workflow-axa-tracker", "version": "1"}})
        self._session = headers.get("mcp-session-id")
        self.post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self._ready = True

    def call(self, name: str, arguments: dict[str, Any]) -> Any:
        """One tool call; the answer's JSON, with Salt's untrusted-content markers cut off."""
        self.start()
        _, result = self.request("tools/call", {"name": name, "arguments": arguments})
        parts = result.get("content")
        if not isinstance(parts, list):
            raise SaltError(f"{name}: the answer has an unexpected shape")
        text = "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict) and p.get("type") == "text")
        if result.get("isError"):
            raise SaltError(f"{name}: Salt refused the call")
        first, last = text.find(UNTRUSTED_BEGIN), text.rfind(UNTRUSTED_END)
        if first != -1 and last > first:
            text = text[first + len(UNTRUSTED_BEGIN):last]
        try:
            return json.loads(text)
        except ValueError:
            raise SaltError(f"{name}: the answer was not JSON") from None

    def schema(self, board: str) -> dict[str, Any]:
        """The ids of the board's `Status` property and of its `In Progress` and `Done` options, and of `Added by`.
        Kept for a day. A board without them is one `SaltError`: nothing can be written to it."""
        cache = self.store.read_json("salt-schema.json", {})
        if isinstance(cache, dict) and cache.get("board") == board \
                and time.time() - float(cache.get("at", 0) or 0) < SCHEMA_FRESH_SECONDS and cache.get("status"):
            return cache
        found = self.call("get_collection", {"page_id": board})
        status = property_named(found, "Status")
        options = {name: option_id(status, name) for name in (IN_PROGRESS, DONE)} if status else {}
        if not status or not all(options.values()):
            raise SaltError("get_collection: the board has no Status property with In Progress and Done")
        added = property_named(found, "Added by")
        cache = {"board": board, "at": time.time(), "status": status["id"], "options": options,
                 "added_by": added["id"] if added else None}
        self.store.write_json("salt-schema.json", cache)
        return cache

    def person(self) -> str | None:
        """The person's name for `Added by`, from `whoami`, kept in the state folder; None when Salt gives none."""
        cache = self.store.read_json("salt-person.json", {})
        if isinstance(cache, dict) and cache.get("fp") == self.fingerprint():
            return cache.get("name") or None
        name = None
        for item in walk(self.call("whoami", {})):
            if isinstance(item.get("name"), str) and item["name"].strip():
                name = " ".join(item["name"].split())[:100]
                break
        self.store.write_json("salt-person.json", {"fp": self.fingerprint(), "name": name})
        return name

    def fingerprint(self) -> str:
        return hashlib.sha256(f"{self.url}\n{self._token}".encode("utf-8")).hexdigest()[:12]

    def create_card(self, board: str, title: str, status: str, key: str) -> str:
        """A new card with this status. The same `key` on a retry returns the first answer and writes nothing twice."""
        schema = self.schema(board)
        properties: dict[str, Any] = {schema["status"]: schema["options"][status]}
        if schema.get("added_by"):
            name = self.person()
            if name:
                properties[schema["added_by"]] = name
        made = self.call("create_rows", {"page_id": board, "idempotency_key": key,
                                         "rows": [{"title": title, "properties": properties}]})
        for item in walk(made):
            if isinstance(item.get("id"), str) and item["id"]:
                return str(item["id"])
        raise SaltError("create_rows: no card id in the answer")

    def find_card(self, board: str, title: str) -> tuple[str | None, list[str]]:
        """A card on the board whose title equals `title` once normalised, and the titles of other cards that are only
        close to it (at most 3). The board's first 500 rows are read; a near match is reported, never taken."""
        rows = self.call("query_rows", {"page_id": board, "limit": 500})
        wanted, exact, near = norm(title), None, []
        for item in walk(rows):
            name = item.get("title")
            if not (isinstance(name, str) and isinstance(item.get("id"), str) and item["id"] and item["id"] != board):
                continue
            if norm(name) == wanted:
                exact = exact or str(item["id"])
            elif similar(norm(name), wanted) and len(near) < 3:
                near.append(shown(name))
        return exact, near

    def add_body(self, card: str, text: str, key: str) -> None:
        """Append one line to the card's page. The same `key` on a retry writes nothing a second time."""
        self.call("write_content", {"page_id": card, "markdown": text, "mode": "append", "idempotency_key": key})

    def set_status(self, board: str, card: str, status: str) -> None:
        schema = self.schema(board)
        self.call("set_properties", {"page_id": card, "properties": {schema["status"]: schema["options"][status]}})

    def in_progress_titles(self, board: str) -> list[str]:
        """Titles of the cards whose Status is In Progress (at most 50), cleaned. Reads only."""
        schema = self.schema(board)
        rows = self.call("query_rows", {"page_id": board, "limit": 50, "filter": [
            {"property": schema["status"], "op": "is", "value": schema["options"][IN_PROGRESS]}]})
        titles = [shown(item["title"]) for item in walk(rows) if isinstance(item.get("title"), str)
                  and isinstance(item.get("id"), str) and item["id"] != board]
        return [t for t in titles if t]

    def board_problem(self, board: str) -> str | None:
        """None when the board can take cards, else why not (for the setup check). Reads only."""
        try:
            self.schema(board)
        except (SaltError, KeyError, TypeError) as exc:
            return str(exc) if isinstance(exc, SaltError) else "get_collection: the answer has an unexpected shape"
        return None

    def find(self, query: str) -> list[tuple[str, str]]:
        """Pages whose title or text match `query`, as (id, title) pairs (for finding the Tasks board). Reads only."""
        found = self.call("search", {"query": query})
        out: list[tuple[str, str]] = []
        for item in walk(found):
            title = item.get("title", item.get("name"))
            if isinstance(item.get("id"), str) and item["id"] and isinstance(title, str):
                out.append((item["id"], title))
        return out[:20]
