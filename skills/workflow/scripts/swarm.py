"""Schedule local ticket workers. Only the coordinator runs this script.

Usage: swarm.py TASK OFFER ready|claim|status|recover|accept|release [ATTEMPT] [--verified T1 T2]

Run ready before claim. Claim recomputes readiness under the workspace and offer
locks. A reservation is a scheduling decision, never authority or verification.
Accept a reviewed worker response before integrating, then release after recording
verification. Release also cancels a stopped attempt. Expiry invalidates a result
but never assumes another process has stopped writing.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import secrets
import stat
import subprocess
import time
from graphlib import TopologicalSorter
from pathlib import Path


def sibling(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


offers = sibling('offers')
record = offers._record()
tickets = record.tickets
STORE = '.artifacts/workflow-axa/'
LEASE = 3600
WORKSPACE_CAP = 2


def head(root):
    output = subprocess.run(['git', 'rev-parse', '--show-toplevel', 'HEAD'], cwd=root, check=True,
                            capture_output=True, text=True, encoding='utf-8', timeout=10).stdout
    workspace, base = output.splitlines()
    if Path(workspace).resolve() != root or not re.fullmatch('[a-f0-9]{40,64}', base):
        raise ValueError('Cannot establish the Git workspace and base')
    return base


def target(root, name):
    if (not offers._root_relative(name) or name.endswith('/') or any(c in name for c in '*?:')
            or any(part.endswith((' ', '.')) for part in name.split('/'))
            or name.casefold().startswith(('.git/', 'docs/plans/', STORE))):
        raise ValueError(f'Provide an exact project file, not a directory, glob or coordinator record: {name}')
    path = root / name
    if path.resolve() != path or path.is_symlink() or (path.exists() and
                                                        (not path.is_file() or path.stat().st_nlink != 1)):
        raise ValueError(f'Cannot reserve an aliased or non-file path: {name}')
    return path


def parse_plan(task):
    lines = (task / 'TODO.md').read_text(encoding='utf-8-sig').splitlines()
    parsed = tickets.parse(lines)
    _, problems = tickets.overview(lines, parsed)
    if problems:
        raise ValueError('Reconcile the TODO overview before scheduling')
    graph, work, states = {}, {}, {}
    for ticket in parsed:
        key = ticket.qualified
        if not key:
            continue
        if key in graph:
            raise ValueError(f'Ambiguous ticket {key}')
        body = lines[ticket.start + 1:ticket.end]
        deps = [m[1].strip() for line in body if (m := tickets.DEPENDS.match(line))]
        metadata = [line.partition(':')[2] for line in body if line.startswith('Swarm:')]
        if len(deps) > 1 or len(metadata) > 1 or (metadata and (not deps or ticket.mark is not None)):
            raise ValueError(f'Use one labelled {key} with Depends on and Swarm fields')
        graph[key] = [] if not deps or deps[0].lower() == 'none' else [n.strip() for n in deps[0].split(',')]
        states[key] = ticket.category
        if ticket.category == 'done' and not re.search(r'\bV\d+\b', ticket.value('evidence')):
            states[key] = 'unbacked'
        if metadata and ticket.state in ('not started', 'ready') and ticket.category == 'open':
            spec = json.loads(metadata[0], object_pairs_hook=offers._unique_fields)
            work[key] = (spec, hashlib.sha256('\n'.join(body).encode()).hexdigest())
    order = list(TopologicalSorter(graph).static_order())
    if set(order) != set(graph):
        raise ValueError('Unknown dependency in TODO')
    downstream = {key: set() for key in graph}
    for key in reversed(order):
        if states[key] in ('open', 'blocked'):
            for dep in graph[key]:
                downstream[dep].add(key)
                downstream[dep].update(downstream[key])
    ranked = sorted(work, key=lambda key: -len(downstream[key]))
    return {key: work[key] for key in ranked}, graph, states


def snapshot_files(root, files, inputs):
    snapshot = {}
    for name in dict.fromkeys(files + inputs):
        path = target(root, name)
        snapshot[name] = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
    return snapshot


def binding(root, offer, key, job):
    spec, body = job
    if not isinstance(spec, dict) or set(spec) != {'files', 'inputs', 'resources', 'checks'}:
        raise ValueError(f'{key} needs files, inputs, resources and checks')
    for values in spec.values():
        if not isinstance(values, list) or not all(isinstance(v, str) and v and v == v.strip() for v in values):
            raise ValueError(f'{key} expects lists of non-empty strings')
    if not spec['files'] or not spec['checks']:
        raise ValueError(f'{key} needs explicit files and checks')
    canon = offer['canonical']
    for file in spec['files']:
        for field in ('paths', 'delegable_paths'):
            if not any(offers._covers(scope, file) for scope in canon[field]):
                raise ValueError(f'{file} outside {field}')
    snapshot = snapshot_files(root, spec['files'], spec['inputs'])
    return dict(spec, task=offer['task'], ticket=key, workspace=root.as_posix(), offer=offer['id'],
                scope=offer['hash'], decision=offers.offer_hash(offer['decision']), snapshot=snapshot, body=body)


def conflicts(a, b):
    def keys(values):
        return {s.casefold() for s in values}
    if a['task'] == b['task'] and a['ticket'] == b['ticket']:
        return True
    if keys(a['resources']) & keys(b['resources']):
        return True
    for writer, reader in ((a, b), (b, a)):
        for path in keys(writer['files']):
            for other in keys(reader['files'] + reader['inputs']):
                if path == other or path.startswith(other + '/') or other.startswith(path + '/'):
                    return True
    return False


def authority(task, number):
    offer = offers.load(task, number)
    canon = offer['canonical']
    decision = offer.get('decision') or {}
    if (offer['task'] != task.name or offer['state'] != 'approved' or offers.canonical_fields(canon) != canon
            or any(not isinstance(decision.get(k), str) or not decision[k].strip()
                   for k in ('session', 'turn', 'presentation'))):
        raise ValueError('No matching approved offer and decision reference')
    cap = offers.worker_cap(canon)
    if cap and not any(offers._covers(scope, STORE) for scope in canon['paths']):
        raise ValueError(f'Include the shared reservation directory {STORE} in the offer')
    return offer, cap


def eligible(task, root, offer, verified, claims, cap, only=None):
    work, graph, states = parse_plan(task)
    reserved = sum(c['task'] == task.name and c['offer'] == offer['id'] for c in claims)
    slots = min(cap - reserved, WORKSPACE_CAP - len(claims))
    chosen = []
    for key, job in work.items():
        if only is not None and key != only:
            continue
        if len(chosen) >= slots:
            break
        if any(states[n] != 'done' or n not in verified for n in graph[key]):
            continue
        candidate = binding(root, offer, key, job)
        if not any(conflicts(candidate, other) for other in claims + chosen):
            chosen.append(candidate)
    if chosen:
        base = head(root)
        for item in chosen:
            item['base'] = base
    return chosen


def check_reservation_path(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if (stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or path.resolve(strict=True) != path):
        raise ValueError(f'Unexpected reservation path: {path.name}')
    return True


def load_state(path, root):
    if not check_reservation_path(path):
        return [], None
    raw = path.read_bytes()
    data = json.loads(raw, object_pairs_hook=offers._unique_fields)
    if not isinstance(data, list) or any(c['workspace'] != root.as_posix() for c in data):
        raise ValueError('Unrecognized workspace reservation file')
    return data, hashlib.sha256(raw).hexdigest()


def run(task, number, action, attempt=None, verified=()):
    task = task.resolve(strict=True)
    if task.parent.name != 'plans' or task.parent.parent.name != 'docs':
        raise ValueError('Expected docs/plans/<task>')
    root = task.parents[2]
    state = root / STORE / 'swarm.json'
    check_reservation_path(state.parent.parent)
    check_reservation_path(state.parent)
    if state.with_suffix('.lock').is_symlink():
        raise ValueError('Unexpected reservation path: swarm.lock')
    if action == 'recover':
        claims, _ = load_state(state, root)
        expired = []
        for claim in claims:
            if (claim['task'] != task.name or claim['offer'] != number
                    or claim['expires'] > time.time()):
                continue
            current = snapshot_files(root, claim['files'], claim['inputs'])
            changed = [name for name, digest in current.items() if digest != claim['snapshot'][name]]
            expired.append(dict(ticket=claim['ticket'], attempt=claim['attempt'],
                                changed=changed, accepted=claim['accepted'], held=True))
        return expired
    if action == 'status':
        claims, _ = load_state(state, root)
        return [c for c in claims if c['task'] == task.name]
    if action != 'release':
        offer, cap = authority(task, number)
        if not cap:
            if action == 'accept':
                raise ValueError('No worker budget')
            return []
        if action == 'ready':
            claims, _ = load_state(state, root)
            return eligible(task, root, offer, verified, claims, cap)
    if action == 'claim':
        state.parent.mkdir(parents=True, exist_ok=True)
        check_reservation_path(state.parent)
    with record.task_lock.held(state.with_suffix('.lock'), wait=2), offers.task_lock(task):
        claims, digest = load_state(state, root)
        if action == 'release':
            result = [c for c in claims if (c['task'], c['offer'], c['attempt']) == (task.name, number, attempt)]
            if len(result) != 1:
                raise ValueError('No matching attempt to release')
            claims.remove(result[0])
        elif action == 'claim':
            offer, cap = authority(task, number)
            result = eligible(task, root, offer, verified, claims, cap)
            if not result:
                return []
            for item in result:
                item.update(attempt=secrets.token_hex(16), expires=int(time.time()) + LEASE, accepted=False)
            claims.extend(result)
        elif action == 'accept':
            offer, cap = authority(task, number)
            result = [c for c in claims if (c['task'], c['offer'], c['attempt']) == (task.name, number, attempt)]
            if len(result) != 1 or result[0]['accepted'] or result[0]['expires'] <= time.time():
                raise ValueError('Unknown, duplicate or expired attempt')
            claim = result[0]
            remaining = [c for c in claims if c is not claim]
            current = eligible(task, root, offer, verified, remaining, cap, only=claim['ticket'])
            if not any(all(claim[k] == v for k, v in job.items()) for job in current):
                raise ValueError('Stale result. Recheck authority, dependencies, scope and inputs')
            claim['accepted'] = True
        else:
            raise ValueError('Unknown action')
        record.write_safely(state, json.dumps(claims, indent=2).encode(), digest)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('task', type=Path)
    parser.add_argument('offer', type=int)
    parser.add_argument('action', choices=['ready', 'claim', 'status', 'recover', 'accept', 'release'])
    parser.add_argument('attempt', nargs='?')
    parser.add_argument('--verified', nargs='*', default=[])
    args = parser.parse_args()
    if bool(args.attempt) != (args.action in ('accept', 'release')):
        parser.error('Only accept and release take a required attempt ID')
    try:
        print(json.dumps(run(args.task, args.offer, args.action, args.attempt, args.verified), indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError, record.Blocked, record.task_lock.Busy, subprocess.SubprocessError) as exc:
        print(f'BLOCKED: {exc}')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
