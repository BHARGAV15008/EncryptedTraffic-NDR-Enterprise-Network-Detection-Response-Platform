"""
MITRE ATT&CK Mapping & Explainability Summary Engine for Enterprise NDR.

Maps ML model classifications and behavioral east-west detectors to MITRE ATT&CK
Tactics and Techniques with confidence scores and SHAP/Attention feature attribution.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class MitreTechnique:
    technique_id: str
    technique_name: str
    tactic_id: str
    tactic_name: str
    description: str


MITRE_CATALOG: Dict[str, MitreTechnique] = {
    "T1071": MitreTechnique(
        technique_id="T1071",
        technique_name="Application Layer Protocol",
        tactic_id="TA0011",
        tactic_name="Command and Control",
        description="Adversary communicates using OSI application layer protocols (HTTPS/TLS/DNS) to blend with normal traffic.",
    ),
    "T1071.001": MitreTechnique(
        technique_id="T1071.001",
        technique_name="Application Layer Protocol: Web Protocols",
        tactic_id="TA0011",
        tactic_name="Command and Control",
        description="Encrypted HTTPS/TLS C2 channel exhibiting periodic beaconing or anomalous JA3/JA4 fingerprints.",
    ),
    "T1071.004": MitreTechnique(
        technique_id="T1071.004",
        technique_name="Application Layer Protocol: DNS",
        tactic_id="TA0011",
        tactic_name="Command and Control",
        description="High-entropy DNS queries or oversized labels indicative of DNS tunneling / C2.",
    ),
    "T1573": MitreTechnique(
        technique_id="T1573",
        technique_name="Encrypted Channel",
        tactic_id="TA0011",
        tactic_name="Command and Control",
        description="Asymmetric or custom encrypted C2 channel detected via TLS handshake entropy.",
    ),
    "T1041": MitreTechnique(
        technique_id="T1041",
        technique_name="Exfiltration Over C2 Channel",
        tactic_id="TA0010",
        tactic_name="Exfiltration",
        description="Large outbound data transfer over an established encrypted C2 session.",
    ),
    "T1048": MitreTechnique(
        technique_id="T1048",
        technique_name="Exfiltration Over Alternative Protocol",
        tactic_id="TA0010",
        tactic_name="Exfiltration",
        description="Asymmetric outbound data burst over non-standard ports or tunneling protocols.",
    ),
    "T1021": MitreTechnique(
        technique_id="T1021",
        technique_name="Remote Services",
        tactic_id="TA0008",
        tactic_name="Lateral Movement",
        description="East-west pivoting across internal hosts via SMB (445), RDP (3389), SSH (22), or WinRM (5985/5986).",
    ),
    "T1046": MitreTechnique(
        technique_id="T1046",
        technique_name="Network Service Discovery",
        tactic_id="TA0007",
        tactic_name="Discovery",
        description="Internal port/host scanning or probing across multiple subnets.",
    ),
    "T1498": MitreTechnique(
        technique_id="T1498",
        technique_name="Network Denial of Service",
        tactic_id="TA0040",
        tactic_name="Impact",
        description="High-rate volumetric or protocol-exhaustion flood degrading network availability.",
    ),
    "T1078": MitreTechnique(
        technique_id="T1078",
        technique_name="Valid Accounts",
        tactic_id="TA0001",
        tactic_name="Initial Access",
        description="Suspicious remote authentication or privilege escalation pattern.",
    ),
    "T1572": MitreTechnique(
        technique_id="T1572",
        technique_name="Protocol Tunneling",
        tactic_id="TA0011",
        tactic_name="Command and Control",
        description="Encapsulation of secondary protocols inside TLS, SSH, or DNS tunnels.",
    ),
}

CLASS_TO_MITRE: Dict[str, List[str]] = {
    "c2_beaconing": ["T1071.001", "T1573"],
    "lateral_movement": ["T1021", "T1046"],
    "dns_tunneling": ["T1071.004", "T1572"],
    "data_exfiltration": ["T1041", "T1048"],
    "Exfiltration": ["T1041", "T1048"],
    "Botnet": ["T1071", "T1573"],
    "Malware": ["T1071.001", "T1573"],
    "APT": ["T1071", "T1041", "T1021"],
    "DoS": ["T1498"],
    "Probe": ["T1046"],
    "U2R": ["T1078"],
    "R2L": ["T1078", "T1021"],
    "Unknown": ["T1573"],
}


class MitreRegistry:
    """Registry for MITRE ATT&CK technique definitions and mappings."""

    @classmethod
    def get(cls, technique_id: str) -> Optional[MitreTechnique]:
        return MITRE_CATALOG.get(technique_id)

    @classmethod
    def list_techniques(cls) -> List[Dict[str, Any]]:
        return [asdict(t) for t in MITRE_CATALOG.values()]

    @classmethod
    def register_mapping(cls, threat_label: str, technique_ids: List[str]) -> None:
        CLASS_TO_MITRE[threat_label] = technique_ids


class MITREAttackMapper:
    """Maps detections to MITRE ATT&CK context + SHAP/Attention explainability."""

    def map_detection(
        self,
        threat_label: str,
        confidence: float,
        shap_features: Optional[Dict[str, float]] = None,
        attention_weights: Optional[List[float]] = None,
    ) -> Dict[str, Any]:
        technique_ids = CLASS_TO_MITRE.get(threat_label, [])
        techniques: List[Dict[str, Any]] = []
        for tid in technique_ids:
            tech = MitreRegistry.get(tid)
            if tech:
                techniques.append({
                    **asdict(tech),
                    "confidence": round(float(confidence), 4),
                })

        top_drivers: List[Dict[str, Any]] = []
        if shap_features:
            sorted_feats = sorted(shap_features.items(), key=lambda kv: abs(kv[1]), reverse=True)[:5]
            top_drivers = [{"feature": k, "attribution": round(float(v), 4)} for k, v in sorted_feats]

        attention_peak = None
        if attention_weights:
            max_idx = max(range(len(attention_weights)), key=lambda i: attention_weights[i])
            attention_peak = {"packet_index": max_idx, "weight": round(float(attention_weights[max_idx]), 4)}

        return {
            "threat_label": threat_label,
            "techniques": techniques,
            "tactics": sorted({t["tactic_name"] for t in techniques}),
            "explainability": {
                "top_shap_drivers": top_drivers,
                "attention_peak": attention_peak,
            },
        }
