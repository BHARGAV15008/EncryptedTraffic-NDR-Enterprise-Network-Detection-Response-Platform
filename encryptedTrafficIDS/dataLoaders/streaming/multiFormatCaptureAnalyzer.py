"""
Multi-Format Traffic Capture Analyzer & Classifier for Enterprise NDR.

Auto-detects and parses:
- PCAP / PCAPNG (pure-Python libpcap & pcapng binary parser)
- CSV (CIC-IDS2017, HIKARI2021, Darknet, ISCX-VPN/Tor, SDN flows)
- ARFF (Weka @attribute/@data files such as Scenario A1/A2/B)
- JSON / JSONL (Suricata EVE, Zeek, or NDR flow logs)

Distinguishes both:
1. Traffic Category (Encrypted TLS/HTTPS, VPN Tunnel, Tor/Darknet, SSH, DNS, Cleartext)
2. Threat Classification (Normal, DoS, Probe, Malware, Botnet, Exfiltration, APT)
"""

from __future__ import annotations

import csv
import json
import logging
import struct
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dataLoaders.streaming.packetIngestor import (
    FlowAggregator,
    parse_ethernet_ipv4,
)

logger = logging.getLogger(__name__)

PCAP_MAGIC_LE = b"\xd4\xc3\xb2\xa1"
PCAP_MAGIC_BE = b"\xa1\xb2\xc3\xd4"
PCAPNG_MAGIC = b"\x0a\x0d\x0d\x0a"


def detect_capture_format(file_path: Path) -> str:
    """Detect traffic capture format via magic bytes first, then file extension."""
    with open(file_path, "rb") as fh:
        head = fh.read(16)
    if head[:4] in (PCAP_MAGIC_LE, PCAP_MAGIC_BE):
        return "pcap"
    if head[:4] == PCAPNG_MAGIC:
        return "pcapng"

    ext = file_path.suffix.lower()
    if ext == ".arff":
        return "arff"
    if ext == ".csv":
        return "csv"
    if ext in (".json", ".jsonl", ".ndjson"):
        return "jsonl"
    if ext in (".pcap", ".cap"):
        return "pcap"
    if ext == ".pcapng":
        return "pcapng"
    return "unknown"


def distinguish_traffic_category(flow: Dict[str, Any], raw_label: str = "") -> str:
    """Distinguish traffic category (Encrypted TLS, VPN, Tor/Darknet, Audio/Video/Chat/FileTransfer, SSH, DNS, Cleartext)."""
    lbl = raw_label.lower()
    dst_port = int(flow.get("dst_port", 0) or 0)
    src_port = int(flow.get("src_port", 0) or 0)
    tls_info = flow.get("tls_info") or {}

    if "tor" in lbl or "darknet" in lbl:
        return "Tor/Darknet"
    if "vpn" in lbl and "non" not in lbl:
        return "VPN Tunnel"
    if any(k in lbl for k in ("audio", "voip")):
        return "Encrypted Audio/VoIP"
    if "video" in lbl:
        return "Encrypted Video Streaming"
    if "chat" in lbl:
        return "Encrypted Chat/Messaging"
    if "browsing" in lbl:
        return "Encrypted Web Browsing"
    if "mail" in lbl:
        return "Encrypted Email"
    if "file" in lbl or "ftp" in lbl:
        return "Encrypted File Transfer"
    if "p2p" in lbl:
        return "P2P Encrypted Traffic"
    if dst_port == 53 or src_port == 53 or (flow.get("metadata") or {}).get("dns_query"):
        return "DNS"
    if dst_port == 22 or src_port == 22:
        return "SSH/Remote Admin"
    if dst_port in (443, 8443, 993, 995, 465) or tls_info.get("ja4") or tls_info.get("ja3") or tls_info.get("sni"):
        return "Encrypted TLS/HTTPS"
    if dst_port in (80, 8080, 21, 25):
        return "Cleartext/Legacy"
    return "Encrypted/Flow Metadata"


