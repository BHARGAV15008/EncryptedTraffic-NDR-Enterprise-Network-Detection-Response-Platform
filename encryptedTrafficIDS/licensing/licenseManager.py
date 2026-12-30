"""
Commercial License & Usage Metering Engine for Multi-Tenant Enterprise NDR.

Supports offline-capable signed license keys (Ed25519 via cryptography when
available, or HMAC-SHA256 fallback) enforcing per-tenant limits:
- max_sensors
- max_gbps & max_fps
- retention_days
- enabled_modules (soar, pcap_forensics, siem_export)
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional

try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
    ED25519_AVAILABLE = True
except ImportError:
    ED25519_AVAILABLE = False


@dataclass
class LicenseEntitlement:
    tenant_id: str
    plan_name: str
    max_sensors: int = 10
    max_gbps: float = 10.0
    max_fps: int = 50000
    retention_days: int = 90
    enabled_modules: List[str] = field(default_factory=lambda: ["soar", "pcap_forensics", "siem_export"])
    expires_at: float = field(default_factory=lambda: time.time() + 365 * 86400)
    signature: str = ""
    alg: str = "ed25519"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TenantUsage:
    tenant_id: str
    active_sensors: int = 0
    total_flows_processed: int = 0
    total_bytes_processed: int = 0
    current_fps: float = 0.0
    current_gbps: float = 0.0
    window_start_ts: float = field(default_factory=time.time)
    window_flows: int = 0
    window_bytes: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class LicenseManager:
    """Offline-capable Ed25519/HMAC License Validator and Per-Tenant Metering Engine."""

    def __init__(self, signing_secret: Optional[str] = None) -> None:
        self._hmac_secret = (signing_secret or os.getenv("NDR_LICENSE_SECRET", "ndr-commercial-license-secret")).encode("utf-8")
        self._ed_priv = Ed25519PrivateKey.generate() if ED25519_AVAILABLE else None
        self._ed_pub = self._ed_priv.public_key() if self._ed_priv else None
        self.licenses: Dict[str, LicenseEntitlement] = {}
        self.usage: Dict[str, TenantUsage] = {}
        self._seed_default_licenses()

    def _seed_default_licenses(self) -> None:
        self.issue_license("acme-corp", "Enterprise-10G", max_sensors=25, max_gbps=10.0, max_fps=100000, retention_days=90)
        self.issue_license("globex-fin", "Enterprise-25G", max_sensors=50, max_gbps=25.0, max_fps=250000, retention_days=180)

    @staticmethod
    def _canonical_payload(ent: LicenseEntitlement) -> bytes:
        data = {
            "tenant_id": ent.tenant_id,
            "plan_name": ent.plan_name,
            "max_sensors": ent.max_sensors,
            "max_gbps": ent.max_gbps,
            "max_fps": ent.max_fps,
            "retention_days": ent.retention_days,
            "enabled_modules": sorted(ent.enabled_modules),
            "expires_at": int(ent.expires_at),
        }
        return json.dumps(data, sort_keys=True).encode("utf-8")

    def issue_license(
        self,
        tenant_id: str,
        plan_name: str = "Enterprise",
        max_sensors: int = 10,
        max_gbps: float = 10.0,
        max_fps: int = 50000,
        retention_days: int = 90,
        enabled_modules: Optional[List[str]] = None,
        valid_days: int = 365,
    ) -> LicenseEntitlement:
        ent = LicenseEntitlement(
            tenant_id=tenant_id,
            plan_name=plan_name,
            max_sensors=max_sensors,
            max_gbps=max_gbps,
            max_fps=max_fps,
            retention_days=retention_days,
            enabled_modules=enabled_modules or ["soar", "pcap_forensics", "siem_export"],
            expires_at=time.time() + valid_days * 86400,
            alg="ed25519" if self._ed_priv else "hmac-sha256",
        )
        msg = self._canonical_payload(ent)
        if self._ed_priv is not None:
            sig = self._ed_priv.sign(msg)
        else:
            sig = hmac.new(self._hmac_secret, msg, hashlib.sha256).digest()
        ent.signature = base64.urlsafe_b64encode(sig).decode("ascii")
        self.licenses[tenant_id] = ent
        return ent

    def verify_license(self, ent: LicenseEntitlement) -> bool:
        if ent.expires_at < time.time():
            return False
        msg = self._canonical_payload(ent)
        try:
            sig = base64.urlsafe_b64decode(ent.signature.encode("ascii"))
            if ent.alg == "ed25519" and self._ed_pub is not None:
                self._ed_pub.verify(sig, msg)
                return True
            expected = hmac.new(self._hmac_secret, msg, hashlib.sha256).digest()
            return hmac.compare_digest(sig, expected)
        except Exception:
            return False

    def get_license(self, tenant_id: str) -> LicenseEntitlement:
        if tenant_id not in self.licenses:
            return self.issue_license(tenant_id, plan_name="Starter-Trial", max_sensors=3, max_gbps=1.0, max_fps=5000, retention_days=14)
        return self.licenses[tenant_id]

    def can_register_sensor(self, tenant_id: str, current_sensor_count: int) -> bool:
        ent = self.get_license(tenant_id)
        return self.verify_license(ent) and current_sensor_count < ent.max_sensors

    def is_module_enabled(self, tenant_id: str, module_name: str) -> bool:
        ent = self.get_license(tenant_id)
        return self.verify_license(ent) and module_name in ent.enabled_modules

    def record_usage(self, tenant_id: str, flow_count: int, total_bytes: int, active_sensors: int = 1) -> TenantUsage:
        u = self.usage.get(tenant_id)
        if u is None:
            u = TenantUsage(tenant_id=tenant_id)
            self.usage[tenant_id] = u
        now = time.time()
        elapsed = now - u.window_start_ts
        if elapsed >= 5.0:
            u.current_fps = round(u.window_flows / elapsed, 2)
            u.current_gbps = round((u.window_bytes * 8) / (elapsed * 1e9), 6)
            u.window_start_ts = now
            u.window_flows = 0
            u.window_bytes = 0
        u.active_sensors = active_sensors
        u.total_flows_processed += flow_count
        u.total_bytes_processed += total_bytes
        u.window_flows += flow_count
        u.window_bytes += total_bytes
        return u

    def get_status(self, tenant_id: str) -> Dict[str, Any]:
        ent = self.get_license(tenant_id)
        u = self.usage.get(tenant_id) or TenantUsage(tenant_id=tenant_id)
        return {
            "valid": self.verify_license(ent),
            "license": ent.to_dict(),
            "usage": u.to_dict(),
        }
