"""Read selected session JSONL files. Never emit transcript content or paths."""
import argparse
import json
from pathlib import Path


def read_session(path, host, workspace):
    identity = None
    users = assistants = 0
    with path.open(encoding="utf-8-sig") as source:
        for line in source:
            row = json.loads(line)
            kind = row["type"]
            if host == "codex":
                if kind in ("user", "assistant"):
                    raise ValueError
                payload = row.get("payload", {})
                if kind == "session_meta":
                    if identity is not None:
                        raise ValueError
                    identity = payload["id"]
                elif identity is None:
                    raise ValueError
                cwd = payload.get("cwd")
                if kind == "session_meta" and not cwd:
                    raise ValueError
                if kind == "event_msg":
                    users += payload["type"] == "user_message"
                    assistants += payload["type"] == "agent_message"
            else:
                if kind in ("session_meta", "event_msg", "response_item"):
                    raise ValueError
                cwd = row.get("cwd")
                if kind in ("user", "assistant"):
                    current = row["sessionId"]
                    if not cwd or (identity is not None and current != identity):
                        raise ValueError
                    identity = current
                    message = row["message"]
                    if message["role"] != kind:
                        raise ValueError
                    content = message["content"]
                    text = isinstance(content, str) or any(b.get("type") == "text" for b in content)
                    users += kind == "user" and text and not row.get("isMeta")
                    assistants += kind == "assistant" and text
            if cwd is not None and (not Path(cwd).is_absolute() or Path(cwd).resolve() != workspace):
                raise ValueError
    if not isinstance(identity, str) or not identity:
        raise ValueError
    return identity, users, assistants


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", choices=("claude", "codex"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args()
    seen = set()
    users = assistants = 0
    try:
        root = args.directory.resolve(strict=True)
        workspace = args.workspace.resolve(strict=True)
        if not workspace.is_dir() or not root.is_dir():
            raise ValueError
        for relative in args.files:
            path = (root / relative).resolve(strict=True)
            if relative.anchor or root not in path.parents or path.suffix != ".jsonl" or not path.is_file():
                raise ValueError
            identity, u, a = read_session(path, args.host, workspace)
            if identity in seen:
                raise ValueError
            seen.add(identity)
            users += u
            assistants += a
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError, RuntimeError):
        parser.exit(2, "Unavailable, ambiguous or out-of-scope session. No counts returned.\n")
    print(json.dumps(dict(sessions=len(seen), user_messages=users, assistant_messages=assistants)))


if __name__ == "__main__":
    main()