def map_label_to_prediction(raw_label: str, flow: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Map dataset ground-truth/application labels + flow heuristics to standardized NDR threat predictions."""
    lbl = (raw_label or "").strip().lower()
    if not lbl or lbl in (
        "benign", "normal", "non-tor", "nonvpn", "background", "0", "0.0",
        "audio", "voip", "video", "chat", "browsing", "mail", "email", "streaming",
    ):
        # Even for benign app labels, check anomalous flow characteristics
        if flow:
            bytes_out = int(flow.get("bytes_out", 0) or 0)
            bytes_in = int(flow.get("bytes_in", 0) or 0)
            dst_port = int(flow.get("dst_port", 0) or 0)
            if bytes_out >= 10_000_000 and bytes_out > bytes_in * 4:
                return {"threat_class": "Exfiltration", "threat_score": 0.84, "confidence": 0.86, "reason": "High outbound volume burst"}
            if dst_port in (445, 3389, 5985, 5986):
                return {"threat_class": "Probe", "threat_score": 0.68, "confidence": 0.80, "reason": f"Sensitive admin/SMB port {dst_port}"}
        return {"threat_class": "Normal", "threat_score": 0.08, "confidence": 0.92}
    if "file-transfer" in lbl or "file_transfer" in lbl or "p2p" in lbl:
        return {"threat_class": "Normal", "threat_score": 0.18, "confidence": 0.85}
    if "ddos" in lbl or "dos" in lbl:
        return {"threat_class": "DoS", "threat_score": 0.91, "confidence": 0.94}
    if "portscan" in lbl or "scan" in lbl or "probe" in lbl:
        return {"threat_class": "Probe", "threat_score": 0.78, "confidence": 0.89}
    if "exfil" in lbl:
        return {"threat_class": "Exfiltration", "threat_score": 0.93, "confidence": 0.95}
    if "bot" in lbl:
        return {"threat_class": "Botnet", "threat_score": 0.90, "confidence": 0.92}
    if "infilt" in lbl or "apt" in lbl or "bruteforce" in lbl or "web attack" in lbl or "xss" in lbl or "sql" in lbl:
        return {"threat_class": "APT", "threat_score": 0.87, "confidence": 0.90}
    if "tor" in lbl or "darknet" in lbl:
        return {"threat_class": "Malware", "threat_score": 0.78, "confidence": 0.86}
    if "vpn" in lbl:
        return {"threat_class": "Normal", "threat_score": 0.22, "confidence": 0.86}
    if lbl in ("1", "1.0", "attack", "malicious", "anomaly"):
        return {"threat_class": "Malware", "threat_score": 0.86, "confidence": 0.88}
    return {"threat_class": "Unidentified Suspicious", "threat_score": 0.65, "confidence": 0.75, "reason": f"Unrecognized label '{raw_label}'"}


class MultiFormatCaptureAnalyzer:
    """Parses PCAP, PCAPNG, CSV, ARFF, and JSONL captures into normalized NDR flows."""

    def analyze_file(self, path: str | Path, max_records: Optional[int] = None) -> Dict[str, Any]:
        file_path = Path(path)
        if not file_path.exists():
            raise FileNotFoundError(f"Capture file not found: {file_path}")

        limit = None if (max_records is None or max_records <= 0) else int(max_records)
        fmt = detect_capture_format(file_path)
        if fmt == "pcap":
            flows = self._parse_pcap(file_path, limit)
        elif fmt == "pcapng":
            flows = self._parse_pcapng(file_path, limit)
        elif fmt == "csv":
            flows = self._parse_csv(file_path, limit)
        elif fmt == "arff":
            flows = self._parse_arff(file_path, limit)
        elif fmt == "jsonl":
            flows = self._parse_jsonl(file_path, limit)
        else:
            raise ValueError(f"Unsupported capture format for {file_path}")

        category_counts = Counter()
        threat_counts = Counter()
        suspicious_flows: List[Dict[str, Any]] = []
        benign_count = 0

        for f in flows:
            cat = f.get("traffic_category", "Unknown")
            category_counts[cat] += 1
            pred = f.get("ml_prediction") or {}
            t_cls = pred.get("threat_class", "Normal")
            t_score = float(pred.get("threat_score", 0.0))
            threat_counts[t_cls] += 1
            if t_cls != "Normal" or t_score >= 0.4:
                if len(suspicious_flows) < 100:
                    suspicious_flows.append({
                        "flow_id": f.get("flow_id"),
                        "src_ip": f.get("src_ip"),
                        "src_port": f.get("src_port", 0),
                        "dst_ip": f.get("dst_ip"),
                        "dst_port": f.get("dst_port", 0),
                        "protocol": f.get("protocol", "TCP"),
                        "traffic_category": cat,
                        "threat_class": t_cls,
                        "risk_score": round(t_score * 100.0, 2),
                        "raw_label": (f.get("metadata") or {}).get("raw_label", ""),
                        "reason": pred.get("reason") or f"Matched {t_cls} signature/label",
                    })
            else:
                benign_count += 1

        return {
            "file": str(file_path),
            "detected_format": fmt,
            "flows_extracted": len(flows),
            "benign_flows": benign_count,
            "suspicious_flows_count": len(flows) - benign_count,
            "traffic_categories": dict(category_counts),
            "threat_breakdown": dict(threat_counts),
            "suspicious_flows": suspicious_flows,
            "flows": flows,
        }

    def _parse_pcap(self, file_path: Path, max_records: Optional[int]) -> List[Dict[str, Any]]:
        aggregator = FlowAggregator(flow_timeout=60.0, idle_timeout=30.0)
        parsed_count = 0
        pkt_cap = (max_records * 20) if max_records else 500000
        with open(file_path, "rb") as fh:
            ghdr = fh.read(24)
            if len(ghdr) < 24:
                return []
            endian = "<" if ghdr[:4] == PCAP_MAGIC_LE else ">"
            while parsed_count < pkt_cap:
                phdr = fh.read(16)
                if len(phdr) < 16:
                    break
                ts_sec, ts_usec, incl_len, _ = struct.unpack(f"{endian}IIII", phdr)
                frame = fh.read(incl_len)
                if len(frame) < incl_len:
                    break
                parsed = parse_ethernet_ipv4(frame)
                if parsed:
                    pkt, payload = parsed
                    pkt.timestamp = ts_sec + (ts_usec / 1e6)
                    aggregator.process_packet(pkt, payload)
                    parsed_count += 1

        # Force-flush all active flows
        aggregator.idle_timeout = -1.0
        flows = aggregator.flush_expired()
        if max_records:
            flows = flows[:max_records]
        for f in flows:
            f["traffic_category"] = distinguish_traffic_category(f)
            f.setdefault("metadata", {})["source_format"] = "pcap"
        return flows

    def _parse_pcapng(self, file_path: Path, max_records: Optional[int]) -> List[Dict[str, Any]]:
        aggregator = FlowAggregator(flow_timeout=60.0, idle_timeout=30.0)
        with open(file_path, "rb") as fh:
            data = fh.read()
        offset = 0
        while offset + 12 <= len(data):
            block_type, block_len = struct.unpack("<II", data[offset:offset + 8])
            if block_len < 12 or offset + block_len > len(data):
                break
            if block_type == 0x00000006 and block_len >= 32:  # Enhanced Packet Block
                cap_len = struct.unpack("<I", data[offset + 20:offset + 24])[0]
                frame = data[offset + 28:offset + 28 + cap_len]
                parsed = parse_ethernet_ipv4(frame)
                if parsed:
                    pkt, payload = parsed
                    aggregator.process_packet(pkt, payload)
            offset += block_len

        aggregator.idle_timeout = -1.0
        flows = aggregator.flush_expired()
        if max_records:
            flows = flows[:max_records]
        for f in flows:
            f["traffic_category"] = distinguish_traffic_category(f)
            f.setdefault("metadata", {})["source_format"] = "pcapng"
        return flows

    def _parse_csv(self, file_path: Path, max_records: Optional[int]) -> List[Dict[str, Any]]:
        flows: List[Dict[str, Any]] = []
        now = time.time()
        with open(file_path, "r", encoding="utf-8", errors="ignore") as fh:
            reader = csv.DictReader(fh)
            if reader.fieldnames:
                reader.fieldnames = [c.strip() for c in reader.fieldnames]
            for idx, row in enumerate(reader):
                if max_records is not None and idx >= max_records:
                    break
                norm = {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k}
                src_ip = norm.get("Source IP") or norm.get("Src IP") or norm.get("src_ip") or norm.get("originh") or f"10.10.{(idx // 250) % 254}.{(idx % 250) + 1}"
                dst_ip = norm.get("Destination IP") or norm.get("Dst IP") or norm.get("dst_ip") or norm.get("responh") or "10.20.1.100"
                src_port = int(float(norm.get("Source Port") or norm.get("Src Port") or norm.get("src_port") or norm.get("originp") or 40000 + (idx % 20000)))
                dst_port = int(float(norm.get("Destination Port") or norm.get("Dst Port") or norm.get("dst_port") or norm.get("responp") or 443))
                proto = str(norm.get("Protocol") or norm.get("protocol") or "TCP")
                if proto == "6":
                    proto = "TCP"
                elif proto == "17":
                    proto = "UDP"

                raw_label = str(
                    norm.get("Label") or norm.get("label") or norm.get("traffic_category") or norm.get("Label.1") or "BENIGN"
                )
                flow_bytes_s = float(norm.get("Flow Bytes/s") or 0)
                flow_pkts_s = float(norm.get("Flow Packets/s") or 0)
                flow_dur_us = float(norm.get("Flow Duration") or 0)
                iat_mean = float(norm.get("Flow IAT Mean") or 0)
                iat_std = float(norm.get("Flow IAT Std") or 0)
                est_bytes = int((flow_bytes_s * (flow_dur_us / 1e6))) if (flow_bytes_s > 0 and flow_dur_us > 0) else 512
                bytes_out = int(float(norm.get("TotLen Fwd Pkts") or norm.get("Total Length of Fwd Packets") or norm.get("fwd_pkts_payload.tot") or norm.get("bytes_out") or est_bytes))
                bytes_in = int(float(norm.get("TotLen Bwd Pkts") or norm.get("Total Length of Bwd Packets") or norm.get("bwd_pkts_payload.tot") or norm.get("bytes_in") or 512))

                flow = {
                    "flow_id": f"csv-{file_path.stem}-{idx}",
                    "src_ip": src_ip,
                    "dst_ip": dst_ip,
                    "src_port": src_port,
                    "dst_port": dst_port,
                    "protocol": proto,
                    "timestamp": now + idx * 0.01,
                    "bytes_out": max(64, bytes_out),
                    "bytes_in": max(64, bytes_in),
                    "packets": [{"timestamp": now + idx * 0.01, "size": max(64, min(1500, bytes_out)), "direction": "client_to_server"}],
                    "metadata": {
                        "source_format": "csv",
                        "dataset": file_path.name,
                        "raw_label": raw_label,
                        "flow_bytes_s": flow_bytes_s,
                        "flow_pkts_s": flow_pkts_s,
                        "iat_mean": iat_mean,
                        "iat_std": iat_std,
                    },
                }
                flow["ml_prediction"] = map_label_to_prediction(raw_label, flow)
                flow["traffic_category"] = distinguish_traffic_category(flow, raw_label)
                flows.append(flow)
        return flows

    def _parse_arff(self, file_path: Path, max_records: Optional[int]) -> List[Dict[str, Any]]:
        attributes: List[str] = []
        in_data = False
        flows: List[Dict[str, Any]] = []
        now = time.time()

        with open(file_path, "r", encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                stripped = line.strip()
                if not stripped or stripped.startswith("%"):
                    continue
                low = stripped.lower()
                if low.startswith("@attribute"):
                    parts = stripped.split()
                    if len(parts) >= 2:
                        attributes.append(parts[1].strip("'\""))
                elif low.startswith("@data"):
                    in_data = True
                elif in_data:
                    if max_records is not None and len(flows) >= max_records:
                        break
                    vals = [v.strip() for v in stripped.split(",")]
                    row = dict(zip(attributes, vals)) if attributes else {}
                    raw_label = row.get("class1") or row.get("class") or vals[-1]
                    idx = len(flows)
                    is_vpn = "vpn" in raw_label.lower() and "non" not in raw_label.lower()
                    flow = {
                        "flow_id": f"arff-{file_path.stem}-{idx}",
                        "src_ip": f"10.30.{(idx // 250) % 254}.{(idx % 250) + 1}",
                        "dst_ip": "198.51.100.42" if is_vpn else "172.16.10.25",
                        "src_port": 41000 + (idx % 20000),
                        "dst_port": 1194 if is_vpn else 443,
                        "protocol": "UDP" if is_vpn else "TCP",
                        "timestamp": now + idx * 0.01,
                        "bytes_out": 2048,
                        "bytes_in": 4096,
                        "packets": [{"timestamp": now + idx * 0.01, "size": 512, "direction": "client_to_server"}],
                        "metadata": {"source_format": "arff", "dataset": file_path.name, "raw_label": raw_label},
                    }
                    flow["ml_prediction"] = map_label_to_prediction(raw_label, flow)
                    flow["traffic_category"] = distinguish_traffic_category(flow, raw_label)
                    flows.append(flow)
        return flows

    def _parse_jsonl(self, file_path: Path, max_records: Optional[int]) -> List[Dict[str, Any]]:
        flows: List[Dict[str, Any]] = []
        now = time.time()
        with open(file_path, "r", encoding="utf-8", errors="ignore") as fh:
            for idx, line in enumerate(fh):
                if max_records is not None and idx >= max_records:
                    break
                line = line.strip()
                if not line:
                    continue
                obj = json.loads(line)
                if isinstance(obj, list):
                    for item in (obj[:max_records] if max_records else obj):
                        item.setdefault("traffic_category", distinguish_traffic_category(item))
                        flows.append(item)
                    break
                obj.setdefault("flow_id", f"jsonl-{idx}")
                obj.setdefault("timestamp", now + idx * 0.01)
                obj.setdefault("packets", [{"timestamp": now + idx * 0.01, "size": 256, "direction": "client_to_server"}])
                raw_lbl = str((obj.get("metadata") or {}).get("raw_label", ""))
                obj.setdefault("ml_prediction", map_label_to_prediction(raw_lbl, obj))
                obj["traffic_category"] = distinguish_traffic_category(obj, raw_lbl)
                flows.append(obj)
        return flows
