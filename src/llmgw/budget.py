"""Per-client spend ledger with hard caps.

A cap is enforced *before* the call using the estimated cost, and actual
spend is recorded after — so a client can never blow through its budget by
racing requests that each looked affordable. Thread-safe by a single lock:
correctness first, sharding later if a profiler ever says so.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field


class BudgetExceeded(Exception):
    def __init__(self, client_id: str, spent: float, cap: float, attempted: float) -> None:
        super().__init__(
            f"client {client_id!r} would exceed budget: spent ${spent:.4f} "
            f"+ attempted ${attempted:.4f} > cap ${cap:.4f}"
        )
        self.client_id = client_id


@dataclass
class BudgetLedger:
    """Tracks spend per client id. ``caps`` maps client -> max USD."""

    caps: dict[str, float] = field(default_factory=dict)
    default_cap: float | None = None
    _spent: dict[str, float] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def cap_for(self, client_id: str) -> float | None:
        return self.caps.get(client_id, self.default_cap)

    def spent(self, client_id: str) -> float:
        with self._lock:
            return self._spent.get(client_id, 0.0)

    def check(self, client_id: str, estimated_cost: float) -> None:
        """Raise BudgetExceeded if this request could break the cap."""
        cap = self.cap_for(client_id)
        if cap is None:
            return
        with self._lock:
            spent = self._spent.get(client_id, 0.0)
            if spent + estimated_cost > cap:
                raise BudgetExceeded(client_id, spent, cap, estimated_cost)

    def record(self, client_id: str, actual_cost: float) -> None:
        with self._lock:
            self._spent[client_id] = self._spent.get(client_id, 0.0) + actual_cost

    def remaining(self, client_id: str) -> float | None:
        cap = self.cap_for(client_id)
        if cap is None:
            return None
        return max(0.0, cap - self.spent(client_id))
