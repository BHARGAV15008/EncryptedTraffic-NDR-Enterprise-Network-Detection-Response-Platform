"""
Passive Identity Attribution & Asset Auto-Discovery Engine.

Passively correlates DHCP, DNS, Kerberos/LDAP, and Syslog/Okta/Wazuh feeds
to map raw IPs to Hostnames, OS types, Active Directory/Okta Usernames, and
Asset Roles (Domain Controller, NAT Gateway, CDN/Load Balancer, Backup Server, Workstation).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional


@dataclass
class AssetIdentity:
    ip: str
    hostname: str = ""
    username: str = ""
    os_type: str = "Unknown"
    role: str = "Workstation"  # Domain Controller | NAT Gateway | CDN/Load Balancer | Backup Server | Workstation
    source: str = "passive"
    updated_at: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class AssetIdentityEngine:
    """Maintains passive IP -> User + Hostname + Asset Role mappings."""

    def __init__(self) -> None:
        self._identities: Dict[str, AssetIdentity] = {}

    def ingest_event(self, event: Dict[str, Any]) -> AssetIdentity:
        """Ingest a DHCP, DNS, Kerberos, Okta, or Syslog identity record."""
        ip = str(event.get("ip", "")).strip()
        if not ip:
            raise ValueError("Identity event requires 'ip'")
        cur = self._identities.get(ip) or AssetIdentity(ip=ip)
        if event.get("hostname"):
            cur.hostname = str(event["hostname"])
        if event.get("username"):
            cur.username = str(event["username"])
        if event.get("os_type"):
            cur.os_type = str(event["os_type"])
        if event.get("role"):
            cur.role = str(event["role"])
        if event.get("source"):
            cur.source = str(event["source"])
        cur.updated_at = time.time()
        self._identities[ip] = cur
        return cur

    def infer_role_from_flow(self, flow: Dict[str, Any]) -> Optional[AssetIdentity]:
        """Auto-discover asset roles passively from observed protocol ports."""
        src_ip = flow.get("src_ip", "")
        dst_ip = flow.get("dst_ip", "")
        dst_port = int(flow.get("dst_port", 0) or 0)
        if dst_port in (88, 389, 636, 3268) and dst_ip:
            return self.ingest_event({"ip": dst_ip, "role": "Domain Controller", "source": "kerberos_ldap_passive"})
        if dst_port in (67, 68) and dst_ip:
            return self.ingest_event({"ip": dst_ip, "role": "DHCP/Gateway", "source": "dhcp_passive"})
        if src_ip and src_ip not in self._identities:
            self._identities[src_ip] = AssetIdentity(ip=src_ip, role="Workstation", source="flow_auto", updated_at=time.time())
        return self._identities.get(src_ip)

    def get_identity(self, ip: str) -> Optional[Dict[str, Any]]:
        ident = self._identities.get(ip)
        return ident.to_dict() if ident else None

    def list_identities(self) -> List[Dict[str, Any]]:
        return [i.to_dict() for i in self._identities.values()]
