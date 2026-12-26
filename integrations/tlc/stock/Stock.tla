------------------------------ MODULE Stock ------------------------------
EXTENDS Integers, FiniteSets

CONSTANT Atomic
Buyers == {"A", "B"}
InitialStock == 1

VARIABLES stock, observed, status
vars == <<stock, observed, status>>

Init ==
  /\ stock = InitialStock
  /\ observed = [b \in Buyers |-> 0]
  /\ status = [b \in Buyers |-> "Ready"]

ReadStock(b) ==
  /\ status[b] = "Ready"
  /\ observed' = [observed EXCEPT ![b] = stock]
  /\ status' = [status EXCEPT ![b] = "Read"]
  /\ UNCHANGED stock

\* Only the atomic checkout rechecks current stock when it commits.
Checkout(b) ==
  /\ status[b] = "Read"
  /\ LET available == IF Atomic THEN stock ELSE observed[b]
      IN IF available > 0
          THEN
            /\ stock' = available - 1
            /\ status' = [status EXCEPT ![b] = "Confirmed"]
          ELSE
            /\ UNCHANGED stock
            /\ status' = [status EXCEPT ![b] = "Rejected"]
  /\ UNCHANGED observed

Terminal ==
  /\ \A b \in Buyers : status[b] \in {"Confirmed", "Rejected"}
  /\ UNCHANGED vars

Next ==
  \/ \E b \in Buyers : ReadStock(b)
  \/ \E b \in Buyers : Checkout(b)
  \/ Terminal

Spec == Init /\ [][Next]_vars

Sold == Cardinality({b \in Buyers : status[b] = "Confirmed"})
NoOverselling == Sold <= InitialStock
Conservation == stock + Sold = InitialStock
NonNegative == stock >= 0
=============================================================================
