"""
High-Throughput Distributed Packet & Flow Ingestor for Enterprise NDR.

Supports:
- Linux AF_PACKET raw socket capture with large kernel receive buffers
- libpcap / Scapy capture backend
- NetFlow v5 / v9 / IPFIX (v10) UDP collector
- Bounded thread-safe RawPacketRingBuffer for Selective Smart PCAP Slicing
- Bidirectional FlowAggregator with JA3/JA3S/JA4 TLS fingerprinting
"""

from __future__ import annotations

import ipaddress
import logging
import os
import shutil
import socket
import struct
import subprocess
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Deque, Dict, List, Optional, Tuple

from features.featureEngineering.ja_fingerprinter import JAFingerprinter

logger = logging.getLogger(__name__)

PROTO_NAMES = {1: "ICMP", 6: "TCP", 17: "UDP"}


def detect_gateway_interfaces() -> List[str]:
    """List available Linux network interfaces from /sys/class/net."""
    net_dir = Path("/sys/class/net")
    if not net_dir.exists():
        return []
    return sorted(p.name for p in net_dir.iterdir() if p.is_dir())


def detect_default_interface() -> str:
    """Detect the active default-route gateway interface on Linux."""
    route_file = Path("/proc/net/route")
    if route_file.exists():
        try:
            for line in route_file.read_text(encoding="utf-8").splitlines()[1:]:
                cols = line.split("\t")
                if len(cols) >= 2 and cols[1] == "00000000":
                    return cols[0].strip()
        except OSError:
            pass
    ifaces = [i for i in detect_gateway_interfaces() if i != "lo"]
    return ifaces[0] if ifaces else "lo"


@dataclass
class BufferedPacket:
    """Captured packet metadata + raw frame for smart PCAP slicing."""
    timestamp: float
    src_ip: str
    dst_ip: str
    src_port: int
    dst_port: int
    protocol: str
    size: int
    raw_frame: bytes


class RawPacketRingBuffer:
    """Thread-safe bounded ring buffer retaining recent raw packets for forensics."""

    def __init__(self, max_packets: int = 100000) -> None:
        self._buffer: Deque[BufferedPacket] = deque(maxlen=max_packets)
        self._lock = threading.Lock()

    def append(self, pkt: BufferedPacket) -> None:
        with self._lock:
            self._buffer.append(pkt)

    def slice_window(
        self,
        target_ip: str,
        center_ts: float,
        pre_seconds: float = 15.0,
        post_seconds: float = 15.0,
        max_packets: int = 5000,
    ) -> List[BufferedPacket]:
        """Return packets involving target_ip within [center_ts - pre, center_ts + post]."""
        t_start = center_ts - pre_seconds
        t_end = center_ts + post_seconds
        with self._lock:
            matched = [
                p for p in self._buffer
                if t_start <= p.timestamp <= t_end
                and (p.src_ip == target_ip or p.dst_ip == target_ip)
            ]
        return matched[:max_packets]

    def __len__(self) -> int:
        with self._lock:
            return len(self._buffer)


def parse_ethernet_ipv4(frame: bytes) -> Optional[Tuple[BufferedPacket, bytes]]:
    """Fast zero-copy struct parser for Ethernet -> IPv4 -> TCP/UDP frames."""
    if len(frame) < 34:
        return None
    eth_proto = struct.unpack("!H", frame[12:14])[0]
    offset = 14
    if eth_proto == 0x8100:  # 802.1Q VLAN tag
        if len(frame) < 38:
            return None
        eth_proto = struct.unpack("!H", frame[16:18])[0]
        offset = 18
    if eth_proto == 0x86DD:  # IPv6
        if len(frame) < offset + 40:
            return None
        ip6_hdr = frame[offset:offset + 40]
        proto_num = ip6_hdr[6]
        src_ip = socket.inet_ntop(socket.AF_INET6, ip6_hdr[8:24])
        dst_ip = socket.inet_ntop(socket.AF_INET6, ip6_hdr[24:40])
        l4_offset = offset + 40
    elif eth_proto == 0x0800:  # IPv4
        ip_header = frame[offset:offset + 20]
        if len(ip_header) < 20:
            return None
        ver_ihl, _, total_len, _, _, _, proto_num, _, src_bytes, dst_bytes = struct.unpack(
            "!BBHHHBBH4s4s", ip_header
        )
        ihl = (ver_ihl & 0x0F) * 4
        src_ip = socket.inet_ntoa(src_bytes)
        dst_ip = socket.inet_ntoa(dst_bytes)
        l4_offset = offset + ihl
    else:
        return None

    src_port = 0
    dst_port = 0
    l4_payload = b""
    if proto_num == 6 and len(frame) >= l4_offset + 20:  # TCP
        src_port, dst_port, _, _, data_off_flags = struct.unpack(
            "!HHIIH", frame[l4_offset:l4_offset + 14]
        )
        tcp_hdr_len = ((data_off_flags >> 12) & 0x0F) * 4
        l4_payload = frame[l4_offset + tcp_hdr_len:]
    elif proto_num == 17 and len(frame) >= l4_offset + 8:  # UDP
        src_port, dst_port, _, _ = struct.unpack("!HHHH", frame[l4_offset:l4_offset + 8])
        l4_payload = frame[l4_offset + 8:]

    pkt = BufferedPacket(
        timestamp=time.time(),
        src_ip=src_ip,
        dst_ip=dst_ip,
        src_port=src_port,
        dst_port=dst_port,
        protocol=PROTO_NAMES.get(proto_num, str(proto_num)),
        size=len(frame),
        raw_frame=frame,
    )
    return pkt, l4_payload


