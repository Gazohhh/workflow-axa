"""Coordinator scheduling on temporary workspaces, with synthetic decision references only."""
import concurrent.futures
import importlib.util
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('workflow_swarm', ROOT / 'skills/workflow/scripts/swarm.py')
swarm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(swarm)


def ticket(n, file, needs='none', resources=(), inputs=(), status='Not started'):
    meta = dict(files=[file], inputs=list(inputs), resources=list(resources), checks=['unit tests'])
    return f'### T{n} - Ticket {n}\nStatus: {status}\nDepends on: {needs}\nSwarm: {json.dumps(meta)}\n'


class Scheduler(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        (self.root / 'src').mkdir()
        mock = patch.object(swarm, 'head', return_value='a' * 40)
        self.head = mock.start()
        self.addCleanup(mock.stop)
        self.task = self.project('feature', ticket(1, 'src/a') + ticket(2, 'src/b') + ticket(3, 'src/c'))

    def project(self, name, todo, cap=2):
        task = self.root / 'docs/plans' / name
        task.mkdir(parents=True)
        (task / 'TODO.md').write_text(todo, encoding='utf8')
        scope = dict(behaviour='Add score labels.', paths=['src/', '.artifacts/workflow-axa/'],
                     delegable_paths=['src/'])
        if cap is not None:
            scope['worker_cap'] = cap
        swarm.offers.create(task, scope)
        swarm.offers.approve(task, 1, 'session', 'turn', 'presentation')
        return task

    def run_action(self, action, task=None, **kw):
        return swarm.run(task or self.task, 1, action, **kw)

    def test_explicit_cap_and_no_legacy_upgrade(self):
        work = ticket(1, 'src/a') + ticket(2, 'src/b')
        old = self.project('legacy', work, None)
        self.assertEqual(self.run_action('claim', old), [])
        self.assertFalse((self.root / '.artifacts').exists())
        one = self.project('one', work, 1)
        self.assertEqual(len(self.run_action('claim', one)), 1)
        self.assertEqual(self.run_action('claim', one), [])

    def test_atomic_claim_cross_task_and_resource_exclusion(self):
        other = self.project('other', ticket(1, 'src/a'))
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            groups = list(pool.map(lambda task: self.run_action('claim', task), [self.task, other]))
        claims = sum(groups, [])
        self.assertEqual(len(claims), 2)
        self.assertEqual(len({c['files'][0] for c in claims}), 2)
        self.assertEqual(self.run_action('claim'), [])

    def test_independent_tasks_share_workspace_capacity_without_invalidating_a_smaller_cap(self):
        limited = self.project('limited', ticket(1, 'src/d') + ticket(2, 'src/e'), cap=1)
        first, = self.run_action('claim', limited)
        self.assertEqual(self.run_action('ready', limited), [])
        second, = self.run_action('claim')
        self.assertEqual(self.run_action('claim'), [])
        self.assertTrue(self.run_action('accept', limited, attempt=first['attempt'])[0]['accepted'])
        self.run_action('release', limited, attempt=first['attempt'])
        claimed, = self.run_action('claim', limited)
        self.assertTrue(self.run_action('accept', attempt=second['attempt'])[0]['accepted'])
        self.assertNotEqual(first['attempt'], claimed['attempt'])

    def test_duplicate_job_keys_do_not_silently_drop_a_reservation(self):
        job = ticket(1, 'src/a').replace('"files":', '"files": ["src/b"], "files":')
        task = self.project('duplicate', job)
        with self.assertRaises(ValueError):
            self.run_action('claim', task)

    def test_collision_on_port_and_read_write_but_not_disjoint_work(self):
        todo = (ticket(1, 'src/a', resources=['port:80']) + ticket(2, 'src/b', resources=['port:80'])
                + ticket(3, 'src/c', inputs=['src/a']) + ticket(4, 'src/d'))
        task = self.project('client', todo)
        self.assertEqual([x['ticket'] for x in self.run_action('ready', task)], ['T1', 'T4'])
        self.assertFalse((self.root / '.artifacts').exists())

    def test_requires_verified_evidence_and_current_coordinator_check(self):
        task = self.project('deps', ticket(1, 'src/a', status='Verified') + 'Evidence: V4\n'
                            + ticket(2, 'src/b', 'T1') + ticket(3, 'src/c', 'T2'))
        self.assertEqual(self.run_action('ready', task), [])
        self.assertEqual([x['ticket'] for x in self.run_action('claim', task, verified=['T1'])], ['T2'])
        self.assertEqual(self.run_action('ready', task, verified=['T2']), [])

    def test_cycle_and_unresolved_prerequisite_fail_closed(self):
        for need in ('T2', 'T8', 'later'):
            task = self.project(need, ticket(1, 'src/a', need) + ticket(2, 'src/b', 'T1'))
            with self.assertRaises(ValueError):
                self.run_action('claim', task)

    def test_no_path_escape_widening_or_wildcard_claim(self):
        for i, path in enumerate(('src/../other', 'src/*', 'src/', 'outside.py', '.artifacts/workflow-axa/swarm.json')):
            task = self.project(f'bad{i}', ticket(1, path))
            with self.assertRaises(ValueError):
                self.run_action('claim', task)

    def test_stale_results_and_recovery(self):
        a, b = self.run_action('claim')
        self.assertEqual(self.run_action('status'), [a, b])
        self.head.return_value = 'b' * 40
        with self.assertRaises(ValueError):
            self.run_action('accept', attempt=a['attempt'])
        self.head.return_value = 'a' * 40
        (self.root / 'src/a').write_text('external change')
        with self.assertRaises(ValueError):
            self.run_action('accept', attempt=a['attempt'])
        self.run_action('release', attempt=a['attempt'])
        c, = self.run_action('claim')
        self.assertNotEqual(c['attempt'], a['attempt'])
        with self.assertRaises(ValueError):
            self.run_action('accept', attempt=a['attempt'])
        self.run_action('accept', attempt=b['attempt'])
        with self.assertRaises(ValueError):
            self.run_action('accept', attempt=b['attempt'])
        self.assertEqual(self.run_action('claim'), [])
        self.run_action('release', attempt=b['attempt'])

    def test_cancel_after_expiry_or_revocation(self):
        a, b = self.run_action('claim')
        with patch.object(swarm.time, 'time', return_value=a['expires'] + 10):
            with self.assertRaises(ValueError):
                self.run_action('accept', attempt=a['attempt'])
            self.assertEqual(self.run_action('claim'), [])
        swarm.offers.revoke(self.task, 1)
        for action in ('accept', 'claim'):
            with self.assertRaises(ValueError):
                self.run_action(action, attempt=b['attempt'])
        self.run_action('release', attempt=b['attempt'])
        self.assertEqual(self.run_action('status'), [a])

    def test_idle_slot_does_not_invalidate_later_attempt(self):
        a, b = self.run_action('claim')
        self.run_action('release', attempt=a['attempt'])
        self.assertTrue(self.run_action('accept', attempt=b['attempt'])[0]['accepted'])

    def test_release_is_bound_to_task_and_offer_after_reapproval(self):
        a, _ = self.run_action('claim')
        other = self.project('second', ticket(1, 'src/b'))
        with self.assertRaises(ValueError):
            self.run_action('release', other, attempt=a['attempt'])
        swarm.offers.reapprove(self.task, 1, 'session', 'later-turn', 'other-presentation')
        with self.assertRaises(ValueError):
            self.run_action('accept', attempt=a['attempt'])

    def test_scope_and_decision_cache_integrity(self):
        path = self.task / 'offers/offer-1.json'
        original = json.loads(path.read_text(encoding='utf8'))
        for field, change in [('task', 'other'), ('decision', {}), ('hash', 'bogus')]:
            path.write_text(json.dumps({**original, field: change}), encoding='utf8')
            with self.assertRaises(ValueError):
                self.run_action('claim')

    def test_ticket_and_input_drift_after_dispatch(self):
        task = self.project('drift', ticket(1, 'src/a', inputs=['src/schema']) + ticket(2, 'src/b'))
        a, b = self.run_action('claim', task)
        (self.root / 'src/schema').write_text('external change')
        with self.assertRaises(ValueError):
            self.run_action('accept', task, attempt=a['attempt'])
        todo = task / 'TODO.md'
        todo.write_text(todo.read_text().replace('src/b', 'src/c'))
        with self.assertRaises(ValueError):
            self.run_action('accept', task, attempt=b['attempt'])

    def test_overlapping_resources_across_tasks(self):
        a = self.project('one', ticket(1, 'src/a', resources=['service:scores']))
        b = self.project('two', ticket(1, 'src/b', resources=['Service:Scores']))
        item, = self.run_action('claim', a)
        self.assertEqual(self.run_action('claim', b), [])
        self.run_action('release', a, attempt=item['attempt'])
        self.assertEqual(len(self.run_action('claim', b)), 1)

    def test_closed_branches_do_not_raise_priority(self):
        task = self.project('closed', ticket(1, 'src/a') + ticket(2, 'src/b') +
                            ticket(3, 'src/c', 'T1', status='Cancelled') +
                            ticket(4, 'src/d', 'T3') + ticket(5, 'src/e', 'T2'), 1)
        for action in ('ready', 'claim'):
            self.assertEqual('T2', self.run_action(action, task)[0]['ticket'])

    def test_recovery_lists_each_changed_path_once(self):
        task = self.project('overlap', ticket(1, 'src/a', inputs=['src/a']))
        self.run_action('claim', task)
        (self.root / 'src/a').write_text('partial')
        with patch.object(swarm.time, 'time', return_value=time.time() + swarm.LEASE + 5):
            self.assertEqual(['src/a'], self.run_action('recover', task)[0]['changed'])

    def test_first_claim_does_not_resolve_missing_state(self):
        resolve = Path.resolve
        def during_creation(path, *args, **kwargs):
            if path.name == 'swarm.json' and not path.exists():
                return path.parent
            return resolve(path, *args, **kwargs)
        with patch.object(Path, 'resolve', during_creation):
            self.assertEqual(2, len(self.run_action('claim')))

    def test_existing_aliased_state_refused(self):
        self.run_action('claim')
        resolve = Path.resolve
        def alias(path, *args, **kwargs):
            return self.root / 'other' if path.name == 'swarm.json' else resolve(path, *args, **kwargs)
        with patch.object(Path, 'resolve', alias), self.assertRaisesRegex(ValueError, 'reservation path'):
            self.run_action('claim')

    def test_priority_and_refill(self):
        task = self.project('chain', ticket(1, 'src/a') + ticket(2, 'src/b') + ticket(3, 'src/c', 'T2') + ticket(4, 'src/d', 'T3'), 1)
        first, = self.run_action('claim', task)
        self.assertEqual('T2', first['ticket'])
        self.run_action('release', task, attempt=first['attempt'])
        todo = task / 'TODO.md'
        todo.write_text(ticket(1, 'src/a') + ticket(2, 'src/b', status='Verified') + 'Evidence: V4\n' +
                        ticket(3, 'src/c', 'T2') + ticket(4, 'src/d', 'T3'))
        next_job, = self.run_action('claim', task, verified=['T2'])
        self.assertEqual('T3', next_job['ticket'])

    def test_recovery_never_releases_an_unknown_writer(self):
        claims = self.run_action('claim')
        self.assertEqual([], self.run_action('recover'))
        (self.root / 'src/a').write_text('partial')
        with patch.object(swarm.time, 'time', return_value=time.time() + swarm.LEASE + 5):
            result = self.run_action('recover')
            self.assertEqual([['src/a'], []], [c['changed'] for c in result])
            self.assertEqual(claims, self.run_action('status'))
            self.assertEqual([], self.run_action('claim'))
            self.assertEqual([], swarm.run(self.task, 2, 'recover'))
            self.run_action('release', attempt=claims[1]['attempt'])
            self.assertEqual('T2', self.run_action('claim')[0]['ticket'])
            self.assertEqual('partial', (self.root / 'src/a').read_text())

    def test_reversal_and_followup_restriction_do_not_keep_old_authority(self):
        self.run_action('claim')
        data = dict(behaviour='Remove score labels.', paths=['src/', '.artifacts/workflow-axa/'],
                    delegable_paths=['src/'], worker_cap=2)
        swarm.offers.revise(self.task, 1, data)
        swarm.offers.revise(self.task, 2, dict(data, conditions=['review first']))
        for number in [1, 2, 3]:
            with self.assertRaises(ValueError):
                swarm.run(self.task, number, 'claim')
