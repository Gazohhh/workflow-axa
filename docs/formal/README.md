# Formal models of the approval logic

What is here, and what was run.

| File | What it models | Checked by |
|---|---|---|
| [OfferScope.tla](OfferScope.tla), [OfferScope.cfg](OfferScope.cfg) | Offers × tasks × sessions × worktrees: which writes an approved offer allows | TLC, **not run here** (see below) |
| [../../tests/model/offer_scope_model.py](../../tests/model/offer_scope_model.py) | The same model as a bounded explicit-state checker in Python | `tests/test_offer_model.py` (OfferScope) |
| [../../tests/model/approval_model.py](../../tests/model/approval_model.py) | `fold` and `paused` of `hooks/approval.py` as transition tables | `tests/test_offer_model.py` |
| `STATES`, `TRANSITIONS` in [offers.py](../../skills/workflow/scripts/offers.py) | The offer lifecycle (C-OFFER-1) | `tests/test_offer_transitions.py` |

## OfferScope properties

- **WriteSafe** (invariant): an allowed write has an approved offer of the session's own task. The offer is stored under the session's own root, lists the file, and the write lands in that root. An approved offer is neither superseded nor revoked.
- **Immediate** (action property): once any session revokes or supersedes an offer, that offer authorises no write by any session, starting from the next state.
- **TerminalStaysTerminal** and **NeverLeavesTerminal**: superseded and revoked are final.

Two constants switch off parts of the write decision, so the model can reproduce past incidents:

| Setting | Reproduces | Expected TLC result |
|---|---|---|
| `CheckTask = TRUE`, `CheckRoot = TRUE` | the intended rule | no violation |
| `CheckTask = FALSE` | candidate bug S1: `rest_of_call` lets any task's approved offer authorise (2.15.0) | WriteSafe violated |
| `CheckRoot = FALSE` | an approval in the main checkout allowed writes in a linked worktree | WriteSafe violated |

## Running TLC

TLC was **not run** for this change. `tla2tools.jar` is not installed on the machine where this was written, and downloading it was out of scope. The Python twin checks the same properties on the same domains (two tasks, two roots, two files, two sessions), with two differences: it allows at most two offers instead of three, and it adds one folder scope (`src/`). It runs in the normal test suite.

With Java 11 or later and `tla2tools.jar` (from the TLA+ releases on GitHub), run this in this folder:

```
java -jar tla2tools.jar -config OfferScope.cfg OfferScope.tla
```

To check a variant, change `CheckTask` or `CheckRoot` in a copy of the `.cfg` and pass that copy with `-config`. Its run time with `MaxOffers = 3` has not been measured. Lower it to 2 for a smaller run.

## Python checkers

```
python -X utf8 -m unittest discover -s tests -p "test_offer_model.py"
python -X utf8 -m unittest discover -s tests -p "test_offer_transitions.py"
```

The pause and fold checkers merge sequences that reach the same state and observer. That makes the search exhaustive over every event sequence up to length 7, and it is fast. A plain enumeration up to length 4 confirms the merged search gives the same results. Each candidate bug found by comparing a model with the code has an `expectedFailure` test that names the bug and gives its minimal sequence.