class FlowAggregator:
    """Aggregates packet stream into bidirectional flows with JA3/JA3S/JA4."""

    def __init__(
        self,
        flow_timeout: float = 30.0,
        idle_timeout: float = 10.0,
        on_flow_ready: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> None:
        self.flow_timeout = flow_timeout
        self.idle_timeout = idle_timeout
        self.on_flow_ready = on_flow_ready
        self.ja_fingerprinter = JAFingerprinter()
        self._active_flows: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _canonical_key(src_ip: str, src_port: int, dst_ip: str, dst_port: int, proto: str) -> Tuple[str, str]:
        fwd = (src_ip, src_port, dst_ip, dst_port, proto)
        rev = (dst_ip, dst_port, src_ip, src_port, proto)
        if fwd <= rev:
            return f"{src_ip}:{src_port}-{dst_ip}:{dst_port}-{proto}", "client_to_server"
        return f"{dst_ip}:{dst_port}-{src_ip}:{src_port}-{proto}", "server_to_client"

    def process_packet(self, pkt: BufferedPacket, payload: bytes = b"") -> Optional[Dict[str, Any]]:
        key, direction = self._canonical_key(pkt.src_ip, pkt.src_port, pkt.dst_ip, pkt.dst_port, pkt.protocol)
        now = pkt.timestamp
        completed: Optional[Dict[str, Any]] = None

        with self._lock:
            flow = self._active_flows.get(key)
            if flow is None:
                flow = {
                    "flow_id": f"{key}-{int(now * 1000)}",
                    "src_ip": pkt.src_ip,
                    "dst_ip": pkt.dst_ip,
                    "src_port": pkt.src_port,
                    "dst_port": pkt.dst_port,
                    "protocol": pkt.protocol,
                    "start_time": now,
                    "last_seen": now,
                    "packets": [],
                    "bytes_in": 0,
                    "bytes_out": 0,
                    "tls_info": {},
                    "metadata": {},
                }
                self._active_flows[key] = flow

            flow["last_seen"] = now
            flow["packets"].append({
                "timestamp": now,
                "size": pkt.size,
                "direction": direction,
                "protocol": pkt.protocol,
            })
            if direction == "client_to_server":
                flow["bytes_out"] += pkt.size
            else:
                flow["bytes_in"] += pkt.size

            # Inspect TLS handshake payloads for JA3 / JA3S / JA4
            if payload and len(payload) > 9 and payload[0] == 0x16:
                ja = self.ja_fingerprinter.parse_tls_record(payload, pkt.protocol)
                if ja.ja3:
                    flow["tls_info"]["ja3"] = ja.ja3
                if ja.ja3s:
                    flow["tls_info"]["ja3s"] = ja.ja3s
                if ja.ja4:
                    flow["tls_info"]["ja4"] = ja.ja4
                if ja.sni:
                    flow["tls_info"]["sni"] = ja.sni
                if ja.tls_version:
                    flow["tls_info"]["tls_version"] = ja.tls_version

            if (now - flow["start_time"] >= self.flow_timeout) or len(flow["packets"]) >= 256:
                completed = self._active_flows.pop(key)

        if completed and self.on_flow_ready:
            self.on_flow_ready(completed)
        return completed

    def flush_expired(self) -> List[Dict[str, Any]]:
        now = time.time()
        expired: List[Dict[str, Any]] = []
        with self._lock:
            keys = [
                k for k, f in self._active_flows.items()
                if (now - f["last_seen"] >= self.idle_timeout)
                or (now - f["start_time"] >= self.flow_timeout)
            ]
            for k in keys:
                expired.append(self._active_flows.pop(k))
        for flow in expired:
            if self.on_flow_ready:
                self.on_flow_ready(flow)
        return expired


class NetFlowIPFIXCollector:
    """UDP Collector for NetFlow v5, NetFlow v9, and IPFIX (v10) records."""

    def __init__(
        self,
        host: str = "0.0.0.0",
        port: int = 2055,
        on_flow_ready: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> None:
        self.host = host
        self.port = port
        self.on_flow_ready = on_flow_ready
        self._running = False
        self._sock: Optional[socket.socket] = None
        self._thread: Optional[threading.Thread] = None
        self._templates: Dict[int, List[Tuple[int, int]]] = {}
        self.records_parsed = 0

    def start(self) -> None:
        if self._running:
            return
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((self.host, self.port))
        self._sock.settimeout(1.0)
        self._running = True
        self._thread = threading.Thread(target=self._serve, daemon=True, name="NetFlowCollector")
        self._thread.start()
        logger.info(f"NetFlow/IPFIX collector listening on udp://{self.host}:{self.port}")

    def stop(self) -> None:
        self._running = False
        if self._sock:
            try:
                self._sock.close()
            except OSError:
                pass
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def _serve(self) -> None:
        while self._running and self._sock:
            try:
                data, addr = self._sock.recvfrom(65535)
                flows = self.parse_packet(data, exporter_ip=addr[0])
                for flow in flows:
                    self.records_parsed += 1
                    if self.on_flow_ready:
                        self.on_flow_ready(flow)
            except socket.timeout:
                continue
            except OSError:
                break
            except Exception as exc:
                logger.warning(f"NetFlow/IPFIX parse error: {exc}")

    def parse_packet(self, data: bytes, exporter_ip: str = "0.0.0.0") -> List[Dict[str, Any]]:
        """Parse NetFlow v5, v9, or IPFIX (v10) datagram into normalized flows."""
        if len(data) < 4:
            return []
        version, count = struct.unpack("!HH", data[:4])
        if version == 5:
            return self._parse_v5(data, count, exporter_ip)
        if version in (9, 10):
            return self._parse_v9_ipfix(data, version, exporter_ip)
        return []

    def _parse_v5(self, data: bytes, count: int, exporter_ip: str) -> List[Dict[str, Any]]:
        if len(data) < 24:
            return []
        _, _, _, unix_secs, unix_nsecs, _, _, _, _ = struct.unpack("!HHIIIIBBH", data[:24])
        base_ts = unix_secs + (unix_nsecs / 1e9)
        flows: List[Dict[str, Any]] = []
        offset = 24
        for idx in range(min(count, 30)):
            if offset + 48 > len(data):
                break
            rec = struct.unpack("!IIIHHIIIIHHBBBBHHBBH", data[offset:offset + 48])
            offset += 48
            src_ip = socket.inet_ntoa(struct.pack("!I", rec[0]))
            dst_ip = socket.inet_ntoa(struct.pack("!I", rec[1]))
            d_pkts, d_octets = rec[5], rec[6]
            src_port, dst_port = rec[9], rec[10]
            proto = PROTO_NAMES.get(rec[13], str(rec[13]))
            flows.append({
                "flow_id": f"nf5-{src_ip}:{src_port}-{dst_ip}:{dst_port}-{int(base_ts * 1000)}-{idx}",
                "src_ip": src_ip,
                "dst_ip": dst_ip,
                "src_port": src_port,
                "dst_port": dst_port,
                "protocol": proto,
                "bytes_out": d_octets,
                "bytes_in": 0,
                "packets": [{"timestamp": base_ts, "size": max(64, d_octets // max(d_pkts, 1)), "direction": "client_to_server"}],
                "metadata": {"source": "netflow_v5", "exporter_ip": exporter_ip, "packet_count": d_pkts},
            })
        return flows

    def _parse_v9_ipfix(self, data: bytes, version: int, exporter_ip: str) -> List[Dict[str, Any]]:
        header_len = 20 if version == 9 else 16
        if len(data) < header_len:
            return []
        unix_secs = struct.unpack("!I", data[8:12])[0] if version == 9 else struct.unpack("!I", data[8:12])[0]
        offset = header_len
        flows: List[Dict[str, Any]] = []
        while offset + 4 <= len(data):
            flowset_id, flowset_len = struct.unpack("!HH", data[offset:offset + 4])
            if flowset_len < 4 or offset + flowset_len > len(data):
                break
            body = data[offset + 4:offset + flowset_len]
            offset += flowset_len

            if flowset_id in (0, 2):  # Template FlowSet
                b_off = 0
                while b_off + 4 <= len(body):
                    tmpl_id, field_cnt = struct.unpack("!HH", body[b_off:b_off + 4])
                    b_off += 4
                    fields = []
                    for _ in range(field_cnt):
                        if b_off + 4 > len(body):
                            break
                        f_type, f_len = struct.unpack("!HH", body[b_off:b_off + 4])
                        b_off += 4
                        fields.append((f_type, f_len))
                    self._templates[tmpl_id] = fields
            elif flowset_id >= 256 and flowset_id in self._templates:
                tmpl = self._templates[flowset_id]
                rec_len = sum(flen for _, flen in tmpl)
                if rec_len == 0:
                    continue
                b_off = 0
                while b_off + rec_len <= len(body):
                    record: Dict[str, Any] = {}
                    for f_type, f_len in tmpl:
                        val = body[b_off:b_off + f_len]
                        b_off += f_len
                        if f_type == 8 and f_len == 4:
                            record["src_ip"] = socket.inet_ntoa(val)
                        elif f_type == 12 and f_len == 4:
                            record["dst_ip"] = socket.inet_ntoa(val)
                        elif f_type == 7 and f_len == 2:
                            record["src_port"] = struct.unpack("!H", val)[0]
                        elif f_type == 11 and f_len == 2:
                            record["dst_port"] = struct.unpack("!H", val)[0]
                        elif f_type == 4 and f_len == 1:
                            record["protocol"] = PROTO_NAMES.get(val[0], str(val[0]))
                        elif f_type == 1:
                            record["bytes_out"] = int.from_bytes(val, "big")
                    if "src_ip" in record and "dst_ip" in record:
                        flows.append({
                            "flow_id": f"ipfix-{record['src_ip']}-{record['dst_ip']}-{unix_secs}-{len(flows)}",
                            "src_ip": record["src_ip"],
                            "dst_ip": record["dst_ip"],
                            "src_port": record.get("src_port", 0),
                            "dst_port": record.get("dst_port", 0),
                            "protocol": record.get("protocol", "TCP"),
                            "bytes_out": record.get("bytes_out", 0),
                            "bytes_in": 0,
                            "packets": [{"timestamp": float(unix_secs), "size": max(64, record.get("bytes_out", 64)), "direction": "client_to_server"}],
                            "metadata": {"source": "netflow_v9" if version == 9 else "ipfix", "exporter_ip": exporter_ip},
                        })
        return flows


class AFPacketCollector:
    """High-speed Linux AF_PACKET raw socket collector with ring-buffer sizing."""

    def __init__(
        self,
        interface: str = "eth0",
        ring_buffer_mb: int = 128,
        snaplen: int = 2048,
        aggregator: Optional[FlowAggregator] = None,
        packet_ring: Optional[RawPacketRingBuffer] = None,
    ) -> None:
        self.interface = interface
        self.ring_buffer_mb = ring_buffer_mb
        self.snaplen = snaplen
        self.aggregator = aggregator if aggregator is not None else FlowAggregator()
        self.packet_ring = packet_ring if packet_ring is not None else RawPacketRingBuffer()
        self._running = False
        self._sock: Optional[socket.socket] = None
        self._proc: Optional[subprocess.Popen] = None
        self._thread: Optional[threading.Thread] = None
        self.packets_captured = 0

    def start(self) -> bool:
        if self._running:
            return True
        if not hasattr(socket, "AF_PACKET"):
            logger.warning("AF_PACKET not supported on this OS; collector inactive")
            return False
        target_iface = self.interface
        if target_iface == "auto":
            target_iface = detect_default_interface()
            self.interface = target_iface
        try:
            self._sock = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.ntohs(0x0003))
            self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, self.ring_buffer_mb * 1024 * 1024)
            self._sock.bind(("" if target_iface == "any" else target_iface, 0))
            self._sock.settimeout(1.0)
            self._running = True
            self._thread = threading.Thread(target=self._capture_loop, daemon=True, name="AFPacketCollector")
            self._thread.start()
            logger.info(f"AF_PACKET collector bound to '{target_iface}' ({self.ring_buffer_mb}MB buffer)")
            return True
        except PermissionError:
            dumpcap_bin = shutil.which("dumpcap")
            if dumpcap_bin:
                try:
                    self._proc = subprocess.Popen(
                        [dumpcap_bin, "-i", target_iface, "-s", str(self.snaplen), "-F", "pcap", "-w", "-", "-q"],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL,
                    )
                    self._running = True
                    self._thread = threading.Thread(
                        target=self._dumpcap_loop, daemon=True, name="DumpcapRawCollector"
                    )
                    self._thread.start()
                    logger.info(f"Raw PCAP capture started via dumpcap on '{target_iface}'")
                    return True
                except Exception as exc:
                    logger.warning(f"dumpcap fallback failed on {target_iface}: {exc}")
            logger.warning(f"Insufficient privileges for AF_PACKET on {self.interface} (requires CAP_NET_RAW/root)")
            return False
        except OSError as exc:
            logger.warning(f"AF_PACKET bind failed on {self.interface}: {exc}")
            return False

    def stop(self) -> None:
        self._running = False
        if self._sock:
            try:
                self._sock.close()
            except OSError:
                pass
        if self._proc:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=2.0)
            except Exception:
                pass
            self._proc = None
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def _dumpcap_loop(self) -> None:
        stdout = self._proc.stdout if self._proc else None
        if not stdout:
            return
        try:
            ghdr = stdout.read(24)
            if len(ghdr) < 24:
                return
            magic = struct.unpack("<I", ghdr[:4])[0]
            endian = "<" if magic in (0xA1B2C3D4, 0xA1B23C4D) else ">"
            while self._running:
                phdr = stdout.read(16)
                if len(phdr) < 16:
                    break
                _, _, incl_len, _ = struct.unpack(f"{endian}IIII", phdr)
                if incl_len <= 0 or incl_len > 65535:
                    continue
                frame = stdout.read(incl_len)
                if len(frame) < incl_len:
                    break
                parsed = parse_ethernet_ipv4(frame)
                if parsed:
                    pkt, payload = parsed
                    self.packets_captured += 1
                    self.packet_ring.append(pkt)
                    self.aggregator.process_packet(pkt, payload)
        except Exception:
            pass

    def _capture_loop(self) -> None:
        while self._running and self._sock:
            try:
                frame = self._sock.recv(self.snaplen)
                parsed = parse_ethernet_ipv4(frame)
                if parsed:
                    pkt, payload = parsed
                    self.packets_captured += 1
                    self.packet_ring.append(pkt)
                    self.aggregator.process_packet(pkt, payload)
            except socket.timeout:
                self.aggregator.flush_expired()
            except OSError:
                break


class LiveKernelSocketCollector:
    """
    Zero-privilege live Linux network connection collector reading /proc/net/tcp,
    /proc/net/udp, and /proc/net/dev. Continuously streams real live connections
    and byte deltas, with optional interface and subnet CIDR filtering.
    """

    def __init__(
        self,
        on_flow_ready: Optional[Callable[[Dict[str, Any]], None]] = None,
        poll_interval: float = 1.2,
        interface: str = "auto",
        subnet_filter: Optional[str] = None,
    ) -> None:
        self.on_flow_ready = on_flow_ready
        self.poll_interval = poll_interval
        self.interface = detect_default_interface() if interface == "auto" else interface
        self.subnet_filter = subnet_filter.strip() if subnet_filter else None
        self._net_filter = None
        if self.subnet_filter:
            try:
                self._net_filter = ipaddress.ip_network(self.subnet_filter, strict=False)
            except ValueError:
                self._net_filter = None
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._last_seen_ts: Dict[tuple, float] = {}
        self._prev_dev_bytes: Tuple[int, int] = (0, 0)
        self.flows_captured = 0

    @staticmethod
    def _decode_addr(hex_addr: str) -> Tuple[str, int]:
        ip_hex, port_hex = hex_addr.split(":")
        ip_int = int(ip_hex, 16)
        ip_str = socket.inet_ntoa(struct.pack("<I", ip_int))
        return ip_str, int(port_hex, 16)

    def _read_iface_bytes(self) -> Tuple[int, int]:
        dev_path = Path("/proc/net/dev")
        if not dev_path.exists():
            return 0, 0
        try:
            for line in dev_path.read_text(encoding="utf-8").splitlines()[2:]:
                if ":" not in line:
                    continue
                name, rest = line.split(":", 1)
                name = name.strip()
                if self.interface in ("any", name):
                    cols = rest.split()
                    if len(cols) >= 9:
                        return int(cols[0]), int(cols[8])  # rx_bytes, tx_bytes
        except OSError:
            pass
        return 0, 0

    def _matches_subnet(self, src_ip: str, dst_ip: str) -> bool:
        if self._net_filter is None:
            return True
        try:
            return ipaddress.ip_address(src_ip) in self._net_filter or ipaddress.ip_address(dst_ip) in self._net_filter
        except ValueError:
            return False

    def start(self) -> bool:
        if self._running:
            return True
        if not Path("/proc/net/tcp").exists():
            return False
        self._prev_dev_bytes = self._read_iface_bytes()
        self._running = True
        self._thread = threading.Thread(target=self._poll_loop, daemon=True, name="LiveKernelSocketCollector")
        self._thread.start()
        logger.info(f"LiveKernelSocketCollector started on {self.interface} (subnet={self.subnet_filter or 'all'})")
        return True

    def stop(self) -> None:
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def _poll_loop(self) -> None:
        while self._running:
            now = time.time()
            rx_now, tx_now = self._read_iface_bytes()
            d_rx = max(64, rx_now - self._prev_dev_bytes[0]) if self._prev_dev_bytes[0] else 512
            d_tx = max(64, tx_now - self._prev_dev_bytes[1]) if self._prev_dev_bytes[1] else 512
            self._prev_dev_bytes = (rx_now, tx_now)

            for proto_name, proc_path in [("TCP", "/proc/net/tcp"), ("UDP", "/proc/net/udp")]:
                try:
                    lines = Path(proc_path).read_text(encoding="utf-8").splitlines()[1:]
                except OSError:
                    continue
                for line in lines:
                    cols = line.split()
                    if len(cols) < 4:
                        continue
                    try:
                        src_ip, src_port = self._decode_addr(cols[1])
                        dst_ip, dst_port = self._decode_addr(cols[2])
                    except Exception:
                        continue
                    if dst_ip in ("0.0.0.0", "127.0.0.1") and src_ip in ("0.0.0.0", "127.0.0.1"):
                        continue
                    if dst_port == 0 or not self._matches_subnet(src_ip, dst_ip):
                        continue
                    key = (proto_name, src_ip, src_port, dst_ip, dst_port)
                    last_ts = self._last_seen_ts.get(key)
                    # Emit new sockets immediately; only re-sample persistent sockets every 60s
                    # so normal long-lived connections do not trigger C2 beaconing false positives.
                    is_refresh = last_ts is not None
                    if is_refresh and (now - last_ts < 60.0):
                        continue
                    self._last_seen_ts[key] = now
                    if len(self._last_seen_ts) > 15000:
                        self._last_seen_ts.clear()
                    self.flows_captured += 1
                    flow = {
                        "flow_id": f"live-{proto_name.lower()}-{src_ip}:{src_port}-{dst_ip}:{dst_port}-{int(now * 1000)}",
                        "src_ip": src_ip,
                        "dst_ip": dst_ip,
                        "src_port": src_port,
                        "dst_port": dst_port,
                        "protocol": proto_name,
                        "timestamp": now,
                        "bytes_out": min(d_tx, 65536),
                        "bytes_in": min(d_rx, 65536),
                        "packets": [{"timestamp": now, "size": max(64, min(1500, d_tx)), "direction": "client_to_server"}],
                        "metadata": {
                            "source_format": f"live:{self.interface}",
                            "is_persistent_socket": is_refresh,
                        },
                    }
                    if self.on_flow_ready:
                        self.on_flow_ready(flow)
            time.sleep(self.poll_interval)
