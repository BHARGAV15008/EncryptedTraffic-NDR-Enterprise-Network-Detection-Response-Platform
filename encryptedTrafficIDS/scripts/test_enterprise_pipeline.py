"""
End-to-End Enterprise NDR Pipeline Replay & Verification Script.

Replays sample CSV flows (from data/raw/csv/ if available) and synthetic
enterprise attack scenarios (C2 Beaconing, Lateral Movement, DNS Tunneling,
Data Exfiltration) through the NDR API and verifies:
- Alerts appear in /api/v1/soc/alerts
- Host risk scores update in /api/v1/soc/assets
- MITRE ATT&CK techniques populate /api/v1/soc/mitre
- Smart PCAP slices are generated and downloadable at /api/v1/soc/pcap/{alert_id}
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
import urllib.request
from pathlib import Path


def api_get(base_url: str, path: str) -> dict:
    with urllib.request.urlopen(f"{base_url.rstrip('/')}{path}", timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def api_post(base_url: str, path: str, payload: dict) -> dict:
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def replay_sample_csv(base_url: str, max_rows: int = 10) -> int:
    csv_path = Path(__file__).resolve().parent.parent / "data" / "raw" / "csv" / "encrypted_sdn_flows.csv"
    if not csv_path.exists():
        return 0
    sent = 0
    now = time.time()
    with open(csv_path, "r", encoding="utf-8", errors="ignore") as fh:
        reader = csv.DictReader(fh)
        for idx, row in enumerate(reader):
            if idx >= max_rows:
                break
            api_post(base_url, "/api/v1/soc/ingest", {
                "flow_id": f"csv-{idx}",
                "src_ip": row.get("src_ip") or f"10.10.1.{10 + idx}",
                "dst_ip": row.get("dst_ip") or "10.10.2.50",
                "src_port": int(float(row.get("src_port", 40000 + idx) or 40000)),
                "dst_port": int(float(row.get("dst_port", 443) or 443)),
                "protocol": "TCP",
                "timestamp": now + idx * 0.2,
                "packets": [{"timestamp": now + idx * 0.2, "size": 512, "direction": "client_to_server"}],
            })
            sent += 1
    return sent


def main() -> int:
    parser = argparse.ArgumentParser(description="End-to-End Enterprise NDR Replay Test")
    parser.add_argument("--url", default="http://localhost:8000", help="NDR API base URL")
    args = parser.parse_args()

    print(f"[1/4] Checking API health at {args.url}/health...")
    health = api_get(args.url, "/health")
    print(f"  Health: status={health.get('status')}, model_loaded={health.get('model_loaded')}")

    print("[2/4] Replaying sample CSV flows (if present)...")
    csv_sent = replay_sample_csv(args.url, max_rows=5)
    print(f"  Replayed {csv_sent} CSV flows.")

    print("[3/4] Replaying enterprise attack scenarios...")
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "deployment" / "scripts"))
    from traffic_replay import run_simulation
    run_simulation(args.url)

    print("[4/4] Verifying SOC API endpoints (Alerts, Assets, MITRE, PCAP)...")
    overview = api_get(args.url, "/api/v1/soc/overview")
    alerts = api_get(args.url, "/api/v1/soc/alerts?limit=20").get("alerts", [])
    assets = api_get(args.url, "/api/v1/soc/assets?limit=10").get("assets", [])
    mitre = api_get(args.url, "/api/v1/soc/mitre").get("techniques", [])

    assert overview["total_alerts"] > 0, "Expected alerts > 0"
    assert len(assets) > 0, "Expected host risk leaderboard entries > 0"
    assert len(mitre) > 0, "Expected MITRE ATT&CK detections > 0"

    pcap_alerts = [a for a in alerts if a.get("pcap_available")]
    if pcap_alerts:
        aid = pcap_alerts[0]["alert_id"]
        with urllib.request.urlopen(f"{args.url.rstrip('/')}/api/v1/soc/pcap/{aid}", timeout=10) as resp:
            pcap_bytes = resp.read()
            assert pcap_bytes[:4] == b"\xd4\xc3\xb2\xa1", "Invalid libpcap magic header"
            print(f"  [+] Verified Smart PCAP download ({len(pcap_bytes)} bytes) for alert {aid}")

    print(f"[SUCCESS] Verified {len(alerts)} alerts, {len(assets)} hosts, {len(mitre)} MITRE techniques.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
