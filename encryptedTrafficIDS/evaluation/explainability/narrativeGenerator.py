"""
100% On-Premises Agentic Incident Narrative & Explainability Generator.

Combines HybridCnnBiLstmAttention SHAP values, Multi-Head Attention weights,
JA4/X.509 TLS metadata, behavioral detections, and MITRE ATT&CK mappings into
deterministic, human-readable SOC Incident Narratives with zero cloud dependency.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict, field
from typing import Any, Dict, List, Optional


@dataclass
class IncidentNarrativeReport:
    ip: str
    subnet: str
    risk_score: float
    risk_level: str
    kill_chain_stage: str
    tactics: List[str]
    techniques: List[str]
    narrative: str
    data_exfiltration_summary: str
    recommended_action: str
    shap_drivers: List[Dict[str, Any]]
    attention_peak: Optional[Dict[str, Any]]
    suspicious_reasons: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def build_suspicious_reasons_breakdown(
    profile: Dict[str, Any],
    timeline: List[Dict[str, Any]],
    extra_context: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """
    Build a complete, human-readable breakdown of ALL suspicious reasons for a host,
    explaining WHY it is suspicious, HOW it works/was detected, and WHAT caused it.
    """
    ip = profile.get("ip", "0.0.0.0")
    extra = extra_context or {}
    reasons: List[Dict[str, Any]] = []
    seen_ids = set()

    def _add(item: Dict[str, Any]) -> None:
        rid = item["id"]
        if rid in seen_ids:
            return
        seen_ids.add(rid)
        reasons.append(item)

    # 1. Behavioral detector hits across timeline
    beh_groups: Dict[str, List[Dict[str, Any]]] = {}
    for ev in timeline:
        for hit in ev.get("behavioral_hits", []):
            dname = hit.get("detector_name", "behavioral_anomaly")
            beh_groups.setdefault(dname, []).append({"hit": hit, "ev": ev})

    for dname, items in beh_groups.items():
        latest_ev = items[0]["ev"]
        latest_hit = items[0]["hit"]
        dst_ip = latest_ev.get("dst_ip", "unknown")
        dst_port = latest_ev.get("dst_port", 0)
        proto = latest_ev.get("protocol", "TCP")
        conf = max(float(x["hit"].get("confidence", 0.0)) for x in items)
        sev = "critical" if conf >= 0.85 else "high" if conf >= 0.65 else "medium"
        peers = sorted({str(x["ev"].get("dst_ip")) for x in items})
        ports = sorted({int(x["ev"].get("dst_port") or 0) for x in items})

        if dname == "c2_beaconing":
            mdns_note = (
                " Note: UDP port 5353 to 224.0.0.251 is standard mDNS local service discovery (Avahi/Bonjour); "
                "if this is an authorized local device, mark Benign to suppress false positives."
                if int(dst_port or 0) == 5353 or str(dst_ip).startswith("224.") or str(dst_ip).startswith("ff02::")
                else ""
            )
            _add({
                "id": f"beh:{dname}",
                "title": "Periodic C2 Beaconing Pattern (c2_beaconing)",
                "category": "Behavioral",
                "severity": sev,
                "confidence": round(conf, 3),
                "why": (
                    f"Host {ip} is sending repeated, clockwork-regular {proto} connections to {', '.join(peers[:3])} "
                    f"on port(s) {', '.join(map(str, ports[:4]))}. Legitimate interactive user traffic is bursty and "
                    "irregular, whereas fixed-interval check-ins are a classic Command & Control (C2) heartbeat signature."
                ),
                "how": (
                    "The Behavioral C2 Beaconing Detector tracks inter-arrival times (IAT) and payload-size consistency "
                    "across consecutive flows per (src_ip, dst_ip, dst_port). Low timing jitter and uniform packet sizes "
                    "trigger MITRE ATT&CK T1071.001 (Application Layer Protocol) and T1573 (Encrypted Channel)."
                ),
                "what_caused": (
                    f"Triggered by {len(items)} correlated {proto} flow(s) from {ip} to {dst_ip}:{dst_port} "
                    f"(confidence {round(conf * 100, 1)}%, risk {latest_ev.get('instant_risk', 0)}/100)."
                    + mdns_note
                ),
                "mitre_techniques": ["T1071.001", "T1573"],
            })
        elif dname == "data_exfiltration":
            _add({
                "id": f"beh:{dname}",
                "title": "Asymmetric High-Volume Outbound Exfiltration",
                "category": "Behavioral",
                "severity": sev,
                "confidence": round(conf, 3),
                "why": (
                    f"Host {ip} transmitted disproportionately large outbound encrypted payloads compared to inbound "
                    "responses, indicating potential unauthorized data staging or bulk exfiltration."
                ),
                "how": (
                    "The Exfiltration Detector compares outbound-to-inbound byte ratios and sustained egress volume "
                    "per external destination, mapping high asymmetry to MITRE ATT&CK T1041 (Exfiltration Over C2) "
                    "and T1048 (Exfiltration Over Alternative Protocol)."
                ),
                "what_caused": (
                    f"Observed {len(items)} high-egress flow(s) toward {', '.join(peers[:3])} on port(s) "
                    f"{', '.join(map(str, ports[:4]))} (bytes_out={latest_ev.get('bytes_out', 0)}, "
                    f"bytes_in={latest_ev.get('bytes_in', 0)})."
                ),
                "mitre_techniques": ["T1041", "T1048"],
            })
        elif dname == "lateral_movement":
            _add({
                "id": f"beh:{dname}",
                "title": "East-West Lateral Movement / Admin Port Probing",
                "category": "Behavioral",
                "severity": sev,
                "confidence": round(conf, 3),
                "why": (
                    f"Host {ip} initiated internal east-west connections to administrative/remote-execution ports "
                    f"({', '.join(map(str, ports[:5]))}), which attackers use to pivot across internal servers."
                ),
                "how": (
                    "The Lateral Movement Detector monitors internal-to-internal connections targeting SMB (445), "
                    "RDP (3389), SSH (22), WinRM (5985/5986), and RPC (135) across multiple internal peers."
                ),
                "what_caused": (
                    f"Triggered by {len(items)} internal flow(s) from {ip} to {', '.join(peers[:4])} "
                    f"on port(s) {', '.join(map(str, ports[:5]))}."
                ),
                "mitre_techniques": ["T1021", "T1046"],
            })
        else:
            _add({
                "id": f"beh:{dname}",
                "title": f"Behavioral Anomaly: {dname}",
                "category": "Behavioral",
                "severity": sev,
                "confidence": round(conf, 3),
                "why": f"Host {ip} exhibited anomalous {dname} network behavior deviating from baseline traffic.",
                "how": f"Detected by the stateful {dname} correlation module across {len(items)} flow(s).",
                "what_caused": f"Correlated {proto} traffic to {dst_ip}:{dst_port} (confidence {round(conf * 100, 1)}%).",
                "mitre_techniques": [],
            })

    # 2. Flow-level ML / Stage 1-2 anomaly_reasons & threat_class
    seen_anom_text = set()
    for ev in timeline:
        ml_cls = ev.get("ml_class", "Normal")
        if ml_cls and ml_cls != "Normal" and f"ml:{ml_cls}" not in seen_ids:
            _add({
                "id": f"ml:{ml_cls}",
                "title": f"ML / Tiered Router Classification: {ml_cls}",
                "category": "ML/Anomaly",
                "severity": "high" if float(ev.get("instant_risk", 0)) >= 75 else "medium",
                "confidence": round(min(1.0, float(ev.get("instant_risk", 0)) / 100.0), 3),
                "why": (
                    f"The flow's packet-size distribution, timing cadence, and encrypted metadata matched the "
                    f"'{ml_cls}' threat profile rather than benign baseline traffic."
                ),
                "how": (
                    "Evaluated by the 2-Stage Tiered Inference Router (Stage 1 statistical/JA4 triage + Stage 2 "
                    "deep encrypted feature scoring with SHAP attribution)."
                ),
                "what_caused": (
                    f"Flow {ev.get('src_ip')} -> {ev.get('dst_ip')}:{ev.get('dst_port')} ({ev.get('protocol')}) "
                    f"scored {ev.get('instant_risk', 0)}/100."
                ),
                "mitre_techniques": [],
            })

        for reason_str in ev.get("anomaly_reasons") or []:
            if reason_str in seen_anom_text:
                continue
            seen_anom_text.add(reason_str)
            _add({
                "id": f"anom:{len(reasons)}",
                "title": f"Flow Anomaly Indicator: {reason_str}",
                "category": "ML/Anomaly",
                "severity": "medium",
                "confidence": round(min(1.0, float(ev.get("suspicious_score", ev.get("instant_risk", 50))) / 100.0), 3),
                "why": f"Stage 1/2 inspection flagged '{reason_str}', indicating structural or statistical deviation from normal flows.",
                "how": "Computed from packet size entropy, inter-arrival timing variance, port/protocol heuristics, and TLS metadata.",
                "what_caused": f"Observed on {ev.get('src_ip')} -> {ev.get('dst_ip')}:{ev.get('dst_port')} ({ev.get('protocol')}).",
                "mitre_techniques": [],
            })

        for ioc in ev.get("ioc_matches") or []:
            _add({
                "id": f"ioc:{ioc}",
                "title": f"Threat Intelligence IOC Match ({ioc})",
                "category": "Threat Intel",
                "severity": "critical",
                "confidence": 0.95,
                "why": "Communication matched a known malicious IP, domain/SNI, or JA4 TLS fingerprint in the Threat Intel feed.",
                "how": "Stage 1 wire-speed IOC lookup compared destination IP, SNI, and JA4 hash against local IOC sets.",
                "what_caused": f"Matched IOC '{ioc}' on flow to {ev.get('dst_ip')}:{ev.get('dst_port')}.",
                "mitre_techniques": ["T1071"],
            })

    # 3. Shadow AI / Unauthorized LLM Exfiltration
    for sai in extra.get("shadow_ai_events") or []:
        domain = sai.get("domain") or sai.get("provider") or "unknown-llm"
        _add({
            "id": f"shadow_ai:{domain}",
            "title": f"Shadow AI / Unauthorized LLM Streaming ({domain})",
            "category": "Shadow AI",
            "severity": "high",
            "confidence": float(sai.get("confidence", 0.78)),
            "why": (
                "Employees or scripts may be sending proprietary source code, credentials, or PII to an unapproved "
                "external Generative AI endpoint over encrypted HTTPS."
            ),
            "how": (
                "The Shadow AI Detector profiles encrypted TLS Server-Sent Event (SSE) token-streaming cadence "
                "(large outbound prompt followed by steady bursty inbound token chunks) without decrypting traffic."
            ),
            "what_caused": (
                f"Detected {sai.get('category', 'LLM Streaming')} to {domain} "
                f"(outbound={sai.get('bytes_out', 0)} B, SSE chunks={sai.get('sse_chunks', 0)}, "
                f"confidence={round(float(sai.get('confidence', 0.78)) * 100, 1)}%)."
            ),
            "mitre_techniques": ["T1567"],
        })

    # 4. PQC / HNDL Cryptographic Risk
    crypto_host = extra.get("crypto_host")
    if crypto_host:
        hndl = str(crypto_host.get("hndl_risk", "LOW")).upper()
        pqc_score = float(crypto_host.get("pqc_score", 100))
        if hndl in ("HIGH", "CRITICAL") or pqc_score < 70:
            _add({
                "id": f"pqc:{ip}",
                "title": f"Post-Quantum / HNDL Cryptographic Exposure ({hndl} Risk)",
                "category": "PQC/Crypto",
                "severity": "high" if hndl in ("HIGH", "CRITICAL") else "medium",
                "confidence": 0.9,
                "why": (
                    "Encrypted sessions without Post-Quantum key exchange (ML-KEM/Kyber) or using legacy TLS 1.0/1.1/1.2 "
                    "are vulnerable to Harvest-Now-Decrypt-Later (HNDL) attacks by quantum-capable adversaries."
                ),
                "how": (
                    "The PQC & Crypto Posture Auditor passively inspects TLS handshake versions, cipher suites, X.509 "
                    "metadata, and key-exchange groups (X25519MLKEM768 vs classical RSA/ECDHE)."
                ),
                "what_caused": (
                    f"Host {ip} scored {pqc_score}% PQC readiness with TLS {', '.join(crypto_host.get('tls_versions') or ['unknown'])}. "
                    f"Remediation: {crypto_host.get('remediation', 'Enable X25519MLKEM768 hybrid key exchange.')}"
                ),
                "mitre_techniques": [],
            })

    return reasons


class IncidentNarrativeGenerator:
    """Deterministic SOC Incident Narrative Generator (zero external LLM/cloud dependency)."""

    def generate(
        self,
        profile: Dict[str, Any],
        timeline: List[Dict[str, Any]],
        extra_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        ip = profile.get("ip", "0.0.0.0")
        subnet = profile.get("subnet", "unknown")
        risk_score = float(profile.get("risk_score", 0.0))
        risk_level = profile.get("risk_level", "low")
        flow_count = int(profile.get("flow_count", 0))
        alert_count = int(profile.get("alert_count", 0))
        tactics = list(profile.get("tactics", []))
        techniques = list(profile.get("techniques", []))
        peers = list(profile.get("peers", []))
        ja4_hashes = list(profile.get("ja4_hashes", []))
        suspicious_reasons = build_suspicious_reasons_breakdown(profile, timeline, extra_context)

        if not timeline:
            return IncidentNarrativeReport(
                ip=ip,
                subnet=subnet,
                risk_score=risk_score,
                risk_level=risk_level,
                kill_chain_stage="Baseline Monitoring",
                tactics=tactics,
                techniques=techniques,
                narrative=f"Host {ip} ({subnet}) has observed {flow_count} flows with no correlated security incidents.",
                data_exfiltration_summary="No abnormal outbound data transfer observed.",
                recommended_action="Continue passive monitoring.",
                shap_drivers=[],
                attention_peak=None,
                suspicious_reasons=suspicious_reasons,
            ).to_dict()

        latest = timeline[0]
        beh_names = sorted({h["detector_name"] for ev in timeline for h in ev.get("behavioral_hits", [])})
        tactics_str = ", ".join(tactics) if tactics else "Anomalous Network Behavior"
        tech_str = ", ".join(techniques) if techniques else "N/A"

        shap_drivers: List[Dict[str, Any]] = []
        attention_peak: Optional[Dict[str, Any]] = None
        for m in latest.get("mitre", []):
            exp = m.get("explainability", {})
            if exp.get("top_shap_drivers") and not shap_drivers:
                shap_drivers = exp["top_shap_drivers"]
            if exp.get("attention_peak") and not attention_peak:
                attention_peak = exp["attention_peak"]

        drivers_str = (
            ", ".join(f"{d['feature']} ({d['attribution']:+.2f})" for d in shap_drivers[:3])
            if shap_drivers
            else "TLS handshake entropy and inter-arrival timing invariance"
        )
        attn_str = (
            f" Multi-Head Attention peaked at packet index {attention_peak['packet_index']} "
            f"(weight={attention_peak['weight']})."
            if attention_peak
            else ""
        )

        # Determine kill-chain stage & exfiltration summary
        if "Exfiltration" in tactics or "data_exfiltration" in beh_names:
            stage = "Actions on Objectives (Exfiltration)"
            exfil_summary = "Asymmetric high-volume outbound encrypted transfer detected toward external peer(s)."
        elif "Lateral Movement" in tactics or "lateral_movement" in beh_names:
            stage = "Lateral Movement & Internal Pivoting"
            exfil_summary = "Internal east-west probing/sessions across sensitive admin ports (SMB/RDP/WinRM/SSH)."
        elif "Command and Control" in tactics or "c2_beaconing" in beh_names:
            stage = "Command & Control (C2)"
            exfil_summary = "Periodic encrypted C2 beaconing channel established; monitor for staged payload/data egress."
        else:
            stage = "Initial Discovery / Anomaly"
            exfil_summary = "No confirmed bulk exfiltration yet."

        ja4_note = f" Primary JA4 TLS fingerprint: {ja4_hashes[-1]}." if ja4_hashes else ""

        narrative = (
            f"Host {ip} (subnet {subnet}) escalated to {risk_level.upper()} risk ({risk_score}/100) "
            f"across {alert_count} correlated alerts in kill-chain stage '{stage}'. "
            f"Observed behaviors: {', '.join(beh_names) if beh_names else latest.get('ml_class', 'Encrypted Anomaly')}. "
            f"MITRE ATT&CK mapping: [{tactics_str}] (Techniques: {tech_str}). "
            f"Top SHAP/model drivers: {drivers_str}.{attn_str} "
            f"Communicated with {len(peers)} peer(s).{ja4_note}"
        )

        action = (
            "Immediate host quarantine (nftables/iptables + EDR containment) and download forensic PCAP slice."
            if risk_score >= 75.0
            else "Investigate host timeline, verify JA4/X.509 certificate metadata, and stage analyst approval."
        )

        return IncidentNarrativeReport(
            ip=ip,
            subnet=subnet,
            risk_score=risk_score,
            risk_level=risk_level,
            kill_chain_stage=stage,
            tactics=tactics,
            techniques=techniques,
            narrative=narrative,
            data_exfiltration_summary=exfil_summary,
            recommended_action=action,
            shap_drivers=shap_drivers,
            attention_peak=attention_peak,
            suspicious_reasons=suspicious_reasons,
        ).to_dict()
