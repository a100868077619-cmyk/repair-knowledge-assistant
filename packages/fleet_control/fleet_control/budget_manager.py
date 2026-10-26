from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Mapping

from .policy_engine import POLICY_VERSION

BUDGET_FACTORS = ("tokens", "cost", "wall_ms", "attempts")
# Deterministic check order when several factors would overflow at once.
_EXHAUSTION_ORDER = ("tokens", "cost", "wall_ms")
MAX_ATTEMPTS = 10


class BudgetError(RuntimeError):
    """A fail-closed budget rejection (slice-local codes; see module doc).

    ``subcode`` names the exhausted factor for BUDGET_EXHAUSTED
    (tokens/cost/wall_ms/attempts), mirroring the §C-14 detail.subcode
    convention.
    """

    def __init__(self, code: str, message: str, *, subcode: str | None = None):
        super().__init__(message)
        self.code = code
        self.subcode = subcode


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(moment: datetime) -> str:
    return moment.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _validated_budget(budget: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a §C-01 Task.budget object (four factors, exact shape)."""
    if not isinstance(budget, Mapping) or set(budget) != {"max_tokens", "max_cost", "max_wall_ms", "max_attempts"}:
        raise BudgetError("BUDGET_INVALID", "budget must have exactly the four §C-01 factors")
    for field, minimum in (("max_tokens", 1), ("max_wall_ms", 1000), ("max_attempts", 1)):
        value = budget[field]
        if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
            raise BudgetError("BUDGET_INVALID", f"budget.{field} is below its minimum or has the wrong type")
    if budget["max_attempts"] > MAX_ATTEMPTS:
        raise BudgetError("BUDGET_INVALID", f"budget.max_attempts must be at most {MAX_ATTEMPTS}")
    money = budget["max_cost"]
    if not isinstance(money, Mapping) or set(money) != {"amount", "currency"}:
        raise BudgetError("BUDGET_INVALID", "budget.max_cost must be a {amount, currency} object")
    try:
        amount = Decimal(str(money["amount"]))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise BudgetError("BUDGET_INVALID", "budget.max_cost.amount must be a finite number") from exc
    if not amount.is_finite():
        raise BudgetError("BUDGET_INVALID", "budget.max_cost.amount must be a finite number")
    if not isinstance(money["currency"], str) or len(money["currency"]) < 3:
        raise BudgetError("BUDGET_INVALID", "budget.max_cost.currency must have at least three characters")
    return {
        "max_tokens": budget["max_tokens"],
        "max_cost_amount": amount,
        "currency": money["currency"],
        "max_wall_ms": budget["max_wall_ms"],
        "max_attempts": budget["max_attempts"],
    }


class BudgetManager:
    """Four-factor task budget with deduction and a circuit breaker.

    Factors are the frozen §C-01 Task.budget: max_tokens, max_cost
    (amount + currency), max_wall_ms, max_attempts (1..10). Charges are
    all-or-nothing: a charge that would overflow any factor deducts
    nothing and trips the breaker (roadmap §8: no unbounded retries for
    completion rate; §C-02 routes an exhausted task to failed). Once
    tripped, every spend request is rejected with BUDGET_TRIPPED until an
    authorized extension (PolicyEngine allow decision for budget.adjust,
    §2.2) installs a new budget; lead extensions are capped at ±20% per
    factor.

    Slice limitation: state lives in this instance only. The durable
    budget ledger belongs to the Task Controller / EventStore scope
    (S2-P1/P2); nothing here pretends to survive a restart, and no
    fallback or silent reset exists.
    """

    def __init__(
        self,
        budget: Mapping[str, Any],
        *,
        task_id: str,
        now_fn: Callable[[], datetime] | None = None,
    ) -> None:
        self.task_id = task_id
        self._now_fn = now_fn or _utc_now
        self._limits = _validated_budget(budget)
        self._used_tokens = 0
        self._used_cost = Decimal("0")
        self._used_wall_ms = 0
        self._used_attempts = 0
        self._tripped = False
        self._trip_reason: str | None = None
        self._ledger: list[dict[str, Any]] = []

    # ── reads ─────────────────────────────────────────────────────────────

    @property
    def tripped(self) -> bool:
        return self._tripped

    def status(self) -> dict[str, Any]:
        limits = self._limits
        at_limit = []
        if self._used_tokens >= limits["max_tokens"]:
            at_limit.append("tokens")
        if self._used_cost >= limits["max_cost_amount"]:
            at_limit.append("cost")
        if self._used_wall_ms >= limits["max_wall_ms"]:
            at_limit.append("wall_ms")
        if self._used_attempts >= limits["max_attempts"]:
            at_limit.append("attempts")
        return {
            "task_id": self.task_id,
            "tripped": self._tripped,
            "trip_reason": self._trip_reason,
            "at_limit": at_limit,
            "budget": {
                "max_tokens": limits["max_tokens"],
                "max_cost": {"amount": str(limits["max_cost_amount"]), "currency": limits["currency"]},
                "max_wall_ms": limits["max_wall_ms"],
                "max_attempts": limits["max_attempts"],
            },
            "used": {
                "tokens": self._used_tokens,
                "cost_amount": str(self._used_cost),
                "currency": limits["currency"],
                "wall_ms": self._used_wall_ms,
                "attempts": self._used_attempts,
            },
            "remaining": {
                "tokens": limits["max_tokens"] - self._used_tokens,
                "cost_amount": str(limits["max_cost_amount"] - self._used_cost),
                "wall_ms": limits["max_wall_ms"] - self._used_wall_ms,
                "attempts": limits["max_attempts"] - self._used_attempts,
            },
        }

    def ledger(self) -> list[dict[str, Any]]:
        """In-memory audit trail of charges, rejections, trips, extensions."""
        return list(self._ledger)

    # ── spending ──────────────────────────────────────────────────────────

    def begin_attempt(self, *, at: str | None = None) -> dict[str, Any]:
        """Consume one attempt slot (§C-01 max_attempts); fail-closed."""
        return self._spend("begin_attempt", at=at)

    def charge(
        self,
        *,
        tokens: int = 0,
        cost_amount: int | float | str = 0,
        wall_ms: int = 0,
        at: str | None = None,
    ) -> dict[str, Any]:
        """Deduct tokens/cost/wall_ms all-or-nothing; overflow trips."""
        if isinstance(tokens, bool) or not isinstance(tokens, int) or tokens < 0:
            raise BudgetError("BUDGET_INVALID", "tokens must be a non-negative integer")
        if isinstance(wall_ms, bool) or not isinstance(wall_ms, int) or wall_ms < 0:
            raise BudgetError("BUDGET_INVALID", "wall_ms must be a non-negative integer")
        try:
            cost = Decimal(str(cost_amount))
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise BudgetError("BUDGET_INVALID", "cost_amount must be a finite number") from exc
        if not cost.is_finite() or cost < 0:
            raise BudgetError("BUDGET_INVALID", "cost_amount must be a finite non-negative number")
        return self._spend("charge", tokens=tokens, cost=cost, wall_ms=wall_ms, at=at)

    def _spend(
        self,
        action: str,
        *,
        at: str | None = None,
        tokens: int = 0,
        cost: Decimal | None = None,
        wall_ms: int = 0,
    ) -> dict[str, Any]:
        moment = at or _iso(self._now_fn())
        cost = cost or Decimal("0")
        if self._tripped:
            self._record(moment, "reject", {"code": "BUDGET_TRIPPED", "reason": self._trip_reason})
            raise BudgetError("BUDGET_TRIPPED", f"Budget circuit is open for task {self.task_id}")

        overflows: list[tuple[str, str]] = []
        if action == "begin_attempt":
            if self._used_attempts + 1 > self._limits["max_attempts"]:
                overflows.append(("attempts", "ATTEMPTS"))
        else:
            if self._used_tokens + tokens > self._limits["max_tokens"]:
                overflows.append(("tokens", "TOKENS"))
            if self._used_cost + cost > self._limits["max_cost_amount"]:
                overflows.append(("cost", "COST"))
            if self._used_wall_ms + wall_ms > self._limits["max_wall_ms"]:
                overflows.append(("wall_ms", "WALL_MS"))
        if overflows:
            factor, subcode = overflows[0]
            self._trip(moment, f"{factor} exhausted")
            self._record(moment, "reject", {
                "code": "BUDGET_EXHAUSTED", "subcode": subcode, "action": action,
            })
            raise BudgetError(
                "BUDGET_EXHAUSTED",
                f"Budget factor {factor} is exhausted for task {self.task_id}",
                subcode=subcode,
            )

        if action == "begin_attempt":
            self._used_attempts += 1
            self._record(moment, "begin_attempt", {"attempts": self._used_attempts})
        elif tokens or cost or wall_ms:
            self._used_tokens += tokens
            self._used_cost += cost
            self._used_wall_ms += wall_ms
            self._record(moment, "charge", {
                "tokens": tokens, "cost_amount": str(cost), "wall_ms": wall_ms,
            })
        return self.status()

    def _trip(self, moment: str, reason: str) -> None:
        if not self._tripped:
            self._tripped = True
            self._trip_reason = reason
            self._record(moment, "trip", {"reason": reason})

    def _record(self, at: str, action: str, detail: Mapping[str, Any]) -> None:
        self._ledger.append({"at": at, "action": action, "detail": dict(detail)})

    # ── extension ─────────────────────────────────────────────────────────

    def extend(
        self,
        new_budget: Mapping[str, Any],
        *,
        authority: Mapping[str, Any],
        actor: str,
        at: str | None = None,
    ) -> dict[str, Any]:
        """Install a new budget, clearing the breaker, behind an audited
        PolicyEngine allow decision for budget.adjust (§2.2).

        The authority must be the engine's own decision object: an allow
        for (resource=budget, operation=adjust) under the supported policy
        version, issued to the extending actor. Lead authority is capped
        at ±20% per factor (§2.2 Squad 内 ±20%).
        """
        moment = at or _iso(self._now_fn())
        new_limits = _validated_budget(new_budget)
        self._require_authority(authority, actor)
        if new_limits["currency"] != self._limits["currency"]:
            self._record(moment, "reject", {"code": "BUDGET_INVALID", "reason": "currency change"})
            raise BudgetError("BUDGET_INVALID", "Currency changes are not an adjustment; open a new budget")
        self._check_lead_cap("max_tokens", Decimal(self._limits["max_tokens"]), Decimal(new_limits["max_tokens"]), authority, moment)
        self._check_lead_cap("max_cost", self._limits["max_cost_amount"], new_limits["max_cost_amount"], authority, moment)
        self._check_lead_cap("max_wall_ms", Decimal(self._limits["max_wall_ms"]), Decimal(new_limits["max_wall_ms"]), authority, moment)
        self._check_lead_cap("max_attempts", Decimal(self._limits["max_attempts"]), Decimal(new_limits["max_attempts"]), authority, moment)
        old = self._limits
        self._limits = new_limits
        self._tripped = False
        self._trip_reason = None
        self._record(moment, "extend", {
            "actor": actor,
            "from": {"max_tokens": old["max_tokens"], "max_cost_amount": str(old["max_cost_amount"]),
                     "max_wall_ms": old["max_wall_ms"], "max_attempts": old["max_attempts"]},
            "to": {"max_tokens": new_limits["max_tokens"], "max_cost_amount": str(new_limits["max_cost_amount"]),
                   "max_wall_ms": new_limits["max_wall_ms"], "max_attempts": new_limits["max_attempts"]},
        })
        return self.status()

    def _require_authority(self, authority: Mapping[str, Any], actor: str) -> None:
        def reject(reason: str) -> BudgetError:
            return BudgetError("BUDGET_AUTHORITY_REQUIRED", f"Budget extension rejected: {reason}")

        if not isinstance(authority, Mapping):
            raise reject("authority must be a PolicyEngine decision object")
        detail = authority.get("detail")
        if not isinstance(detail, Mapping):
            raise reject("authority decision carries no judgment detail")
        if authority.get("decision") != "allow" or authority.get("code") is not None:
            raise reject("authority is not an allow decision")
        if authority.get("policy_version") != POLICY_VERSION:
            raise reject("authority policy_version is not supported")
        if detail.get("resource") != "budget" or detail.get("operation") != "adjust":
            raise reject("authority is not a budget.adjust judgment")
        subject = detail.get("subject_resolved")
        if subject not in ("human", "breakglass", "lead"):
            raise reject(f"subject {subject!r} cannot adjust budgets (§2.2)")
        if subject != actor:
            raise reject("authority subject does not match the extending actor")

    def _check_lead_cap(
        self, factor: str, old: Decimal, new: Decimal, authority: Mapping[str, Any], moment: str
    ) -> None:
        if authority["detail"].get("subject_resolved") != "lead":
            return
        if abs(new - old) > old * Decimal("0.2"):
            self._record(moment, "reject", {
                "code": "BUDGET_AUTHORITY_REQUIRED",
                "reason": f"lead adjustment exceeds ±20% on {factor}",
            })
            raise BudgetError(
                "BUDGET_AUTHORITY_REQUIRED",
                f"Lead authority covers ±20% per factor; {factor} change exceeds the cap",
            )
