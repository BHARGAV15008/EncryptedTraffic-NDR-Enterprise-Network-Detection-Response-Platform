"""
JA3 / JA3S / JA4 TLS Fingerprinting Module for Enterprise NDR.

Implements:
- JA3  (ClientHello MD5 fingerprint)
- JA3S (ServerHello MD5 fingerprint)
- JA4  (Next-gen TLS client fingerprint: proto + version + SNI + counts + ALPN + sorted SHA256_12)
- Raw TLS record parser (ClientHello / ServerHello) + dict-based metadata extraction
- GREASE value filtering per RFC 8701
"""

from __future__ import annotations

import hashlib
import logging
import struct
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)

# RFC 8701 GREASE values
GREASE_VALUES = frozenset({
    0x0A0A, 0x1A1A, 0x2A2A, 0x3A3A,
    0x4A4A, 0x5A5A, 0x6A6A, 0x7A7A,
    0x8A8A, 0x9A9A, 0xAAAA, 0xBABA,
    0xCACA, 0xDADA, 0xEAEA, 0xFAFA,
})

TLS_VERSION_MAP: Dict[int, str] = {
    0x0304: "13",  # TLS 1.3
    0x0303: "12",  # TLS 1.2
    0x0302: "11",  # TLS 1.1
    0x0301: "10",  # TLS 1.0
    0x0300: "s3",  # SSL 3.0
    0xFEFF: "d1",  # DTLS 1.0
    0xFEFD: "d2",  # DTLS 1.2
    0xFEFC: "d3",  # DTLS 1.3
}


@dataclass
class JAFingerprintResult:
    """Container for computed TLS fingerprints."""

    ja3: Optional[str] = None
    ja3_string: Optional[str] = None
    ja3s: Optional[str] = None
    ja3s_string: Optional[str] = None
    ja4: Optional[str] = None
    ja4_raw: Optional[str] = None
    sni: Optional[str] = None
    alpn: Optional[str] = None
    tls_version: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _filter_grease(values: Sequence[int]) -> List[int]:
    """Filter out RFC 8701 GREASE values."""
    return [v for v in values if v not in GREASE_VALUES]


def _sha256_12(text: str) -> str:
    """Return first 12 hex chars of SHA-256 hash, or 000000000000 if empty."""
    if not text:
        return "000000000000"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


