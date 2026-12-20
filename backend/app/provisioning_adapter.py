"""Contract for a real VPN-panel provisioning adapter.

No concrete adapter is shipped: the VPN panel API, credentials, and safe retry
semantics must be confirmed before a worker is allowed to execute jobs.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ProvisioningRequest:
    job_id: str
    order_id: str
    member_id: str
    package_name: str
    package_price: int
    currency: str
    order_type: str


@dataclass(frozen=True)
class ProvisioningResult:
    external_account_id: str
    expires_at: str | None = None


class VPNProvisioningAdapter(Protocol):
    """Implement against a verified panel API; operation must be idempotent by job_id."""

    def provision(self, request: ProvisioningRequest) -> ProvisioningResult:
        """Create VPN account or return existing result for the same job_id."""
        ...

    def lookup(self, job_id: str) -> ProvisioningResult | None:
        """Reconcile ambiguous timeouts before retrying a create operation."""
        ...
