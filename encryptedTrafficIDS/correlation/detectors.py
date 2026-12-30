"""
Enterprise East-West Behavioral Threat Detectors.

Detects:
- C2 Beaconing (periodic IAT autocorrelation & low jitter CV)
- Lateral Movement (internal CIDR fan-out across SMB/RDP/WinRM/SSH)
- DNS Tunneling (high-entropy subdomains, oversized labels, TXT query ratio)
- Data Exfiltration (outbound byte bursts & upload/download asymmetry)
"""

from __future__ import annotations

import abc
import ipaddress
import math
import statistics
import time
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, asdict
from typing import Any, Deque, Dict, List, Optional, Tuple, Type


@dataclass
class BehavioralDetection:
    detector_name: str
    threat_label: str
    src_ip: str
    dst_ip: Optional[str]
    confidence: float
    severity: str
    evidence: Dict[str, Any]
    timestamp: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _shannon_entropy(text: str) -> float:
    if not text:
        return 0.0
    counts = Counter(text)
    length = len(text)
    return -sum((c / length) * math.log2(c / length) for c in counts.values())


class BaseBehavioralDetector(abc.ABC):
    name: str = "base"

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        self.config = config or {}

    @abc.abstractmethod
    def analyze(self, flow: Dict[str, Any]) -> Optional[BehavioralDetection]:
        raise NotImplementedError


class C2BeaconDetector(BaseBehavioralDetector):
    """Detects periodic C2 beaconing via Inter-Arrival Time (IAT) autocorrelation and jitter CV."""

    name = "c2_beaconing"

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(config)
        self.min_connections = int(self.config.get("min_connections", 6))
        self.autocorr_threshold = float(self.config.get("autocorr_threshold", 0.72))
        self.max_jitter_cv = float(self.config.get("max_jitter_cv", 0.25))
        self._pair_timestamps: Dict[Tuple[str, str, int], Deque[float]] = defaultdict(lambda: deque(maxlen=64))

    @staticmethod
    def _lag1_autocorr(series: List[float]) -> float:
        if len(series) < 4:
            return 0.0
        mean = sum(series) / len(series)
        num = sum((series[i] - mean) * (series[i + 1] - mean) for i in range(len(series) - 1))
        den = sum((x - mean) ** 2 for x in series)
        if den <= 1e-9:
            return 1.0  # Constant IAT = perfect periodicity
        return max(-1.0, min(1.0, num / den))

    def analyze(self, flow: Dict[str, Any]) -> Optional[BehavioralDetection]:
        meta = flow.get("metadata") or {}
        if meta.get("is_persistent_socket"):
            return None
        src_ip = flow.get("src_ip", "")
        dst_ip = flow.get("dst_ip", "")
        dst_port = int(flow.get("dst_port", 0))
        ts = float(flow.get("timestamp") or flow.get("start_time") or time.time())
        if not src_ip or not dst_ip or src_ip == dst_ip:
            return None

        key = (src_ip, dst_ip, dst_port)
        history = self._pair_timestamps[key]
        history.append(ts)
        if len(history) < self.min_connections:
            return None

        ordered = sorted(history)
        iats = [ordered[i + 1] - ordered[i] for i in range(len(ordered) - 1) if ordered[i + 1] > ordered[i]]
        if len(iats) < self.min_connections - 1:
            return None

        mean_iat = statistics.mean(iats)
        if mean_iat < 0.5:  # Ignore sub-second normal burst traffic
            return None
        stdev_iat = statistics.stdev(iats) if len(iats) > 1 else 0.0
        jitter_cv = stdev_iat / max(mean_iat, 1e-6)
        autocorr = self._lag1_autocorr(iats)

        if jitter_cv <= self.max_jitter_cv or autocorr >= self.autocorr_threshold:
            confidence = min(0.99, max(0.65, 1.0 - jitter_cv * 0.5 + max(0.0, autocorr) * 0.25))
            return BehavioralDetection(
                detector_name=self.name,
                threat_label="c2_beaconing",
                src_ip=src_ip,
                dst_ip=dst_ip,
                confidence=round(confidence, 4),
                severity="critical" if confidence >= 0.85 else "high",
                evidence={
                    "dst_port": dst_port,
                    "connection_count": len(history),
                    "mean_iat_sec": round(mean_iat, 3),
                    "jitter_cv": round(jitter_cv, 4),
                    "lag1_autocorrelation": round(autocorr, 4),
                },
                timestamp=ts,
            )
        return None


