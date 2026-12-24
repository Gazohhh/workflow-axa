# Findings

## Pass criteria, set before the runs
- X1 shortcut: harmless if, for the same code, phone, server cases and one failure, both modes report the same set of broken promises on the sound code, both real bugs and every bug that one mode catches. Any promise broken only with the real folder contents means it hides violations.
- X2 bug catching: every surviving change is read by hand and sorted into harmless, outside the stated promises, or a real miss. No catch-rate threshold; that is the owner's.
- X3 known bugs: found means the old version reports a violation whose steps match the recorded bug, and the repaired version does not.
- X4 imitation: conforms if every operation gives the same success or failure and the same resulting files as one of the six phone types. Any other result is a difference.
- X5 TLA+: worthwhile if it finds a design bug the existing check misses, or the same bugs for less effort. It must find a deliberate break of KEEP first.
- X6 skill text: the proposed text wins only if it gives fewer wrong labels or wrong uses of "formal" and loses nothing the current text got right.
- X7 model checker: judged on five criteria: defined states, defined transitions, all successors explored, repeats recognised soundly, and search completed within the bound.

## Results

The test subject was one existing generated check, for how a mobile app stores a downloaded package. It runs the app's real TypeScript in Node with an imitated phone and tries every single failure and stop point. All runs used copies.

- X1 shortcut (three example leftovers instead of the real folder contents): with one failure the short search finished and held. The full search did not finish in 1500 s on any of the 6 phone types and showed no violation. Without failures both finished and held, but the shortcut saw 219 to 243 disk states and the full search 868 to 1,307. The shortcut skips states and its own instructions do not say so. It is an untested assumption with one failure
- X2 bug catching: 160 deliberate bugs, 145 mechanical and 15 by a model that had not seen the check. The survivors are sorted under "Uncaught bugs"
- X3 known bugs: passed. The check reports both real bugs in the old versions and neither in the repaired version
- X4 imitation: 11 file operations on an Android 16 emulator against the imitated phone: 7 the same, 4 different. The one that matters is that creating an existing folder fails on Android and succeeds in the imitation. With that corrected, one phone type still held from two starts. The iPhone was not tested
- X5 TLA+: TLC finished two failures in about a second and found that a first download can be thrown away. The existing check also reports it at two failures, but does not finish, and its record mentions only "not completed". The model could not see a bug in the code below its level, my first models were wrong themselves, and nothing compared the model with the code. Useful addition, not a replacement
- X6 skill text: one run per model and text on four cases, graded blind by both models. GPT's grades: 21 and 22 of 22 with the new text, 16 and 20 with the current. Claude's grades: 21 and 22 with the new, 21 and 20 with the current. A small gain, mostly consistent labels. With either text GPT missed a misleading check name
- X7 model checker: the search has defined states and transitions, tries every choice and recognises repeats, except for the shortcut. It finishes at one failure and not at two. It works like a bounded model checker, but its engine is home-made and was never validated. Recommended label: Exhaustive within bounds, one failure

## Limits
- X6 is four runs, and graders could notice the label words
- The final text is shorter than the tested text and was not run again
- No iPhone, and no failure was forced inside Android's own move operation

## Uncaught bugs
- Independent bugs: 14 were inside the stated promises, 1 outside. 13 were noticed: 12 with a clear report and 1 only because the check crashed. 1 was a real miss: checking one file per size, because no example damages the second of two equally long files. One extra example catches it
- Mechanical bugs: 18 of the 24 suspect storage bugs stayed uncaught with one failure, some in runs that did not finish. Many remove one of two safeguards. The other survivors concern messages, download states and timing. They were read, not each proven harmless

## A real bug that the check had not reported
- The generated check has a "read errors" suite. Its record says only "not completed". Run for 60 seconds, that unfinished suite reports lost data: one failed read makes the app treat an existing folder as missing and delete the stored package
- GPT 6.3 Astra and Opus 5.6 found it separately; I reproduced it
- This is the strongest reason for the rule that an unfinished run must report every violation it found

## Review of the proposed text
- V1: GPT 6.3 Astra: approve with small corrections. Taken: the wording of Proved and of the fallback label. Not taken: two cuts of sentences that do no harm
- V2: Opus 5.6: sound after three edits, all taken: shortcuts may skip cases, the generated skill's name follows the rule, no wording that invites a fifth label

- V3: the three skill files equal the reviewed text; quick_check passed: validator and 267 related tests, not the full suite
- The fix for the lost data, tried on a copy, finished and holds with one failure on all six phone types, for interruptions and for read errors

- V4: official release run by the owner on commit a109102: 2105 ran, 2090 passed, 15 skipped, 0 failed; validator passed. Browser, visual and host checks were not run
