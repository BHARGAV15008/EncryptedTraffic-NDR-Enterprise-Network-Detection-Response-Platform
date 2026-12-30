"""
Next-Level Cryptographic Posture, QUIC/ECH & Post-Quantum Cryptography (PQC) Auditor.

Capabilities:
- JA4 / JA4S / JA4H (HTTP) fingerprinting
- QUIC / HTTP3 & Encrypted Client Hello (ECH) behavioral sequence profiling (PSTS)
- Harvest-Now-Decrypt-Later (HNDL) exposure scoring (quantum-vulnerable KEX x egress bytes)
- NIST IR 8547 / CNSA 2.0 PQC Readiness inventory & per-host remediation guidance
"""

from __future__ import annotations

import hashlib
import logging
import statistics
import time
from collections import Counter
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional

from features.featureEngineering.ja_fingerprinter import JAFingerprinter, X509CertificateAnalyzer

logger = logging.getLogger(__name__)

PQC_HYBRID_GROUPS = frozenset({
    "X25519MLKEM768", "X25519Kyber768Draft00", "SecP256r1MLKEM768",
    "MLKEM768", "MLKEM1024", "ML-KEM-768", "ML-KEM-1024", "0x6399", "0x11ec",
})

WEAK_TLS_VERSIONS = frozenset({"10", "11", "s3", "TLSv1.0", "TLSv1.1", "SSLv3"})
QUANTUM_VULNERABLE_KEX = frozenset({"RSA", "ECDHE", "DHE", "ECDH"})
DEPRECATED_CIPHERS = frozenset({"RC4", "3DES", "DES", "MD5", "NULL", "EXPORT"})


