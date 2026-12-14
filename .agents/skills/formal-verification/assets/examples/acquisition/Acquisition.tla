--------------------------- MODULE Acquisition ---------------------------
EXTENDS FiniteSets

CONSTANTS Workers, AtomicAcquire
VARIABLES owners, observedFree

vars == <<owners, observedFree>>

Init ==
    /\ owners = {}
    /\ observedFree = {}

AtomicClaim(worker) ==
    /\ owners = {}
    /\ owners' = {worker}
    /\ UNCHANGED observedFree

ObserveFree(worker) ==
    /\ owners = {}
    /\ worker \notin observedFree
    /\ observedFree' = observedFree \cup {worker}
    /\ UNCHANGED owners

ClaimObserved(worker) ==
    /\ worker \in observedFree
    /\ owners' = owners \cup {worker}
    /\ observedFree' = observedFree \ {worker}

Next ==
    \E worker \in Workers :
        IF AtomicAcquire
        THEN AtomicClaim(worker)
        ELSE ObserveFree(worker) \/ ClaimObserved(worker)

Spec == Init /\ [][Next]_vars

TypeOK ==
    /\ owners \subseteq Workers
    /\ observedFree \subseteq Workers

ExclusiveOwnership == Cardinality(owners) <= 1
=============================================================================