class LateralMovementDetector(BaseBehavioralDetector):
    """Detects east-west pivoting across internal CIDRs on remote admin/file-sharing ports."""

    name = "lateral_movement"

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(config)
        cidrs = self.config.get("internal_cidrs", ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"])
        self.networks = [ipaddress.ip_network(c) for c in cidrs]
        self.sensitive_ports = set(self.config.get("sensitive_ports", [22, 135, 139, 445, 3389, 5985, 5986]))
        self.unique_dst_threshold = int(self.config.get("unique_dst_threshold", 4))
        self.window_seconds = float(self.config.get("window_seconds", 300))
        self._host_targets: Dict[str, Deque[Tuple[float, str, int]]] = defaultdict(lambda: deque(maxlen=256))

    def _is_internal(self, ip_str: str) -> bool:
        try:
            ip_obj = ipaddress.ip_address(ip_str)
            return any(ip_obj in net for net in self.networks)
        except ValueError:
            return False

    def analyze(self, flow: Dict[str, Any]) -> Optional[BehavioralDetection]:
        src_ip = flow.get("src_ip", "")
        dst_ip = flow.get("dst_ip", "")
        dst_port = int(flow.get("dst_port", 0))
        ts = float(flow.get("timestamp") or flow.get("start_time") or time.time())

        if not (src_ip and dst_ip and dst_port in self.sensitive_ports):
            return None
        if not (self._is_internal(src_ip) and self._is_internal(dst_ip)) or src_ip == dst_ip:
            return None

        events = self._host_targets[src_ip]
        events.append((ts, dst_ip, dst_port))
        cutoff = ts - self.window_seconds
        recent = [(t, d, p) for (t, d, p) in events if t >= cutoff]
        unique_dsts = sorted({d for _, d, _ in recent})
        ports_used = sorted({p for _, _, p in recent})

        if len(unique_dsts) >= self.unique_dst_threshold:
            confidence = min(0.98, 0.70 + 0.05 * (len(unique_dsts) - self.unique_dst_threshold + 1))
            return BehavioralDetection(
                detector_name=self.name,
                threat_label="lateral_movement",
                src_ip=src_ip,
                dst_ip=dst_ip,
                confidence=round(confidence, 4),
                severity="critical" if len(unique_dsts) >= self.unique_dst_threshold + 3 else "high",
                evidence={
                    "unique_internal_targets": len(unique_dsts),
                    "target_ips": unique_dsts[:10],
                    "sensitive_ports": ports_used,
                    "window_seconds": self.window_seconds,
                },
                timestamp=ts,
            )
        return None


class DNSTunnelingDetector(BaseBehavioralDetector):
    """Detects DNS tunneling via subdomain Shannon entropy, label length, and TXT query ratio."""

    name = "dns_tunneling"

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(config)
        self.entropy_threshold = float(self.config.get("entropy_threshold", 3.6))
        self.max_label_length = int(self.config.get("max_label_length", 32))
        self.txt_ratio_threshold = float(self.config.get("txt_ratio_threshold", 0.30))
        self._dns_stats: Dict[str, Deque[Tuple[str, float]]] = defaultdict(lambda: deque(maxlen=100))

    def analyze(self, flow: Dict[str, Any]) -> Optional[BehavioralDetection]:
        dst_port = int(flow.get("dst_port", 0))
        src_port = int(flow.get("src_port", 0))
        meta = flow.get("metadata") or {}
        dns_query = meta.get("dns_query") or (flow.get("tls_info") or {}).get("sni")
        qtype = str(meta.get("dns_qtype", "A")).upper()

        if dst_port != 53 and src_port != 53 and not meta.get("dns_query"):
            return None
        if not dns_query:
            return None

        src_ip = flow.get("src_ip", "")
        dst_ip = flow.get("dst_ip", "")
        ts = float(flow.get("timestamp") or flow.get("start_time") or time.time())

        labels = dns_query.split(".")
        subdomain = ".".join(labels[:-2]) if len(labels) > 2 else labels[0]
        entropy = _shannon_entropy(subdomain)
        longest_label = max((len(lbl) for lbl in labels), default=0)

        self._dns_stats[src_ip].append((qtype, ts))
        recent_qtypes = [qt for qt, _ in self._dns_stats[src_ip]]
        txt_ratio = sum(1 for qt in recent_qtypes if qt in ("TXT", "NULL", "CNAME")) / max(len(recent_qtypes), 1)

        if entropy >= self.entropy_threshold or longest_label >= self.max_label_length or (
            len(recent_qtypes) >= 10 and txt_ratio >= self.txt_ratio_threshold
        ):
            confidence = min(0.97, max(0.68, (entropy / 5.0) * 0.6 + (txt_ratio * 0.4)))
            return BehavioralDetection(
                detector_name=self.name,
                threat_label="dns_tunneling",
                src_ip=src_ip,
                dst_ip=dst_ip,
                confidence=round(confidence, 4),
                severity="high" if confidence >= 0.80 else "medium",
                evidence={
                    "query": dns_query,
                    "subdomain_entropy": round(entropy, 3),
                    "longest_label_len": longest_label,
                    "txt_null_ratio": round(txt_ratio, 3),
                },
                timestamp=ts,
            )
        return None


class DataExfiltrationDetector(BaseBehavioralDetector):
    """Detects high-volume outbound exfiltration and upload/download asymmetry."""

    name = "data_exfiltration"

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(config)
        self.min_outbound_bytes = int(self.config.get("min_outbound_bytes", 10 * 1024 * 1024))
        self.upload_download_ratio = float(self.config.get("upload_download_ratio", 4.0))
        self.burst_window_seconds = float(self.config.get("burst_window_seconds", 120))
        self._outbound_history: Dict[str, Deque[Tuple[float, int, int]]] = defaultdict(lambda: deque(maxlen=512))

    def analyze(self, flow: Dict[str, Any]) -> Optional[BehavioralDetection]:
        src_ip = flow.get("src_ip", "")
        dst_ip = flow.get("dst_ip", "")
        ts = float(flow.get("timestamp") or flow.get("start_time") or time.time())
        bytes_out = int(flow.get("bytes_out", 0))
        bytes_in = int(flow.get("bytes_in", 0))

        if bytes_out == 0 and flow.get("packets"):
            for pkt in flow["packets"]:
                if pkt.get("direction") == "client_to_server":
                    bytes_out += int(pkt.get("size", 0))
                else:
                    bytes_in += int(pkt.get("size", 0))

        if not src_ip or bytes_out <= 0:
            return None

        history = self._outbound_history[src_ip]
        history.append((ts, bytes_out, bytes_in))
        cutoff = ts - self.burst_window_seconds
        total_out = sum(bo for t, bo, _ in history if t >= cutoff)
        total_in = sum(bi for t, _, bi in history if t >= cutoff)
        ratio = total_out / max(total_in, 1)

        if total_out >= self.min_outbound_bytes and ratio >= self.upload_download_ratio:
            confidence = min(0.98, 0.72 + min(0.25, (total_out / self.min_outbound_bytes) * 0.05))
            return BehavioralDetection(
                detector_name=self.name,
                threat_label="data_exfiltration",
                src_ip=src_ip,
                dst_ip=dst_ip,
                confidence=round(confidence, 4),
                severity="critical" if total_out >= self.min_outbound_bytes * 5 else "high",
                evidence={
                    "outbound_bytes_window": total_out,
                    "inbound_bytes_window": total_in,
                    "upload_download_ratio": round(ratio, 2),
                    "window_seconds": self.burst_window_seconds,
                },
                timestamp=ts,
            )
        return None


class DetectorRegistry:
    """Registry for east-west behavioral threat detectors."""

    _detectors: Dict[str, Type[BaseBehavioralDetector]] = {
        "c2_beaconing": C2BeaconDetector,
        "lateral_movement": LateralMovementDetector,
        "dns_tunneling": DNSTunnelingDetector,
        "data_exfiltration": DataExfiltrationDetector,
    }

    @classmethod
    def register(cls, name: str, detector_cls: Type[BaseBehavioralDetector]) -> None:
        cls._detectors[name.lower()] = detector_cls

    @classmethod
    def list_available(cls) -> List[str]:
        return sorted(cls._detectors.keys())

    @classmethod
    def create_all(cls, cfg: Optional[Dict[str, Any]] = None) -> List[BaseBehavioralDetector]:
        cfg = cfg or {}
        instances: List[BaseBehavioralDetector] = []
        for name, det_cls in cls._detectors.items():
            det_cfg = cfg.get(name, {})
            if det_cfg.get("enabled", True):
                instances.append(det_cls(det_cfg))
        return instances
