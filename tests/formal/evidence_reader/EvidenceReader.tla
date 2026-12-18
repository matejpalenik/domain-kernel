----------------------------- MODULE EvidenceReader -----------------------------
EXTENDS Integers, FiniteSets

CONSTANT AtomicBudget, FinalGuard, NewNamespace
Readers == {1, 2}
Captures == {1, 2}

VARIABLES target, cost, phase, owner, token, active, charged, used, issued, pending,
          late, stale, sealed, recovered, fresh

vars == <<target, cost, phase, owner, token, active, charged, used, issued, pending,
          late, stale, sealed, recovered, fresh>>

Init ==
    /\ target \in [Readers -> Captures]
    /\ cost \in [Captures -> 1..2]
    /\ phase = [r \in Readers |-> "idle"]
    /\ owner = 1 /\ token = 1 /\ active = TRUE
    /\ charged = 0 /\ used = 0 /\ issued = {} /\ pending = {}
    /\ late = FALSE /\ stale = FALSE /\ sealed = {} /\ recovered = FALSE /\ fresh = {}

\* One original invocation, with two competing calls. Spend a read before loading.
Admit(r) ==
    /\ phase[r] = "idle" /\ active /\ owner = 1 /\ used < 2
    /\ phase' = [phase EXCEPT ![r] = "loading"]
    /\ pending' = pending \cup {r}
    /\ UNCHANGED <<target,cost,owner,token,active,charged,used,issued,
                   late,stale,sealed,recovered,fresh>>

Fits(r) == used + cost[target[r]] <= 2 /\ Cardinality(issued \cup {target[r]}) <= 1

Prepare(r) ==
    /\ phase[r] = "loading" /\ active /\ owner = 1 /\ Fits(r)
    /\ phase' = [phase EXCEPT ![r] = "ready"]
    /\ UNCHANGED <<target,cost,owner,token,active,charged,used,issued,pending,
                   late,stale,sealed,recovered,fresh>>

\* Model final authority observation and the non-suspending local accounting step.
Publish(r) ==
    /\ phase[r] = "ready"
    /\ (~AtomicBudget \/ Fits(r))
    /\ (~FinalGuard \/ (active /\ owner = 1))
    /\ phase' = [phase EXCEPT ![r] = IF token = 2 THEN "renewed" ELSE "published"]
    /\ used' = used + cost[target[r]]
    /\ charged' = charged + (IF target[r] \in issued THEN 0 ELSE 1)
    /\ issued' = issued \cup {target[r]}
    /\ pending' = pending \ {r}
    /\ late' = (late \/ ~active)
    /\ stale' = (stale \/ owner # 1)
    /\ UNCHANGED <<target,cost,owner,token,active,sealed,recovered,fresh>>

Abort(r) ==
    /\ r \in pending
    /\ phase' = [phase EXCEPT ![r] = "aborted"]
    /\ pending' = pending \ {r}
    /\ UNCHANGED <<target,cost,owner,token,active,charged,used,issued,
                   late,stale,sealed,recovered,fresh>>

Renew ==
    /\ active /\ owner = 1 /\ token = 1 /\ token' = 2
    /\ UNCHANGED <<target,cost,phase,owner,active,charged,used,issued,pending,
                   late,stale,sealed,recovered,fresh>>

Takeover ==
    /\ active /\ owner = 1 /\ owner' = 2 /\ token' = 3
    /\ UNCHANGED <<target,cost,phase,active,charged,used,issued,pending,
                   late,stale,sealed,recovered,fresh>>

Seal ==
    /\ active /\ owner = 1 /\ issued # {} /\ sealed = {}
    /\ sealed' = {<<1,c>> : c \in issued}
    /\ UNCHANGED <<target,cost,phase,owner,token,active,charged,used,issued,
                   pending,late,stale,recovered,fresh>>

Close ==
    /\ active /\ active' = FALSE
    /\ UNCHANGED <<target,cost,phase,owner,token,charged,used,issued,pending,
                   late,stale,sealed,recovered,fresh>>

\* Recovery has independent authority for the original closure. No live token is imported.
Recover ==
    /\ ~active /\ pending = {} /\ sealed # {} /\ ~recovered /\ recovered' = TRUE
    /\ UNCHANGED <<target,cost,phase,owner,token,active,charged,used,issued,
                   pending,late,stale,sealed,fresh>>

Fresh ==
    /\ ~active /\ pending = {} /\ fresh = {}
    /\ fresh' = {<<(IF NewNamespace THEN 2 ELSE 1),c>> : c \in Captures}
    /\ UNCHANGED <<target,cost,phase,owner,token,active,charged,used,issued,
                   pending,late,stale,sealed,recovered>>

Next == (\E r \in Readers : Admit(r) \/ Prepare(r) \/ Publish(r) \/ Abort(r))
        \/ Renew \/ Takeover \/ Close \/ Seal \/ Recover \/ Fresh
Spec == Init /\ [][Next]_vars

WithinAllowance == used <= 2 /\ charged <= 1 /\ Cardinality(pending) <= 2
NoLateIssue == ~late
CurrentOwner == ~stale
UniqueCharge == charged = Cardinality(issued)
Reservations == pending = {r \in Readers : phase[r] \in {"loading","ready"}}
HistoricOnly == recovered => (~active /\ sealed # {} /\ sealed \subseteq {<<1,c>> : c \in issued})
SeparateNamespace == fresh # {} => (fresh \cap {<<1,c>> : c \in issued} = {} /\ ~active)

\* Deliberate non-vacuity violations used by check.sh.
NoOverlap == Cardinality(pending) < 2
NoFullUse == used < 2
NoRenewedIssue == \A r \in Readers : phase[r] # "renewed"
NoInterruptedRead == ~(~active /\ pending # {})
NoTakeoverInFlight == ~(owner = 2 /\ pending # {})
NoRecovery == ~(fresh # {} /\ recovered)
=============================================================================