class JAFingerprinter:
    """
    Production JA3 / JA3S / JA4 TLS fingerprinter.
    Supports both raw TLS handshake byte payloads and structured tls_info dicts.
    """

    def __init__(self, ignore_grease: bool = True) -> None:
        self.ignore_grease = ignore_grease
        self.logger = logging.getLogger(__name__)

    def compute_ja3(
        self,
        tls_version: int,
        ciphers: Sequence[int],
        extensions: Sequence[int],
        elliptic_curves: Sequence[int] = (),
        ec_point_formats: Sequence[int] = (),
    ) -> Tuple[str, str]:
        """Compute JA3 string and MD5 digest."""
        c_list = _filter_grease(ciphers) if self.ignore_grease else list(ciphers)
        e_list = _filter_grease(extensions) if self.ignore_grease else list(extensions)
        g_list = _filter_grease(elliptic_curves) if self.ignore_grease else list(elliptic_curves)
        p_list = list(ec_point_formats)

        ja3_str = ",".join([
            str(tls_version),
            "-".join(str(c) for c in c_list),
            "-".join(str(e) for e in e_list),
            "-".join(str(g) for g in g_list),
            "-".join(str(p) for p in p_list),
        ])
        ja3_hash = hashlib.md5(ja3_str.encode("utf-8")).hexdigest()
        return ja3_hash, ja3_str

    def compute_ja3s(
        self,
        tls_version: int,
        cipher: int,
        extensions: Sequence[int],
    ) -> Tuple[str, str]:
        """Compute JA3S string and MD5 digest for ServerHello."""
        e_list = _filter_grease(extensions) if self.ignore_grease else list(extensions)
        ja3s_str = ",".join([
            str(tls_version),
            str(cipher),
            "-".join(str(e) for e in e_list),
        ])
        ja3s_hash = hashlib.md5(ja3s_str.encode("utf-8")).hexdigest()
        return ja3s_hash, ja3s_str

    def compute_ja4(
        self,
        protocol: str,
        tls_version: int,
        sni: Optional[str],
        ciphers: Sequence[int],
        extensions: Sequence[int],
        alpn_list: Sequence[str] = (),
        signature_algorithms: Sequence[int] = (),
        supported_versions: Sequence[int] = (),
    ) -> Tuple[str, str]:
        """
        Compute JA4 fingerprint:
        <proto><ver><sni_flag><cipher_cnt><ext_cnt><alpn_2>_<cipher_sha12>_<ext_sig_sha12>
        """
        proto_char = "q" if protocol.upper() in ("QUIC", "UDP") else "t"

        # Prefer highest non-GREASE supported_versions extension if present
        effective_ver = tls_version
        if supported_versions:
            valid_vers = _filter_grease(supported_versions)
            if valid_vers:
                effective_ver = max(valid_vers)
        ver_str = TLS_VERSION_MAP.get(effective_ver, "00")

        sni_char = "d" if sni else "i"

        c_list = _filter_grease(ciphers) if self.ignore_grease else list(ciphers)
        # JA4 excludes SNI (0x0000) and ALPN (0x0010) from the extension hash, but counts all non-GREASE
        e_all = _filter_grease(extensions) if self.ignore_grease else list(extensions)
        e_hash_list = [e for e in e_all if e not in (0x0000, 0x0010)]

        cipher_cnt = f"{min(len(c_list), 99):02d}"
        ext_cnt = f"{min(len(e_all), 99):02d}"

        alpn_str = "00"
        if alpn_list and alpn_list[0]:
            first_alpn = alpn_list[0]
            alpn_str = f"{first_alpn[0]}{first_alpn[-1]}" if len(first_alpn) >= 2 else f"{first_alpn[0]}0"

        part_a = f"{proto_char}{ver_str}{sni_char}{cipher_cnt}{ext_cnt}{alpn_str}"

        sorted_ciphers = ",".join(f"{c:04x}" for c in sorted(c_list))
        part_b = _sha256_12(sorted_ciphers)

        sorted_exts = ",".join(f"{e:04x}" for e in sorted(e_hash_list))
        sig_algs = ",".join(f"{s:04x}" for s in signature_algorithms)
        ext_sig_raw = f"{sorted_exts}_{sig_algs}" if sig_algs else sorted_exts
        part_c = _sha256_12(ext_sig_raw)

        ja4 = f"{part_a}_{part_b}_{part_c}"
        ja4_raw = f"{part_a}_{sorted_ciphers}_{ext_sig_raw}"
        return ja4, ja4_raw

    def parse_tls_record(self, payload: bytes, protocol: str = "TCP") -> JAFingerprintResult:
        """
        Parse raw TLS record bytes (ClientHello type=1 or ServerHello type=2)
        and return JA3, JA3S, JA4 fingerprints.
        """
        result = JAFingerprintResult()
        if not payload or len(payload) < 9:
            return result

        try:
            content_type = payload[0]
            if content_type != 0x16:  # Handshake
                return result

            handshake_type = payload[5]
            if handshake_type == 0x01:  # ClientHello
                return self._parse_client_hello(payload[9:], protocol)
            if handshake_type == 0x02:  # ServerHello
                return self._parse_server_hello(payload[9:])
        except (IndexError, struct.error) as exc:
            self.logger.debug(f"TLS record parse skipped: {exc}")
        return result

    def _parse_client_hello(self, data: bytes, protocol: str) -> JAFingerprintResult:
        result = JAFingerprintResult()
        if len(data) < 38:
            return result

        offset = 0
        client_version = struct.unpack("!H", data[offset:offset + 2])[0]
        offset += 2 + 32  # version + random

        session_id_len = data[offset]
        offset += 1 + session_id_len

        if offset + 2 > len(data):
            return result
        cipher_len = struct.unpack("!H", data[offset:offset + 2])[0]
        offset += 2
        ciphers = list(struct.unpack(f"!{cipher_len // 2}H", data[offset:offset + cipher_len]))
        offset += cipher_len

        comp_len = data[offset]
        offset += 1 + comp_len

        extensions: List[int] = []
        curves: List[int] = []
        ec_formats: List[int] = []
        alpn_list: List[str] = []
        sig_algs: List[int] = []
        supported_versions: List[int] = []
        sni: Optional[str] = None

        if offset + 2 <= len(data):
            ext_total_len = struct.unpack("!H", data[offset:offset + 2])[0]
            offset += 2
            ext_end = min(offset + ext_total_len, len(data))

            while offset + 4 <= ext_end:
                ext_type, ext_len = struct.unpack("!HH", data[offset:offset + 4])
                offset += 4
                ext_data = data[offset:offset + ext_len]
                offset += ext_len
                extensions.append(ext_type)

                if ext_type == 0x0000 and len(ext_data) >= 5:  # SNI
                    name_len = struct.unpack("!H", ext_data[3:5])[0]
                    sni = ext_data[5:5 + name_len].decode("utf-8", errors="ignore")
                elif ext_type == 0x000A and len(ext_data) >= 2:  # supported_groups
                    g_len = struct.unpack("!H", ext_data[0:2])[0]
                    curves = list(struct.unpack(f"!{g_len // 2}H", ext_data[2:2 + g_len]))
                elif ext_type == 0x000B and len(ext_data) >= 1:  # ec_point_formats
                    p_len = ext_data[0]
                    ec_formats = list(ext_data[1:1 + p_len])
                elif ext_type == 0x0010 and len(ext_data) >= 2:  # ALPN
                    a_len = struct.unpack("!H", ext_data[0:2])[0]
                    a_off = 2
                    while a_off < min(2 + a_len, len(ext_data)):
                        proto_len = ext_data[a_off]
                        a_off += 1
                        alpn_list.append(ext_data[a_off:a_off + proto_len].decode("ascii", errors="ignore"))
                        a_off += proto_len
                elif ext_type == 0x000D and len(ext_data) >= 2:  # signature_algorithms
                    s_len = struct.unpack("!H", ext_data[0:2])[0]
                    sig_algs = list(struct.unpack(f"!{s_len // 2}H", ext_data[2:2 + s_len]))
                elif ext_type == 0x002B and len(ext_data) >= 1:  # supported_versions
                    v_len = ext_data[0]
                    supported_versions = list(struct.unpack(f"!{v_len // 2}H", ext_data[1:1 + v_len]))

        ja3, ja3_str = self.compute_ja3(client_version, ciphers, extensions, curves, ec_formats)
        ja4, ja4_raw = self.compute_ja4(
            protocol=protocol,
            tls_version=client_version,
            sni=sni,
            ciphers=ciphers,
            extensions=extensions,
            alpn_list=alpn_list,
            signature_algorithms=sig_algs,
            supported_versions=supported_versions,
        )

        result.ja3 = ja3
        result.ja3_string = ja3_str
        result.ja4 = ja4
        result.ja4_raw = ja4_raw
        result.sni = sni
        result.alpn = alpn_list[0] if alpn_list else None
        result.tls_version = TLS_VERSION_MAP.get(
            max(_filter_grease(supported_versions)) if supported_versions else client_version,
            hex(client_version),
        )
        return result

    def _parse_server_hello(self, data: bytes) -> JAFingerprintResult:
        result = JAFingerprintResult()
        if len(data) < 38:
            return result

        offset = 0
        server_version = struct.unpack("!H", data[offset:offset + 2])[0]
        offset += 2 + 32

        session_id_len = data[offset]
        offset += 1 + session_id_len

        if offset + 3 > len(data):
            return result
        cipher = struct.unpack("!H", data[offset:offset + 2])[0]
        offset += 3  # cipher + compression method

        extensions: List[int] = []
        if offset + 2 <= len(data):
            ext_total_len = struct.unpack("!H", data[offset:offset + 2])[0]
            offset += 2
            ext_end = min(offset + ext_total_len, len(data))
            while offset + 4 <= ext_end:
                ext_type, ext_len = struct.unpack("!HH", data[offset:offset + 4])
                offset += 4 + ext_len
                extensions.append(ext_type)

        ja3s, ja3s_str = self.compute_ja3s(server_version, cipher, extensions)
        result.ja3s = ja3s
        result.ja3s_string = ja3s_str
        result.tls_version = TLS_VERSION_MAP.get(server_version, hex(server_version))
        return result

    def extract_from_flow_dict(self, flow: Dict[str, Any]) -> JAFingerprintResult:
        """Compute fingerprints from a structured flow dict containing tls_info or raw payload."""
        tls_info = flow.get("tls_info") or {}
        if tls_info.get("raw_client_hello"):
            raw = tls_info["raw_client_hello"]
            if isinstance(raw, str):
                raw = bytes.fromhex(raw)
            return self.parse_tls_record(raw, flow.get("protocol", "TCP"))

        version = int(tls_info.get("tls_version_code", 0x0303))
        ciphers = [int(c) for c in tls_info.get("ciphers", [])]
        extensions = [int(e) for e in tls_info.get("extensions", [])]
        curves = [int(g) for g in tls_info.get("elliptic_curves", [])]
        ec_formats = [int(p) for p in tls_info.get("ec_point_formats", [])]
        sni = tls_info.get("sni")
        alpn = tls_info.get("alpn", [])
        if isinstance(alpn, str):
            alpn = [alpn]
        sig_algs = [int(s) for s in tls_info.get("signature_algorithms", [])]
        supported_versions = [int(v) for v in tls_info.get("supported_versions", [])]

        result = JAFingerprintResult(sni=sni, alpn=alpn[0] if alpn else None)
        if ciphers or extensions:
            result.ja3, result.ja3_string = self.compute_ja3(version, ciphers, extensions, curves, ec_formats)
            result.ja4, result.ja4_raw = self.compute_ja4(
                flow.get("protocol", "TCP"),
                version,
                sni,
                ciphers,
                extensions,
                alpn,
                sig_algs,
                supported_versions,
            )
        if tls_info.get("ja3"):
            result.ja3 = tls_info["ja3"]
        if tls_info.get("ja3s"):
            result.ja3s = tls_info["ja3s"]
        if tls_info.get("ja4"):
            result.ja4 = tls_info["ja4"]
        return result


class X509CertificateAnalyzer:
    """Scores X.509 certificate metadata for self-signed, short-lived, or DGA-CN anomalies."""

    @staticmethod
    def score_certificate(cert_info: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        if not cert_info:
            return {"anomaly_score": 0.0, "flags": []}

        score = 0.0
        flags: List[str] = []
        subject = str(cert_info.get("subject", "")).strip()
        issuer = str(cert_info.get("issuer", "")).strip()
        validity_days = float(cert_info.get("validity_days", 365) or 365)
        is_expired = bool(cert_info.get("expired", False))

        if subject and issuer and subject == issuer:
            score += 35.0
            flags.append("self_signed_certificate")
        if validity_days <= 7:
            score += 25.0
            flags.append("ultra_short_validity")
        if is_expired:
            score += 20.0
            flags.append("expired_certificate")
        if subject and len(subject) > 40:
            score += 15.0
            flags.append("suspicious_long_subject")

        return {"anomaly_score": min(100.0, score), "flags": flags}