@dataclass
class HostCryptoPosture:
    ip: str
    tls_versions: List[str] = field(default_factory=list)
    kex_algorithms: List[str] = field(default_factory=list)
    weak_tls_detected: bool = False
    deprecated_cipher_detected: bool = False
    pqc_compliant: bool = False
    quantum_vulnerable_kex: bool = False
    cert_anomalies: List[str] = field(default_factory=list)
    ech_observed: bool = False
    quic_observed: bool = False
    ja4h_hashes: List[str] = field(default_factory=list)
    encrypted_egress_bytes: int = 0
    hndl_risk_level: str = "low"  # low | medium | high | critical
    pqc_readiness_score: float = 60.0
    remediation: str = "Enable X25519MLKEM768 hybrid key exchange on TLS 1.3."
    last_seen: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class CryptoPostureAuditor:
    """
    Audits TLS/QUIC/ECH behavioral metadata, Harvest-Now-Decrypt-Later (HNDL)
    exposure, and Post-Quantum Cryptography compliance per host.
    """

    def __init__(self) -> None:
        self.ja_fp = JAFingerprinter()
        self.x509 = X509CertificateAnalyzer()
        self._hosts: Dict[str, HostCryptoPosture] = {}
        self._kex_counter: Counter = Counter()

    @staticmethod
    def compute_ja4h(method: str = "GET", version: str = "11", headers: Optional[List[str]] = None, cookie_count: int = 0) -> str:
        hdrs = headers or ["host", "user-agent", "accept"]
        m2 = (method[:2].lower()).ljust(2, "x")
        c_flag = "c" if cookie_count > 0 else "n"
        h_cnt = f"{min(len(hdrs), 99):02d}"
        hdr_hash = hashlib.sha256(",".join(h.lower() for h in hdrs).encode("utf-8")).hexdigest()[:12]
        return f"{m2}{version}{c_flag}{h_cnt}_{hdr_hash}"

    @staticmethod
    def analyze_quic_ech_sequence(flow: Dict[str, Any]) -> Dict[str, Any]:
        tls_info = flow.get("tls_info") or {}
        proto = str(flow.get("protocol", "TCP")).upper()
        dst_port = int(flow.get("dst_port", 0) or 0)
        is_quic = (proto == "UDP" and dst_port in (443, 8443)) or bool(tls_info.get("quic"))
        is_ech = bool(tls_info.get("ech") or tls_info.get("encrypted_client_hello"))

        pkts = flow.get("packets") or []
        sizes = [int(p.get("size", 0)) for p in pkts if p.get("size")]
        size_stdev = statistics.stdev(sizes) if len(sizes) > 1 else 0.0
        suspicious_ech_c2 = (is_quic or is_ech) and len(sizes) >= 4 and size_stdev < 12.0

        return {
            "is_quic": is_quic,
            "is_ech": is_ech,
            "packet_size_stdev": round(size_stdev, 2),
            "suspicious_ech_c2": suspicious_ech_c2,
        }

    def audit_flow(self, flow: Dict[str, Any]) -> Dict[str, Any]:
        src_ip = flow.get("src_ip", "0.0.0.0")
        tls_info = flow.get("tls_info") or {}
        now = float(flow.get("timestamp") or time.time())
        bytes_out = int(flow.get("bytes_out", 0) or 0)

        posture = self._hosts.get(src_ip) or HostCryptoPosture(ip=src_ip)
        posture.last_seen = now
        posture.encrypted_egress_bytes += bytes_out

        tls_ver = str(tls_info.get("tls_version", "")).strip()
        if tls_ver in ("13", "1.3"):
            tls_ver = "TLSv1.3"
        elif tls_ver in ("12", "1.2"):
            tls_ver = "TLSv1.2"
        if tls_ver and tls_ver not in posture.tls_versions:
            posture.tls_versions.append(tls_ver)
        if tls_ver in WEAK_TLS_VERSIONS:
            posture.weak_tls_detected = True

        cipher_name = str(tls_info.get("cipher_suite", "")).upper()
        if any(dc in cipher_name for dc in DEPRECATED_CIPHERS):
            posture.deprecated_cipher_detected = True

        kex = str(tls_info.get("key_exchange", "") or tls_info.get("kex_group", "")).strip()
        if kex:
            self._kex_counter[kex] += 1
            if kex not in posture.kex_algorithms:
                posture.kex_algorithms.append(kex)

        if any(pqc.lower() in kex.lower() for pqc in PQC_HYBRID_GROUPS):
            posture.pqc_compliant = True
        elif kex and any(qk.lower() in kex.lower() for qk in QUANTUM_VULNERABLE_KEX):
            posture.quantum_vulnerable_kex = True
        elif tls_ver in ("TLSv1.2",) or tls_ver in WEAK_TLS_VERSIONS:
            posture.quantum_vulnerable_kex = True

        cert_res = self.x509.score_certificate(tls_info.get("x509"))
        for flg in cert_res.get("flags", []):
            if flg not in posture.cert_anomalies:
                posture.cert_anomalies.append(flg)

        quic_ech = self.analyze_quic_ech_sequence(flow)
        if quic_ech["is_quic"]:
            posture.quic_observed = True
        if quic_ech["is_ech"]:
            posture.ech_observed = True

        if tls_info.get("http_method"):
            ja4h = self.compute_ja4h(tls_info.get("http_method", "GET"), "11", tls_info.get("http_headers"))
            if ja4h not in posture.ja4h_hashes:
                posture.ja4h_hashes = (posture.ja4h_hashes + [ja4h])[-10:]

        # Compute PQC Readiness Score (0-100)
        score = 60.0
        if posture.pqc_compliant:
            score += 40.0
        if posture.weak_tls_detected:
            score -= 30.0
        if posture.deprecated_cipher_detected:
            score -= 20.0
        if posture.quantum_vulnerable_kex and not posture.pqc_compliant:
            score -= 20.0
        if posture.cert_anomalies:
            score -= min(25.0, 10.0 * len(posture.cert_anomalies))
        posture.pqc_readiness_score = round(max(0.0, min(100.0, score)), 1)

        # Harvest-Now-Decrypt-Later (HNDL) Risk Level
        if posture.weak_tls_detected or (posture.quantum_vulnerable_kex and posture.encrypted_egress_bytes >= 1_000_000):
            posture.hndl_risk_level = "critical"
        elif posture.quantum_vulnerable_kex and not posture.pqc_compliant:
            posture.hndl_risk_level = "high"
        elif not posture.pqc_compliant:
            posture.hndl_risk_level = "medium"
        else:
            posture.hndl_risk_level = "low"

        # Specific Remediation Guidance
        if posture.pqc_compliant:
            posture.remediation = "Compliant: Hybrid ML-KEM/Kyber PQC active."
        elif posture.weak_tls_detected:
            posture.remediation = "Disable TLS 1.0/1.1 immediately; upgrade to TLS 1.3 + X25519MLKEM768."
        elif posture.cert_anomalies:
            posture.remediation = f"Rotate X.509 cert ({', '.join(posture.cert_anomalies)}) and enable ML-KEM."
        else:
            posture.remediation = "Enable X25519MLKEM768 hybrid key exchange (OpenSSL 3.5+ / BoringSSL)."

        self._hosts[src_ip] = posture
        return {
            "host_pqc_score": posture.pqc_readiness_score,
            "pqc_compliant": posture.pqc_compliant,
            "hndl_risk_level": posture.hndl_risk_level,
            "weak_tls": posture.weak_tls_detected,
            "cert_anomalies": posture.cert_anomalies,
            "quic_ech": quic_ech,
        }

    def get_posture_summary(self) -> Dict[str, Any]:
        hosts = sorted(self._hosts.values(), key=lambda h: h.pqc_readiness_score)
        total = len(hosts)
        pqc_ready = sum(1 for h in hosts if h.pqc_compliant)
        weak_tls = sum(1 for h in hosts if h.weak_tls_detected)
        quantum_vuln = sum(1 for h in hosts if h.quantum_vulnerable_kex and not h.pqc_compliant)
        hndl_critical = sum(1 for h in hosts if h.hndl_risk_level in ("high", "critical"))
        avg_score = round(sum(h.pqc_readiness_score for h in hosts) / max(total, 1), 1)
        nist_compliance_pct = round((pqc_ready / max(total, 1)) * 100.0, 1)
        return {
            "total_audited_hosts": total,
            "pqc_compliant_hosts": pqc_ready,
            "quantum_vulnerable_hosts": quantum_vuln,
            "weak_tls_hosts": weak_tls,
            "hndl_high_risk_hosts": hndl_critical,
            "nist_cnsa_compliance_pct": nist_compliance_pct,
            "avg_pqc_readiness_score": avg_score,
            "kex_distribution": dict(self._kex_counter.most_common(10)),
            "hosts": [h.to_dict() for h in hosts],
        }
