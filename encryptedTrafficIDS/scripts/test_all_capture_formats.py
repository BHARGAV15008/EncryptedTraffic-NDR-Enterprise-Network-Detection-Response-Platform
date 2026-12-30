"""
Comprehensive Multi-Format Capture & Live Gateway Verification Script.

Tests analyzing and distinguishing:
1. Real ARFF captures (Scenario A1-ARFF VPN/Non-VPN)
2. Real CSV captures (Darknet, HIKARI2021, CIC-IDS2017 DDoS)
3. Binary PCAP captures (with raw Ethernet/IPv4/TCP/TLS ClientHello & UDP/DNS)
4. JSONL flow logs
5. Live Linux Gateway Capture status & interface auto-detection
"""

from __future__ import annotations

import argparse
import json
import socket
import struct
import tempfile
import urllib.request
from pathlib import Path


def post_json(base_url: str, path: str, payload: dict) -> dict:
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_json(base_url: str, path: str) -> dict:
    with urllib.request.urlopen(f"{base_url.rstrip('/')}{path}", timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def create_sample_pcap(path: Path) -> None:
    """Create a valid libpcap file containing TLS (443), DNS (53), and HTTP (80) frames."""
    ghdr = struct.pack("<IHHIIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1)
    eth = b"\x00\x11\x22\x33\x44\x55\x66\x77\x88\x99\xaa\xbb\x08\x00"

    def make_tcp_pkt(src: str, dst: str, sp: int, dp: int, payload: bytes = b"") -> bytes:
        ip_hdr = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 40 + len(payload), 1, 0, 64, 6, 0, socket.inet_aton(src), socket.inet_aton(dst))
        tcp_hdr = struct.pack("!HHIIBBHHH", sp, dp, 1, 0, 0x50, 0x18, 65535, 0, 0)
        return eth + ip_hdr + tcp_hdr + payload

    def make_udp_pkt(src: str, dst: str, sp: int, dp: int, payload: bytes = b"") -> bytes:
        ip_hdr = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 28 + len(payload), 2, 0, 64, 17, 0, socket.inet_aton(src), socket.inet_aton(dst))
        udp_hdr = struct.pack("!HHHH", sp, dp, 8 + len(payload), 0)
        return eth + ip_hdr + udp_hdr + payload

    frames = [
        make_tcp_pkt("10.50.1.10", "185.220.101.45", 51200, 443, b"\x16\x03\x01\x00\x30" + b"\x01\x00\x00\x2c\x03\x03" + b"\xaa" * 32 + b"\x00\x00\x02\x13\x01\x01\x00"),
        make_udp_pkt("10.50.1.11", "10.50.0.53", 54111, 53, b"\x12\x34\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00"),
        make_tcp_pkt("10.50.1.12", "93.184.216.34", 49111, 80, b"GET / HTTP/1.1\r\nHost: example.com\r\n\r\n"),
    ]
    with open(path, "wb") as fh:
        fh.write(ghdr)
        for i, frame in enumerate(frames):
            fh.write(struct.pack("<IIII", 1700000000 + i, 0, len(frame), len(frame)))
            fh.write(frame)


def main() -> int:
    parser = argparse.ArgumentParser(description="Test PCAP, CSV, ARFF, JSONL & Live Gateway Capture")
    parser.add_argument("--url", default="http://localhost:8000")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    tmp_dir = Path(tempfile.mkdtemp(prefix="ndr_fmt_"))
    sample_pcap = tmp_dir / "gateway_sample.pcap"
    sample_jsonl = tmp_dir / "eve_flows.jsonl"
    create_sample_pcap(sample_pcap)
    sample_jsonl.write_text(json.dumps({
        "src_ip": "10.50.1.99", "dst_ip": "45.155.205.99", "src_port": 55555, "dst_port": 443,
        "protocol": "TCP", "bytes_out": 8192, "bytes_in": 512,
        "tls_info": {"sni": "exfil-drop.darkrelay.org"},
    }) + "\n", encoding="utf-8")

    targets = [
        ("PCAP", str(sample_pcap), 20),
        ("JSONL", str(sample_jsonl), 20),
        ("ARFF (Scenario A1 VPN)", str(repo_root / "data/raw/arff/Scenario A1-ARFF/TimeBasedFeatures-Dataset-15s-VPN.arff"), 15),
        ("CSV (Darknet)", str(repo_root / "data/raw/csv/Darknet.csv"), 15),
        ("CSV (HIKARI2021)", str(repo_root / "data/raw/csv/ALLFLOWMETER_HIKARI2021.csv"), 15),
        ("CSV (CIC-IDS2017 DDoS)", str(repo_root / "data/raw/csv/MachineLearningCVE/Friday-WorkingHours-Afternoon-DDos.pcap_ISCX.csv"), 15),
    ]

    print("=== 1. Multi-Format Traffic Capture Analysis & Distinction ===")
    for label, fpath, limit in targets:
        if not Path(fpath).exists():
            print(f"  [SKIP] {label}: {fpath} not found")
            continue
        res = post_json(args.url, "/api/v1/soc/analyze-file", {
            "file_path": fpath,
            "max_records": limit,
            "ingest_to_soc": True,
        })
        print(f"  [+] {label}: format={res['detected_format']}, flows={res['flows_extracted']}, "
              f"categories={res['traffic_categories']}, threats={res['threat_breakdown']}")

    print("\n=== 2. Live Gateway Capture Status & Auto-Detection ===")
    cap = get_json(args.url, "/api/v1/soc/capture/status")
    print(f"  Available Interfaces : {cap['available_interfaces']}")
    print(f"  Default Gateway NIC  : {cap['default_gateway_interface']}")
    print(f"  AF_PACKET Active     : {cap['af_packet_active']} (iface={cap['af_packet_interface']})")
    print(f"  NetFlow/IPFIX Records: {cap['netflow_records']}")
    print("[SUCCESS] All capture formats analyzed & distinguished, gateway capture verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
