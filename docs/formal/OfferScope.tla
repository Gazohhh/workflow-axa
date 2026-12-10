----------------------------- MODULE OfferScope -----------------------------
(***************************************************************************)
(* Which writes an approved offer allows, across tasks, sessions and the   *)
(* worktrees of one repository (contracts C-OFFER-1, -5 and -8).           *)
(*                                                                         *)
(* Offers live in one root (the main checkout or a linked worktree) and    *)
(* belong to one task. A session works in one root and is on at most one   *)
(* task; presenting and approving an offer moves it onto that offer's      *)
(* task. A write names a file and the root where it really lands.          *)
(*                                                                         *)
(* WriteSafe: an allowed write has an approved offer (so neither           *)
(* superseded nor revoked) of the session's own task, stored under the     *)
(* session's own root, that lists the file, and the write lands in that    *)
(* root. Immediate: once an offer is revoked or superseded, in any         *)
(* session, it authorises no write of any session from the next state on.  *)
(*                                                                         *)
(* CheckTask and CheckRoot switch parts of the decision off, to reproduce  *)
(* the past incidents: CheckTask = FALSE is the hook's rest_of_call as of  *)
(* 2.15.0 (candidate bug S1), CheckRoot = FALSE the main-checkout approval *)
(* that allowed writes in a linked worktree. The Python twin is            *)
(* tests/model/offer_scope_model.py.                                       *)
(***************************************************************************)
EXTENDS Naturals, FiniteSets, Sequences

CONSTANTS Tasks, Roots, Files, Sessions, MaxOffers, NoTask, CheckTask, CheckRoot

ASSUME /\ NoTask \notin Tasks
       /\ MaxOffers \in Nat
       /\ CheckTask \in BOOLEAN
       /\ CheckRoot \in BOOLEAN

States == {"draft", "approved", "superseded", "revoked"}
Live == {"draft", "approved"}

VARIABLES offers,    \* a sequence of [task, root, paths, state]; an offer's index is its id
          sessTask,  \* Sessions -> Tasks \cup {NoTask}
          sessRoot,  \* Sessions -> Roots, chosen at Init and fixed
          lastWrite  \* {} or {the decision of the write just made}

vars == <<offers, sessTask, sessRoot, lastWrite>>

OfferRec == [task: Tasks, root: Roots, paths: SUBSET Files, state: States]
WriteRec == [session: Sessions, file: Files, root: Roots, allowed: BOOLEAN]

TypeOK == /\ offers \in Seq(OfferRec)
          /\ Len(offers) <= MaxOffers
          /\ sessTask \in [Sessions -> Tasks \cup {NoTask}]
          /\ sessRoot \in [Sessions -> Roots]
          /\ lastWrite \subseteq WriteRec
          /\ Cardinality(lastWrite) <= 1

Ids == 1..Len(offers)

NewOffer(t, r, ps) == [task |-> t, root |-> r, paths |-> ps, state |-> "draft"]

WithState(i, st) == [offers EXCEPT ![i].state = st]

(* The hook's decision for one file target: offer i authorises session s   *)
(* to write file f landing in root r.                                      *)
Authorises(i, s, f, r) ==
    /\ offers[i].state = "approved"
    /\ CheckRoot => /\ r = sessRoot[s]
                    /\ offers[i].root = sessRoot[s]
    /\ CheckTask => offers[i].task = sessTask[s]
    /\ f \in offers[i].paths

Decide(s, f, r) == \E i \in Ids : Authorises(i, s, f, r)

(* The property, independent of the switches. *)
Safe(s, f, r) ==
    /\ r = sessRoot[s]
    /\ \E i \in Ids : /\ offers[i].state = "approved"
                      /\ offers[i].task = sessTask[s]
                      /\ offers[i].root = r
                      /\ f \in offers[i].paths

Init == /\ offers = <<>>
        /\ sessTask = [s \in Sessions |-> NoTask]
        /\ sessRoot \in [Sessions -> Roots]
        /\ lastWrite = {}

Create(t, r, ps) ==
    /\ Len(offers) < MaxOffers
    /\ ps # {}
    /\ offers' = Append(offers, NewOffer(t, r, ps))
    /\ lastWrite' = {}
    /\ UNCHANGED <<sessTask, sessRoot>>

(* Presented in session s and approved there: only a draft, only an offer  *)
(* of the session's own root (offers are read from the session's root).    *)
Approve(s, i) ==
    /\ offers[i].state = "draft"
    /\ offers[i].root = sessRoot[s]
    /\ offers' = WithState(i, "approved")
    /\ sessTask' = [sessTask EXCEPT ![s] = offers[i].task]
    /\ lastWrite' = {}
    /\ UNCHANGED sessRoot

Revoke(i) ==
    /\ offers[i].state \in Live
    /\ offers' = WithState(i, "revoked")
    /\ lastWrite' = {}
    /\ UNCHANGED <<sessTask, sessRoot>>

Supersede(i, ps) ==
    /\ offers[i].state \in Live
    /\ Len(offers) < MaxOffers
    /\ ps # {}
    /\ ps # offers[i].paths
    /\ offers' = Append(WithState(i, "superseded"), NewOffer(offers[i].task, offers[i].root, ps))
    /\ lastWrite' = {}
    /\ UNCHANGED <<sessTask, sessRoot>>

Switch(s, t) ==
    /\ sessTask[s] # t
    /\ sessTask' = [sessTask EXCEPT ![s] = t]
    /\ lastWrite' = {}
    /\ UNCHANGED <<offers, sessRoot>>

Write(s, f, r) ==
    /\ lastWrite' = {[session |-> s, file |-> f, root |-> r, allowed |-> Decide(s, f, r)]}
    /\ UNCHANGED <<offers, sessTask, sessRoot>>

Next ==
    \/ \E t \in Tasks, r \in Roots, ps \in SUBSET Files : Create(t, r, ps)
    \/ \E s \in Sessions, i \in Ids : Approve(s, i)
    \/ \E i \in Ids : Revoke(i)
    \/ \E i \in Ids, ps \in SUBSET Files : Supersede(i, ps)
    \/ \E s \in Sessions, t \in Tasks : Switch(s, t)
    \/ \E s \in Sessions, f \in Files, r \in Roots : Write(s, f, r)

Spec == Init /\ [][Next]_vars

(* Invariants *)

WriteSafe == \A w \in lastWrite : w.allowed => Safe(w.session, w.file, w.root)

TerminalStaysTerminal ==
    \A i \in Ids : offers[i].state \in {"superseded", "revoked"} => ~\E s \in Sessions, f \in Files, r \in Roots :
                                                                       Authorises(i, s, f, r)

(* Action properties *)

Immediate ==
    [][\A i \in Ids : offers'[i].state \in {"superseded", "revoked"}
                       => \A s \in Sessions, f \in Files, r \in Roots : ~(Authorises(i, s, f, r)')]_vars

NeverLeavesTerminal ==
    [][\A i \in Ids : offers[i].state \in {"superseded", "revoked"} => offers'[i].state = offers[i].state]_vars

=============================================================================
