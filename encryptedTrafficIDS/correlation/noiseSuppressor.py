"""
Dynamic False-Positive Suppression & SOC Analyst Feedback Loop.

Suppresses known benign high-volume infrastructure (CDN edge nodes, OS update
servers, approved backup servers) and dynamically tunes per-asset anomaly
thresholds via SOC analyst feedback (Mark Benign / Confirm Threat) without
retraining .pth neural weights.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Set


DEFAULT_BENIGN_SNI_SUFFIXES = (
    ".windowsupdate.com",
    ".update.microsoft.com",
    ".ubuntu.com",
    ".cloudfront.net",
    ".akamaized.net",
    ".cloudflare.com",
    ".googleapis.com",
)


class NoiseSuppressor:
    """Suppresses benign infrastructure noise and learns from SOC analyst feedback."""

    def __init__(self) -> None:
        self.allowlisted_ips: Set[str] = set()
        self.confirmed_threat_ips: Set[str] = set()
        self.benign_roles: Set[str] = {"CDN/Load Balancer", "Backup Server"}
        self.threshold_offsets: Dict[str, float] = {}  # ip -> score offset (-20..+30)
        self.feedback_log: List[Dict[str, Any]] = []

    def submit_feedback(self, ip: str, verdict: str, analyst: str = "soc-analyst", note: str = "") -> Dict[str, Any]:
        """
        Analyst Feedback Loop:
        - 'benign': increases threshold offset (+20) and optionally allowlists IP
        - 'threat': lowers threshold offset (-15) and marks confirmed threat
        """
        v = verdict.strip().lower()
        if v == "benign":
            self.allowlisted_ips.add(ip)
            self.confirmed_threat_ips.discard(ip)
            self.threshold_offsets[ip] = min(35.0, self.threshold_offsets.get(ip, 0.0) + 20.0)
        elif v == "threat":
            self.confirmed_threat_ips.add(ip)
            self.allowlisted_ips.discard(ip)
            self.threshold_offsets[ip] = max(-25.0, self.threshold_offsets.get(ip, 0.0) - 15.0)
        else:
            raise ValueError("verdict must be 'benign' or 'threat'")

        entry = {
            "ip": ip,
            "verdict": v,
            "analyst": analyst,
            "note": note,
            "threshold_offset": self.threshold_offsets[ip],
            "timestamp": time.time(),
        }
        self.feedback_log.insert(0, entry)
        self.feedback_log = self.feedback_log[:200]
        return entry

    def evaluate_suppression(
        self,
        flow: Dict[str, Any],
        raw_risk_score: float,
        asset_role: Optional[str] = None,
    ) -> Dict[str, Any]:
        src_ip = flow.get("src_ip", "")
        dst_ip = flow.get("dst_ip", "")
        sni = str((flow.get("tls_info") or {}).get("sni") or "").lower()

        if src_ip in self.confirmed_threat_ips or dst_ip in self.confirmed_threat_ips:
            return {"suppressed": False, "adjusted_risk": min(100.0, raw_risk_score + 15.0), "reason": "analyst_confirmed_threat"}

        if dst_ip in self.allowlisted_ips or src_ip in self.allowlisted_ips:
            return {"suppressed": True, "adjusted_risk": max(0.0, raw_risk_score - 40.0), "reason": "analyst_allowlisted"}

        if sni and any(sni.endswith(sfx) for sfx in DEFAULT_BENIGN_SNI_SUFFIXES) and raw_risk_score < 85.0:
            return {"suppressed": True, "adjusted_risk": 10.0, "reason": f"benign_cdn_or_update:{sni}"}

        if asset_role in self.benign_roles and raw_risk_score < 85.0:
            return {"suppressed": True, "adjusted_risk": max(0.0, raw_risk_score - 30.0), "reason": f"benign_role:{asset_role}"}

        offset = self.threshold_offsets.get(src_ip, 0.0)
        adjusted = max(0.0, min(100.0, raw_risk_score - offset))
        return {"suppressed": offset > 0 and adjusted < 40.0, "adjusted_risk": round(adjusted, 2), "reason": "threshold_calibrated"}
