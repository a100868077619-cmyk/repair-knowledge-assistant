"""Experimental, fail-closed fleet-control primitives (S2 slice).

Implemented so far: the local SQLite event-store slice (contract C-10),
the policy engine with default-deny judgments and full-decision audit
(C-03), and the four-factor budget manager with a circuit breaker (C-01).
This is not a complete fleet controller; it must not be used to dispatch
real effects, write the trunk, or merge code.
"""
