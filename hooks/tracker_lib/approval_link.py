"""The one module that imports hooks/approval.py, so a later change of the approval hook has one caller here to fix."""
from __future__ import annotations

from pathlib import Path


def current_task(transcript: str, cwd: str) -> tuple[str | None, Path | None]:
    """The workflow task the session is on and the project folder it lives in, exactly as the approval hook finds it:
    the latest task the owner named or whose offer was presented. (None, None) when there is none or the transcript
    cannot be read."""
    if not transcript or not cwd:
        return None, None
    try:
        import approval
        from lib import paths
        project = paths.Project(cwd)
        root = Path(project.root or project.cwd)
        task = approval.session_task(approval.read_events(Path(transcript), root))
    except (OSError, ValueError, KeyError, AttributeError, UnicodeError):
        return None, None
    if not task or not (root / "docs" / "plans" / task).is_dir():
        return None, None
    return task, root


def approved(task: str, root: Path, transcript: str, operation: str) -> tuple[bool, str]:
    """Whether an approved offer of this task lists `operation` (for example `track clockify`), decided by the
    approval hook's own functions: the offers on disk, then `validated` over the conversation. Nothing is read from the
    conversation unless an offer of the task names the operation. An offer file that cannot be read approves nothing,
    and any failure here means not approved. `validated` may record the decision reference in the offer file, as it
    does for the hook itself."""
    try:
        import approval
        found, _broken = approval.project_offers(root)
        own = approval.own_task_offers([(folder.name, (folder, offer)) for folder, offer in found], task)
        naming = [(folder, offer) for folder, offer in own if approval.names_operation(offer, operation)]
        if not naming:
            return False, f"no offer of this task lists {operation}"
        events = approval.read_events(Path(transcript), root)
        reason = "no listed offer is approved"
        for folder, offer in naming:
            if approval.rules_open(folder):
                reason = "the task's rules question is still open"
                continue
            ok, why = approval.validated(folder, offer, Path(transcript), events)
            if ok:
                return True, ""
            reason = why
        return False, reason
    except Exception as exc:
        return False, f"the approval could not be checked ({type(exc).__name__})"


def folder_answer(transcript: str, cwd: str, question: str) -> bool | None:
    """The owner's latest Yes or No to `question`, read from the conversation the way the hook reads a button answer:
    a question-tool call with exactly this text and the host's answer to it. True for Yes, False for No, None when it
    was not asked or not answered. Nothing the agent writes elsewhere counts."""
    try:
        import approval
        from lib import paths
        project = paths.Project(cwd)
        events = approval.read_events(Path(transcript), Path(project.root or project.cwd))
        result: bool | None = None
        for event in events:
            if event.kind != "answer":
                continue
            asked = [str(q.get("question", "")).strip() for q in event.questions]
            if question.strip() not in asked:
                continue
            value = approval.answer_to(event, question).strip().lower()
            if value in ("yes", "no"):
                result = value == "yes"
        return result
    except Exception:
        return None


def names_task_folder(transcript: str, cwd: str) -> bool:
    """Whether the conversation so far names or writes the path of an existing task folder (docs/plans/<task>)."""
    try:
        from lib import paths, transcript as reading
        project = paths.Project(cwd)
        root = Path(project.root or project.cwd)
        text = Path(transcript).read_text(encoding="utf-8", errors="replace").replace("\\\\", "/").replace("\\", "/")
        for first, second in reading.TASK_NAMED.findall(text):
            if (root / "docs" / "plans" / (first or second)).is_dir():
                return True
    except Exception:
        return True
    return False
