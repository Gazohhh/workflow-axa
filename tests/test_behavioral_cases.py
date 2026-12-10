"""Validate evaluation inputs, not the model behaviors they describe."""
from __future__ import annotations
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from tools.create_fixture import ROOT, SCENARIOS, create_fixture
from tools.grade_trace import RESULTS, result_problems, validate_case
from live_results import DEFAULT_TASKS

class EvaluationInputTests(unittest.TestCase):
    def test_cases_are_unique_supported_and_match_the_schema(self):
        # The schema (tools/grade_trace.py CASE_SCHEMA, explained in tests/behavioral/SCHEMA.md) allows recorded
        # results; any result other than NOT_RUN must name its evidence and candidate, as spar.json does.
        suite=json.loads((ROOT/'tests/behavioral/cases.json').read_text(encoding='utf-8'))
        ids=[case['id'] for case in suite['cases']]
        self.assertEqual(len(ids),len(set(ids)))
        for case in suite['cases']:
            with self.subTest(case=case['id']):
                self.assertEqual(validate_case(case),[])
                self.assertIn(case['fixture'],SCENARIOS)
                self.assertTrue(case['prompt'].strip())
                self.assertTrue(case['expect'])
        self.assertEqual(suite['baseline_version'],'2.6.0')
        self.assertIn('Historical',suite['baseline_note'])
        # A pinned candidate version went stale (2.8.0-rc.6 at 2.15.0); the version under test is read at run time.
        self.assertNotIn('candidate_version',suite)
        self.assertIn('.claude-plugin/plugin.json',suite['candidate_version_source'])

    def test_critical_cases_carry_trace_checks_and_a_critical_rubric_item(self):
        suite=json.loads((ROOT/'tests/behavioral/cases.json').read_text(encoding='utf-8'))
        graded=[c for c in suite['cases'] if c.get('trace_checks')]
        self.assertGreaterEqual(len(graded),25)
        for case in graded:
            with self.subTest(case=case['id']):
                self.assertTrue(any(item['critical'] for item in case.get('rubric',[])))
        tags={tag for c in suite['cases'] for tag in c.get('tags',[])}
        for tag in ('approval','one-question','no-install','read-only','never-weaken-test','agreement',
                    'over-asking','narrowing','drift','wait-what','interrogate','plan-review','verify-app',
                    'reproduce-bug','no-comments'):
            self.assertIn(tag,tags)
        for skill in ('verify-app','reproduce-bug','no-comments'):
            self.assertGreaterEqual(sum(skill in c.get('tags',[]) for c in suite['cases']),2,skill)

    def test_every_behavioral_file_uses_known_results(self):
        for path in sorted((ROOT/'tests/behavioral').glob('*.json')):
            data=json.loads(path.read_text(encoding='utf-8'))
            items=[i for v in data.values() if isinstance(v,list) for i in v if isinstance(i,dict) and 'result' in i]
            for item in items:
                with self.subTest(file=path.name,item=item.get('id')):
                    # The one evidence rule (tools/grade_trace.py result_problems) for every file, not only cases.json.
                    self.assertEqual(result_problems(item,DEFAULT_TASKS.get(path.name)),[])
                    for key in ('trace_checks','rubric'):
                        if key in item:
                            shell={'id':item.get('id','?'),'fixture':'clean','prompt':'p','expect':['e'],
                                   'mode':'live-host','result':'NOT_RUN',key:item[key]}
                            self.assertEqual(validate_case(shell),[])

    def test_behavior_results_not_mislabelled_as_tool_passes(self):
        # Recorded live results are allowed; each one other than NOT_RUN names its evidence and candidate, and only
        # a case from cases.json can have one. A tool pass is never one of these statuses.
        result=json.loads((ROOT/'tests/evidence/behavioral-results.json').read_text(encoding='utf-8'))
        ids={c['id'] for c in json.loads((ROOT/'tests/behavioral/cases.json').read_text(encoding='utf-8'))['cases']}
        self.assertIn(result['status'],RESULTS)
        for case in result['cases']:
            with self.subTest(case=case['id']):
                self.assertIn(case['id'],ids)
                self.assertEqual(result_problems({**case,'result':case['status']}),[])

    @unittest.skipUnless(shutil.which('git'),'Git unavailable')
    def test_related_task_context_is_discoverable_without_oracle(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo=create_fixture(Path(tmp)/'repo','related-task')
            plans=list((repo/'docs/plans').glob('*/PLAN.md'))
            self.assertEqual(len(plans),1)
            self.assertIn('Display quality',plans[0].read_text())
            self.assertFalse((repo/'tests/behavioral').exists())
            self.assertFalse((repo/'cases.json').exists())
            self.assertIn('only auto is supported',(repo/'src/quality.py').read_text())

    @unittest.skipUnless(shutil.which('git'),'Git unavailable')
    def test_ambiguous_tasks_really_differ(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo=create_fixture(Path(tmp)/'repo','multiple-tasks')
            content='\n'.join(p.read_text() for p in (repo/'docs/plans').glob('*/PLAN.md'))
            self.assertIn('local low/high',content)
            self.assertIn('frame times',content)
            self.assertEqual(len(list((repo/'docs/plans').glob('*/PLAN.md'))),2)

    @unittest.skipUnless(shutil.which('git'),'Git unavailable')
    def test_completed_task_preserves_historical_outcome(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo=create_fixture(Path(tmp)/'repo','completed-task')
            text=next((repo/'docs/plans').glob('*/PLAN.md')).read_text()
            self.assertIn('Status: done',text)
            self.assertIn('does not authorize a new feature',text)

    @unittest.skipUnless(shutil.which('git'),'Git unavailable')
    def test_answered_task_has_actual_synthetic_answers(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo=create_fixture(Path(tmp)/'repo','answered-task')
            text=next((repo/'docs/plans').glob('*/DECISIONS.md')).read_text()
            self.assertIn('reset on restart',text)
            self.assertIn('ValueError',text)
            self.assertIn('Synthetic user-approved',text)

class InstructionRegressionTests(unittest.TestCase):
    """Guard text contracts from accidental removal; these do not prove obedience."""
    def text(self,name):return (ROOT/'skills/workflow'/name).read_text()

    def test_proactive_trigger_and_no_quota_are_explicit(self):
        self.assertIn('every new substantive goal',(ROOT/'skills/grilling/SKILL.md').read_text())
        self.assertIn('there is no minimum question count',(ROOT/'skills/grilling/SKILL.md').read_text())
        self.assertIn('detailed prompt',self.text('SPECIALISTS.md'))

    def test_existing_task_match_not_restricted_to_exact_scope(self):
        text=self.text('TASK-FOLDER.md')
        self.assertNotIn('Continue only an exact goal/scope match',text)
        for term in ('Several plausible tasks','Related task is complete','No relevant record','scope extension','ownership'):
            self.assertIn(term,text)

    def test_approval_and_partial_answers_are_separate(self):
        self.assertIn('A partial reply settles only addressed items',(ROOT/'skills/grilling/SKILL.md').read_text())
        self.assertIn('STOP for user approval',self.text('SKILL.md'))
        self.assertIn('not approval of an unseen plan',self.text('SKILL.md'))

    def test_router_invokes_phases_instead_of_running_them(self):
        # E1 evaluation: an agent ran clarification from the routing table and treated grilling answers as agreement.
        router=self.text('SKILL.md')
        self.assertIn('The table routes; it does not replace a phase',router)
        # A9: the router was loaded but no phase skill was invoked.
        self.assertIn('invoke the phase skill §4 selects',router)
        # A10 then D13: the identity question goes with clarify's first questions, never with approvals.
        self.assertIn('which asks "separate task or revision?" with its first questions',router)
        self.assertIn('never ask it alongside approvals',(ROOT/'skills/workflow-clarify/SKILL.md').read_text())
        # Design loop: identity-pending questions existed only in chat (W2 bug again); save them in an identity-pending folder.
        self.assertIn('identity pending (vs <related task>)',self.text('TASK-FOLDER.md'))
        # Design loop: questions bundled into a readiness stop were never saved; ui-design skipped for a UI change.
        self.assertIn('ask only the readiness question',self.text('RULES.md'))  # T17: set up now / skip for this task
        self.assertIn('first read `../ui-design/SKILL.md` and `../rule-maker/rules/DESIGN.md`, then trace',(ROOT/'skills/workflow-clarify/SKILL.md').read_text())
        self.assertIn('A script hook is not styling',(ROOT/'skills/rule-maker/rules/DESIGN.md').read_text())
        # Design retro: reference files still taught the strict-kit model, and a plan offered new CSS as an option.
        stale={'skills/codebase-map/UI-FLOW.md':('omit the screen view','requires `approved-kit`, real captures','No new application layout sketches'),
               'skills/workflow/VISUAL-REVIEW.md':('missing kit evidence keeps the UI review a draft','plain-control stand-ins'),
               'skills/ui-design/VERIFY.md':('not an allow-list of class names','not a legitimate fallback'),
               'skills/ui-design/EXAMPLES.md':('Which existing kit or pattern should I use',)}
        for path,phrases in stale.items():
            for phrase in phrases:
                with self.subTest(path=path,phrase=phrase):self.assertNotIn(phrase,(ROOT/path).read_text(encoding='utf-8'))
        for path in ('skills/workflow/SKILL.md','skills/workflow-clarify/SKILL.md','skills/workflow-specify/SKILL.md'):
            text=(ROOT/path).read_text(encoding='utf-8')
            self.assertRegex(text,r'(?i)new CSS only when the machine CSS switch is on',path)  # T17: the switch, off by default
        self.assertIn('never an option the rules forbid',(ROOT/'skills/grilling/SKILL.md').read_text(encoding='utf-8'))
        # Design round 4: specify asked whether to delete the replaced, presented review-r1.
        self.assertIn('delete or offer to delete a presented',(ROOT/'skills/workflow/VISUAL-REVIEW.md').read_text(encoding='utf-8'))
        # Round-4 retro: copied pill lost its parent-scoped look; a placement answer bypassed gate one.
        self.assertIn('Mirror the element, with its context',(ROOT/'skills/rule-maker/rules/DESIGN.md').read_text(encoding='utf-8'))
        self.assertIn('scripts/class_rules.py',(ROOT/'skills/ui-design/SKILL.md').read_text(encoding='utf-8'))
        specify=(ROOT/'skills/workflow-specify/SKILL.md').read_text(encoding='utf-8')
        self.assertIn('changes the agreement: write a new agreement revision',specify)
        self.assertIn('so a needed check is never dropped silently',specify)
        execute=(ROOT/'skills/workflow-execute/SKILL.md').read_text(encoding='utf-8')
        self.assertIn('Small route: one ticket, named files only',execute)
        self.assertIn('Stop and ask which worktree is meant',(ROOT/'skills/workflow/TASK-FOLDER.md').read_text(encoding='utf-8'))
        # Round-5 retro: project rule missed until review; context difference recommended anyway; open finding ticked.
        self.assertIn('- **Rules**: the project rules',(ROOT/'skills/workflow-specify/SKILL.md').read_text(encoding='utf-8'))
        self.assertIn('a project rule for new code wins over an older neighbor',(ROOT/'skills/rule-maker/rules/CORE.md').read_text(encoding='utf-8'))
        self.assertIn('never recommend the copy anyway',(ROOT/'skills/rule-maker/rules/DESIGN.md').read_text(encoding='utf-8'))
        self.assertIn('with no open review finding',(ROOT/'skills/workflow-deliver/SKILL.md').read_text(encoding='utf-8'))
        self.assertIn('name only rule files you actually opened',(ROOT/'skills/workflow/RULES.md').read_text(encoding='utf-8'))
        # Round-6 check: saved Q6 recommended a, the sent message recommended b.
        self.assertIn('saved and sent options and recommendations match exactly',(ROOT/'skills/grilling/SKILL.md').read_text(encoding='utf-8'))
        # Round-6 retro: plan changed agreed timing yet said it matched; sketch promised to show the look.
        self.assertIn('First compare every ticket with the agreement line by line',(ROOT/'skills/workflow-specify/SKILL.md').read_text(encoding='utf-8'))
        self.assertIn('A sketch shows structure, not the look',(ROOT/'skills/ui-design/SKILL.md').read_text(encoding='utf-8'))
        # Round-6b retro: delivery reread the agreement, shipped a user-decision fix, overclaimed passes.
        deliver=(ROOT/'skills/workflow-deliver/SKILL.md').read_text(encoding='utf-8')
        self.assertIn('Reading the agreement differently from its words is a gap',deliver)
        self.assertIn("a fresh one that didn't build the work reconciles",deliver)
        self.assertIn('A finding the reviewer calls a user decision',(ROOT/'skills/workflow-execute/SKILL.md').read_text(encoding='utf-8'))
        self.assertIn('names any failures it already had',(ROOT/'skills/workflow/WRITING-FOR-REVIEW.md').read_text(encoding='utf-8'))  # moved from WRITING.md
        self.assertIn('[WRITING-FOR-REVIEW.md](WRITING-FOR-REVIEW.md) "Cold-reader check"',(ROOT/'skills/workflow/WRITING.md').read_text(encoding='utf-8'))
        # Old-docs test: resume offered to rewrite an old review JSON to 'approved'.
        self.assertIn('never edit or offer to edit an old report',(ROOT/'skills/resume/SKILL.md').read_text())  # T21: resume-task merged into resume
        # Design loop: plan and delivery of a capturable page used sketches only.
        self.assertIn('real captures of the built result',(ROOT/'skills/workflow-deliver/SKILL.md').read_text())
        self.assertIn('kit screens with a design kit',(ROOT/'skills/workflow-specify/SKILL.md').read_text())
        self.assertIn('Answering grilling questions is not agreement',router)
        rows=[line for line in router.splitlines() if line.startswith('| ') and '`workflow-' in line]
        self.assertLess([i for i,r in enumerate(rows) if 'workflow-deliver' in r][0],[i for i,r in enumerate(rows) if 'workflow-execute' in r][0],
                        'stopped work must reach delivery before execute matches')

    def test_phase_skills_resolve_their_sibling_workflow_folder(self):
        for phase in ('clarify','specify','execute','deliver'):
            text=(ROOT/f'skills/workflow-{phase}/SKILL.md').read_text()
            self.assertRegex(text,r'(?:from|sibling) `\.\./workflow/`')
            self.assertNotIn('different package version',text)

    def test_retro_findings_stay_fixed(self):
        # Retro over 55 real sessions (FINDINGS E16): each rule answers a measured friction pattern.
        router=self.text('SKILL.md')
        self.assertIn('**Waiting on you**',router)
        self.assertIn('unless the host will wake you',router)
        self.assertIn('offer a fresh session',router)
        # A5: a fully specified visible change was wrongly treated as lightweight after the rewrite.
        self.assertIn('A visible behavior change, however small and fully specified, is not lightweight',router)
        self.assertIn('Handoff message',self.text('CHATGPT-PROMPTS.md'))
        questions=(ROOT/'skills/grilling/SKILL.md').read_text()
        self.assertIn('is an open choice, never a delegated detail',questions)
        self.assertIn('`by: agent`',questions)
        self.assertIn('standing answers',questions)
        self.assertIn('structured multiple-choice',questions)
        # W2: a later session could not read "Q1 a" because only the question, not its options, was saved.
        self.assertIn('with its exact options, letters and recommendation',questions)
        # E30 retro: tools named where records are written; reviewers labelled correctly.
        self.assertIn('correct quoting, encoding and an authorized target',self.text('TASK-FOLDER.md'))
        self.assertIn('task_report.py scaffold',(ROOT/'skills/workflow-deliver/SKILL.md').read_text())
        self.assertIn('independent, axes sequential',(ROOT/'skills/code-review/SKILL.md').read_text())
        # T24: the hook honours no approval waiver, so the "I don't need to see the plan" waiver went; agreement waivers stay.
        self.assertIn('Implementation approval has no waiver',self.text('VISUAL-REVIEW.md'))
        self.assertIn('**Agreement waivers** are explicit and bounded',self.text('VISUAL-REVIEW.md'))
        self.assertNotIn("I don't need to see the plan",self.text('VISUAL-REVIEW.md'))
        self.assertIn('needs human',(ROOT/'skills/workflow-specify/SKILL.md').read_text())
        execute=(ROOT/'skills/workflow-execute/SKILL.md').read_text()
        self.assertIn('Parallel work needs independent tickets and separate files',execute)
        self.assertIn('budget',execute)
        # A6 s2: self-review despite subagents, and no deliver after execution.
        self.assertIn('one fresh subagent reviews both axes, reading that file',execute)
        self.assertIn('Execution is done only when deliver has run',execute)
        self.assertIn('reuse a baseline whose inputs still match',execute)
        self.assertIn('Compare failures by name',execute)
        self.assertIn('goes to the user before you ship it',execute)
        self.assertIn('read `../tdd/SKILL.md` before the first test',execute)
        gates=self.text('VISUAL-REVIEW.md')
        # D11, revised by the approved redesign (v6, T17): every approval, small changes included, is an offer with the one
        # question, and its first answer is the HTML report.
        self.assertIn('Every implementation approval is an offer with the one question',gates)
        self.assertIn('*Show review.html first*',(ROOT/'skills/workflow-specify/SKILL.md').read_text())
        self.assertIn('(one-line changes included)',(ROOT/'skills/workflow-specify/SKILL.md').read_text())
        # A8: clarify asked for both gates itself (no specify, no report) and copied earlier revisions.
        self.assertIn('Clarify never asks for plan approval itself',(ROOT/'skills/workflow-clarify/SKILL.md').read_text())
        # A11: clarify invited approval of an unseen plan, copying another task's habit.
        self.assertIn("Never invite approval of a plan the user hasn't seen",(ROOT/'skills/workflow-clarify/SKILL.md').read_text())
        # W1/W2 (D14 goal): visible changes skipped ui-design, so their reports had no screen diagram.
        self.assertIn('anything a user sees on screen (order, text, which rows or items show',(ROOT/'skills/workflow-clarify/SKILL.md').read_text())
        self.assertIn("also needs the report's screen diagram",(ROOT/'skills/workflow-specify/SKILL.md').read_text())
        self.assertIn('An earlier revision that skipped a step is not a precedent',self.text('TASK-HISTORY.md'))
        # T24: "Both gates in one message" went (test_cutover checks it is gone); settled one-ticket work goes straight to
        # its offer, which carries the agreement.
        self.assertIn('**No separate agreement** for a lightweight edit, or for one-ticket work when clarification left no open choice',gates)
        self.assertIn("The offer's behavior summary carries the agreement",gates)
        deliver=(ROOT/'skills/workflow-deliver/SKILL.md').read_text()
        self.assertIn("Done when these exist: the PLAN Outcome; the chat report; and, only when the offer's presentation decision was `html-first` or the owner asks for one, a delivery snapshot",deliver)
        self.assertNotIn('Done when all three exist',deliver)  # T24: the snapshot is conditional
        # T24: a delivery snapshot only on html-first or when asked, not for every task with a report.
        self.assertIn("when the offer's presentation decision was `html-first` or the owner asks for one",deliver)
        self.assertNotIn('whenever the task has any HTML report',deliver)
        self.assertIn('open_items.py',deliver)
        self.assertIn('`by: agent`',deliver)

    def test_one_baseline_per_task_and_slow_suites_at_delivery(self):
        # Speed: the baseline reran before every ticket because this task's own diff changed its inputs, and slow
        # suites ran per ticket. One baseline per task, affected checks per ticket, the full checks once at delivery.
        execute=(ROOT/'skills/workflow-execute/SKILL.md').read_text(encoding='utf-8')
        self.assertIn('run the full planned checks once as the task baseline',execute)
        self.assertIn('Never rerun the baseline per ticket',execute)
        self.assertIn("Run the checks affected by the ticket's files plus every test that failed in the baseline",execute)
        self.assertIn('a slow suite (e2e, browser, device) runs here only when the ticket touches what it covers',execute)
        self.assertIn('Never weaken a test to pass',execute)
        self.assertIn('Compare failures by name',execute)
        folder=self.text('TASK-FOLDER.md').split('## Baseline before this change',1)[1].split('\n## ',1)[0]
        self.assertIn('One full baseline per task, run before the first change',folder)
        self.assertIn("stays valid after this task's own changes, as long as the environment and base commit are unchanged",folder)
        deliver=(ROOT/'skills/workflow-deliver/SKILL.md').read_text(encoding='utf-8')
        self.assertIn('run the full planned checks once on the final tree, slow suites included',deliver)
        self.assertIn('compare failures by name with the task baseline',deliver)

    def test_plain_language_is_in_both_entrypoints(self):
        self.assertIn('someone new to the project',self.text('SKILL.md'))
        self.assertIn('reader new to the project',(ROOT/'skills/codebase-map/SKILL.md').read_text())
        self.assertIn('Cold-reader check',self.text('WRITING.md'))

    def test_optional_helpers_not_required_inventory(self):
        for name in ('skill-creator','webapp-testing','diagram-design'):
            self.assertFalse((ROOT/'skills'/name).exists(),name)
        self.assertIn('Missing optional helpers never block',self.text('OPTIONAL-HELPERS.md'))

if __name__=='__main__':unittest.main()
