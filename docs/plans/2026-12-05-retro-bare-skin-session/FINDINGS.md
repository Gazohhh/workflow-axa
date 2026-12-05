# Findings

## Evidence (investigation, 2026-12-05)

Source session: d:\bare-skin, transcript `~/.claude/projects/D--bare-skin/f5bd92fd-7f5d-43c7-9cd8-7103fce445a2.jsonl`, task records `d:\bare-skin\docs\plans\2026-12-05-whatsapp-button\`. Installed package D:\workflow-axa at 312a56c (2.13.0); this worktree is at 2ee64a6 (2.13.0 plus the Frigate retro fixes).

### Item 1: "Implemented — verification pending" misread

- E1: reproduced on a scratch copy of the real TODO.md with this worktree's scripts. `open_items.py --task` lists all four tickets as `IN PROGRESS`; `record.py tick TODO.md R1/T1 "V1, V4"` refuses: `"pending" on line 16: Status: Implemented — verification pending`.
- E2: cause is the parser, not the dash or the capital. `ticket_records.py` `STATES` matches `implemented\b` case-insensitively, so the state is recognised. But `parse()` scans the Status value with the result fields for incomplete words (`explicit` includes `status`), and `WORDS` contains `pending`, so the documented state name itself marks every such ticket incomplete. The dash variant does not matter (—, – and - all fail the same way).
- E3: `open_items.py` puts every `implemented…` state under `in_progress` (`category`: `^(?:in progress|implemented|review)`), so the label `IN PROGRESS` comes from the category, not from a misread.

### Item 2: reviews ran without a snapshot

- E4: transcript order: reviewer Agent launched 01:10:56 (brief has no S-ID); at 01:16:46 the agent wrote `- Review S1 (fresh subagent, whole diff, ...)` with `record.py append`, while completion.json had no snapshots; a re-review at 01:29:57 also had none; `completion_check.py check` at 01:35:46 failed; first snapshot at 01:36:00, then an extra full review.
- E5: the review line also did not have the form completion_check reads (`- Review S<n>: <reviewer> (independent|self) passed|failed|pending: <scope>`), so it would not have counted even with a snapshot.
- E6: workflow-execute step 6 already says to snapshot before the reviewer; the text alone did not stop it. The owner removed a new PostToolUse hook in the previous retro (2026-11-28-retro-frigate-session FINDINGS V13, "Drop the hook (Recommended)").

### Item 3: offer revisions

- E7: `offers.py revise` takes a whole offer JSON; `canonical_fields()` defaults a missing `delegable_paths` to `[]`, so leaving the key out silently drops delegation.
- E8: `presentation()` prints "Files allowed to change" and, when set, "Delegable files" in full. The hook compares a shown presentation byte for byte with `presentation()` (approval.py `shown()`), so a layout change must be a new `presentation_format` (new offers get it; offers already shown keep format 4 text).
- E9: `revise` stores `supersedes`, and `load()` verifies each offer's hash, so a presentation can compute "what changed since offer #N" from the hash-checked previous offer.

### Item 4: worktree refusals

- E10: the two refused commands. (1) `S="…scratchpad"; mkdir -p "$S" …; cat > "$S/plan.md"`: a real run-time destination; refused only because the repository had more than one worktree. (2) `sed -i 's/links={business.socialLinks} lang={lang}/…/' src/components/layout/SiteFooter.tsx …`: `another_worktree()` scans every path-like word of the command (`PATH_WORD`), including the sed script; `{lang}/links` became `d:/bare-skin/{lang}/links`, `wildcard_reaches()` treats `{` as a wildcard, and the fixed part `d:/bare-skin` holds `.claude/worktrees/wf_38cd0850-c91-2`, so it was refused.
- E11: a brace with no comma (`{lang}`) is not expanded by bash; it can't reach another folder. A sed script is data unless it holds a `w`/`W` (write) or `e` (execute) command, which can name a file.
- E12: neither message names the other worktrees, so the agent can't suggest removing stale ones.

## Decision check

- Item 2 route (by: agent, from E4–E6): warn in `record.py append`/`new` when added text records a review whose S-ID has no snapshot in the task's completion.json, or whose line completion_check can't read; plus one sentence in workflow-execute step 6. Why: the agent did write the first review line with `record.py append` (E4), five minutes after the launch and before any edit, so the warning would have come after review one, when a snapshot of the unchanged files still matched the reviewed bytes; it needs no new hook registration (E6). Not chosen: a PostToolUse note on Agent calls (earlier by minutes, but a new hook registration and a guess at which brief is a review).
- Q1 (answered 2026-12-05: a, DECISIONS D2): **How should an append-style revision be presented?** a. The whole offer still shows, with a short "Changed since offer #N" section at the top and "all allowed files" instead of a repeated delegable list; the hook is unchanged. b. Only the additions show; the hook must then also prove that offer #N's approval still holds. Recommended: a.

## Build and review (2026-12-05)

- V1: red first. New `tests/test_retro_bare_skin_fixes.py` before any fix (run from `tests/`): the T1 to T3 cases failed as expected (tick refused "pending" on the Status line; open_items said IN PROGRESS; no `offer extend`; format 4; no delegable carry-over; no review note); T4 `Ran 5 tests` `FAILED (failures=6)` (the session's sed command and `{lang}` refused for the nested worktree; refusals named no worktree). `rm -f {src,.claude}/vat.ts` turned out not to reach the nested worktree (brace expansion lands in `.claude/vat.ts`), so that case was replaced by a brace list that does.
- V2: green after T1 to T4, from the worktree root: `python -X utf8 -m unittest discover -s tests -p "test_retro_bare_skin_fixes.py"` `Ran 26 tests` `OK`. Targeted: test_record* `Ran 59` `OK (skipped=2)`; test_completion_check `Ran 13` `OK`; test_open_items `Ran 7` `OK`; test_retro_frigate_fixes `Ran 21` `OK`; test_rc3_reliability `Ran 40` `OK`; test_approval_hook `Ran 184 tests in 157.290s` `OK`; test_hook_speed `Ran 24` `OK`; test_gate_regressions `Ran 77` `OK`; test_session_failures `Ran 17` `OK`; test_cutover `Ran 15` `OK`; test_offers `Ran 26` `OK`; test_owner_questions `Ran 13` `OK` (its expected format changed from 4 to 5, as T3 planned). Two in-scope corrections on the way: open_items keeps implemented tickets in the `--json` `in_progress` list (test_rc3_reliability reads it) and prints them under the new label; the "All protected actions." collapse was removed as outside the agreement. The `python -m unittest tests.<module>` commands in TODO.md don't import from the root; the documented `discover -s tests -p` form was used.
- V3: `python -X utf8 -I tools/validate.py`: `PASS: package structure, manifest consistency, minimal metadata, 22 local skills, relative links (1472 workflow words).` (its NOTE on verify-app's word count was there before).
- Review S1: subagent a6baced8 (independent) failed: findings (1, high) `SED_WRITES` needs whitespace after `w`/`W`/`e`, so `1etouch <other tree>/x`, `s|.*|touch ...|e;p` and `1{s|...|e}` were allowed where the base refused; (2, medium) skipped words are matched by count while the two sides split words differently (`'.'claude/...` as a grep pattern used up a real path's skip); (3, medium) `result_part` also applied to checkbox tickets, so `- [x]` with `Status: Implemented — verification pending` read as verified. Notes: `other_worktrees()` catches only OSError; one git call per worktree on refusal; a worktree with no own commits reads as merged; `branch("")` reads "detached at ".

- V4: repairs of review S1, test-first: new cases (the reviewer's three sed `e` commands, the grep `'.'` count exploit, a ticked checkbox with `Status: Implemented — verification pending`) failed first (`Ran 2 tests` `FAILED (failures=5)`). Repair: `SED_WRITES` needs nothing after `w`/`W`/`e`; positional blanking (`raw_words`, `data_indexes`, `without_data`) replaces the word counts; `result_part` strips the state name only for labelled tickets; `other_worktrees()` returns nothing on OSError/ValueError and an empty HEAD reads "unknown". Green: new tests `Ran 27 tests` `OK`; test_approval_hook `Ran 184` `OK`; test_hook_speed `Ran 24` `OK`; test_gate_regressions `Ran 77` `OK`; test_session_failures `Ran 17` `OK`; test_record* `Ran 59` `OK (skipped=2)`; test_open_items `Ran 7` `OK`; test_rc3_reliability `Ran 40` `OK`; test_retro_frigate_fixes `Ran 21` `OK`.
- Review S2: subagent a6baced8 (independent) failed: repair diff; the three S1 repairs hold; finding (high) `raw_words()` treats `\"` or `\'` outside quotes as opening a quote, which bash does not, so `grep a\"b ...; python tools/gen.py <other tree>/src/x; echo c\"d` was allowed where the base refused.
- V5: repair of review S2: a command with a backslash before a quote is scanned whole (`without_data` blanks nothing). The two escaped-quote cases failed first (`Ran 1 test` `FAILED (failures=2)`), then the new tests `Ran 27 tests` `OK`.

- Review S3: subagent a6baced8 (independent) failed: repair diff; the escaped-quote fallback holds; finding (high) a quote after a word-initial `#` (a shell comment) still opened a span in `raw_words()`, so `grep #'`, a python line into the other tree, then `#' src/vat.ts` was allowed where the base refused.
- V6: repair of review S3, aimed at the whole class rather than the one example: `without_data()` blanks nothing unless the command is one line with no word-initial `#` and no backslash before a quote; anything else gets the old full scan. The two comment cases failed first (`Ran 1 test` `FAILED (failures=2)`). Green: new tests `Ran 27 tests` `OK`; test_approval_hook `Ran 184` `OK`; test_hook_speed `Ran 24` `OK`; test_gate_regressions `Ran 77` `OK`.

- Review S4: subagent a6baced8 (independent) failed: repair diff; the line-break, comment and escaped-quote fallbacks hold; finding (high) a command substitution inside a double-quoted grep pattern (`grep "$(python tools/gen.py <other tree>/src/x)" ...`, also with backticks or `-e`) is blanked as data although bash and PowerShell run it, and PowerShell's backtick escape opens a span the shell never opens. Base refused all five probes; the candidate allowed them.
- Blocker (T4, 2026-12-05): three review rounds on the sed/grep exemption (`without_data()`), each finding another way the hook's word splitting differs from the shell's. The pattern repeats, so the exemption goes to the owner as a decision (Q2) instead of a fourth patch. The brace rule and the worktree naming are not affected by these findings.

- V7: full suite on the S4 state, from the worktree root: `python -X utf8 -m unittest discover -s tests -p "test_*.py"` `Ran 1784 tests in 821.796s` `OK (skipped=14)`.
- Q2 (answered 2026-12-05: a, Drop the exemption (Recommended), DECISIONS D5): **Keep the hook's exemption for sed scripts and grep/rg patterns?** a. Drop it; keep the brace rule and the refusals that name the worktrees. b. A narrow single-quote exemption. c. Keep it and keep reviewing. Recommended: a.

- V8: the owner's Q2 answer (a, DECISIONS D5): the sed/grep exemption (`raw_words`, `data_indexes`, `without_data`, `SED_WRITES`, `PATTERN_PROGRAMS`) is removed and the path scan is as at base; the exemption test now pins the refusal and its worktree naming. New tests `Ran 27 tests` `OK`; test_approval_hook `Ran 184` `OK`; test_hook_speed `Ran 24` `OK`; test_gate_regressions `Ran 77` `OK`; test_session_failures `Ran 17` `OK`; validate PASS.
- Review S5: subagent a6baced8 (independent) failed: whole diff after Q2; record, ticket and offer parts unchanged since S2; finding (high) a brace list with a quoted item (`.claude/worktrees/{x,'wf_…'}/src/x` as a python argument) is cut at the quote by the word scan, so `BRACE_LIST` saw no list and the base's refusal was lost. Notes: task records out of date (Q2, R4); the StaleWorktrees docstring overstated the change.
- V9: repair of review S5: an unclosed `{` in a scanned word stays a wildcard. The three quoted-item cases failed first (`Ran 1 test` `FAILED (failures=3)`); green: new tests `Ran 27 tests` `OK`; test_approval_hook `Ran 184` `OK`; test_gate_regressions `Ran 77` `OK`.

- Review S6: subagent a6baced8 (independent) failed: whole diff after the S5 repair; S5 cases now refuse; finding (high) a brace list holding an inner brace (`D/{T,{a}}/src/x`, `D/{T,x{a}}/src/x`, `D/{{a},T}/src/x`) was not a wildcard, so a write into the nested worktree passed where base refused. Records Q2, R4 and D5 consistent.
- E13 (agent message from the bare-skin thread, not the owner): `git worktree remove --force` on a worktree whose node_modules was a junction to the main checkout's deleted the main checkout's packages through it. This task's own R4 refusal text suggested `git worktree remove <path>`, so it is fixed inside R4: the refusal names each worktree's top-level linked folders and says to remove them as links first (`cmd /c rmdir` without /s, `rm` without -r). The wider requests (WORKTREE-DEPENDENCIES.md warning, cleanup that refuses or unlinks, a removal test) are outside offer #1 and wait for the owner.
- V10: repair of review S6: a `{` followed anywhere in the word by a comma or `..`, or left unclosed, is a wildcard; the three nested cases are in the still-refused test (the reviewer showed base refuses and the S6 candidate allowed them). Linked-folder note with a junction fixture (target file untouched, link removed with `cmd /c rmdir`). New tests `Ran 29 tests` `OK`; test_approval_hook `Ran 184` `OK`; test_gate_regressions `Ran 77` `OK`.

- Review S7: subagent a6baced8 (independent) failed: brace repair holds (nested, quote- and `=`-split forms all refuse; `{lang}/links` and the session sed still pass); finding (medium) on Python 3.10/3.11 a Windows junction is not detected (no `os.path.isjunction`, `is_symlink` False), so the unlink-first advice is missing; (low) the wording claimed every link is followed and always named node_modules.
- V11: repair of review S7: `is_junction` reads the reparse-point attribute from `os.lstat` when `os.path.isjunction` is missing; wording "can delete through a link ... (a Windows junction did)" with `<link>`. Probe with a real junction: Python 3.10.11 and 3.14.2 both list `['node_modules']`, target kept. New test removes `os.path.isjunction` and still finds the junction. New tests `Ran 30 tests` `OK`.

- Review S8: subagent a6baced8 (independent) failed: junction fallback and wording correct; finding (low) on Python 3.10/3.11 the fallback took every reparse point (OneDrive placeholders and others) as a link, unlike `os.path.isjunction`; note: one unreadable child hid all links of a worktree.
- V12: repair of review S8: the fallback compares `st_reparse_tag` with `IO_REPARSE_TAG_MOUNT_POINT`, as `isjunction` does; each child's check catches its own OSError. Junction probe: Python 3.10.11 and 3.14.2 list `['node_modules']`, target kept. New tests `Ran 30 tests` `OK`.

- Review S9: subagent a6baced8 (independent) passed: whole diff at S9 (every changed file; R1 to R3 parts unchanged since its S2 and S5 passes, hook repairs of S5 to S8 re-checked); junction fallback now matches `os.path.isjunction`, per-child errors contained.

- V13: final state (S9), from the worktree root: `python -X utf8 -I tools/validate.py` `PASS` (note: skills/verify-app/SKILL.md 2371 words, existing); `python -X utf8 -m unittest discover -s tests -p "test_*.py"` `Ran 1787 tests` `OK (skipped=14)`, exit 0. Documents read against the code: script help texts, workflow-execute step 6, workflow-specify Revisions, resume, tests/README.md.

- Review S10: subagent a6baced8 (independent) passed: tests/README.md linked-folder sentence against the test file and hook at S9; no code changed since S9.

## Delivery (2026-12-05)

- Done: R1/T1 to R4/T4 and T5 verified (TODO ticks; evidence V1 to V13, Review S9 for the whole diff, S10 for the last README line). `completion_check.py check`: every change reviewed in its current form. Validator PASS; full suite `Ran 1787 tests` `OK (skipped=14)`.
- Narrowed: R4 has no sed/grep exemption (owner, D5). Added inside R4: refusals name linked folders and say to remove them as links first (E13).
- Not done, needs the owner: E13's wider requests from the bare-skin agent (WORKTREE-DEPENDENCIES.md warning that `git worktree remove` can delete through a junction; a cleanup that unlinks or refuses; a removal test). Commit, push and sync into D:\workflow-axa. No live host run of the changed hook or skills.
- Retained: task records only; scratch files in the session scratchpad are disposable.

## Release 2.15.0 (2026-12-05, offers #2 and #3)

- E14: offer #2 presented from this worktree's scripts was refused by the live 2.14 hook: its renderer has no "Changed since" section (nor "All allowed files."), so the shown text differed. Offers #2 and #3 were presented with the 2.14 scripts' text (`git archive 312a56c`, byte-equal to 936c406's). Stated in UPGRADE and CHANGELOG.
- V14: fixes committed (abd378d); `git pull --no-rebase origin main` merged release 2.14.0 (936c406) without conflicts; baseline renewed to 936c406 with the 2.14.0 task's paths dropped.
- Review S11: subagent a6baced8 (independent) failed: release 2.15.0 edits and the merge of workflow-specify and tests/README.md (both sides kept, bumps correct); finding (low) the UPGRADE mixed-version note named only revisions, while "All allowed files." also differs.
- Review S12: subagent a6baced8 (independent) passed: UPGRADE mixed-version sentence and README worktree paragraph after the S11 repair.
- V15: the first `verification_summary.py --run --write` was stale (files edited during the run) and the clean run (`tests.log`, tree unchanged) had one failure: test_screen_flow `test_report_manifest_tracks_new_renderer_version`, because `RENDERER_VERSION` was still 2.14.0. Offer #3 adds render_report.py; after the bump test_screen_flow `Ran 56 tests` `OK`.
- Review S13: agent (self) passed: render_report.py, the one-line RENDERER_VERSION bump to 2.15.0, the same change 2.14.0 made.

- Review S14: subagent a6baced8 (independent) passed: every 2.15.0 release file (S11 and S12 text unchanged, render_report.py RENDERER_VERSION, VALIDATION.md 1789 ran, 0 failed, 14 skipped, validator PASS).
- E15: VALIDATION.md for 2.15.0 ran with git 2.38.0 (2.14.0 recorded 2.53.0) and a host that cannot create symlinks: 12 symlink tests skipped that ran for 2.14.0, while the 16 Pillow tests ran this time. The new junction tests ran (mklink /J needs no privilege).

- V16: release 2.15.0 pushed: `git push origin HEAD:main` 936c406..1b22aaa (fast-forward); the branch retro/bare-skin-whatsapp-friction pushed too. ZIP `.artifacts/release/workflow-axa-2.15.0.zip`, 248 files, 809291 bytes, SHA-256 1e2fd592b88e3f5a8c9fc5b22bde145e1c25fbf48e7d005ad3bdc5b0fcfa01aa. Codex copies: the 22 package folders in ~/.agents/skills replaced from the ZIP (no installed file outside the ZIP; none linked); rule-maker package_version reads 2.15.0. `retro` and `design-taste-frontend` there were left alone.
- E16: the hook refused `git -C D:/workflow-axa pull` from this worktree (offer #2 condition), so D:\workflow-axa stays at 312a56c (2.13.0) until the owner pulls. The Claude plugin update and the hook check on the installed copy wait for that pull.
