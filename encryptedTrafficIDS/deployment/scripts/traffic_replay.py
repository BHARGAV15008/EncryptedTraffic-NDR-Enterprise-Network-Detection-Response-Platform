"""
Synthetic Enterprise Attack Traffic Replay & End-to-End NDR Verification Script.

Simulates:
1. C2 Beaconing (periodic TLS callbacks with fixed IAT)
2. East-West Lateral Movement (SMB/RDP/WinRM fan-out across internal subnets)
3. DNS Tunneling (high-entropy subdomains)
4. Data Exfiltration (high-volume asymmetric outbound burst)
5. Threat Intel IOC Hit (known malicious JA4 & C2 IP)
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.request
import uuid


def post_flow(base_url: str, payload: dict) -> dict:
    url = f"{base_url.rstrip('/')}/api/v1/soc/ingest"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def run_simulation(base_url: str) -> None:
    now = time.time()
    print(f"[*] Replaying synthetic enterprise attack scenarios against {base_url}...")

    # 1. C2 Beaconing (7 periodic connections every 2.0s)
    for i in range(7):
        res = post_flow(base_url, {
            "flow_id": f"beacon-{uuid.uuid4().hex[:8]}",
            "src_ip": "10.20.14.55",
            "dst_ip": "185.220.101.45",
            "src_port": 51000 + i,
            "dst_port": 443,
            "protocol": "TCP",
            "timestamp": now + i * 2.0,
            "tls_info": {
                "sni": "c2-beacon-update.evil-cdn.net",
                "ja4": "t13d1516h2_8daaf6152771_e5627efa2ab1",
            },
            "packets": [{"timestamp": now + i * 2.0, "size": 256, "direction": "client_to_server"}],
        })
    print(f"  [+] C2 Beaconing -> risk={res['alert']['host_risk_score']} mitre={res['alert']['mitre_techniques']}")

    # 2. East-West Lateral Movement (10.20.14.55 -> 5 internal hosts on port 445/3389)
    for idx, target in enumerate(["10.20.14.10", "10.20.14.11", "10.20.14.12", "10.20.14.13", "10.20.14.14"]):
        res = post_flow(base_url, {
            "flow_id": f"lat-{uuid.uuid4().hex[:8]}",
            "src_ip": "10.20.14.55",
            "dst_ip": target,
            "src_port": 49152 + idx,
            "dst_port": 445 if idx % 2 == 0 else 3389,
            "protocol": "TCP",
            "timestamp": now + 15.0 + idx,
            "packets": [{"timestamp": now + 15.0 + idx, "size": 512, "direction": "client_to_server"}],
        })
    print(f"  [+] Lateral Movement -> risk={res['alert']['host_risk_score']} mitre={res['alert']['mitre_techniques']}")

    # 3. DNS Tunneling
    res = post_flow(base_url, {
        "flow_id": f"dns-{uuid.uuid4().hex[:8]}",
        "src_ip": "10.20.18.92",
        "dst_ip": "10.20.0.53",
        "src_port": 55412,
        "dst_port": 53,
        "protocol": "UDP",
        "timestamp": now + 22.0,
        "metadata": {
            "dns_query": "a9f8c3e1b7d204958a1c6e4f9b2d8a7c1e5f3a9d.tunnel.dns-c2.example",
            "dns_qtype": "TXT",
        },
        "packets": [{"timestamp": now + 22.0, "size": 190, "direction": "client_to_server"}],
    })
    print(f"  [+] DNS Tunneling -> risk={res['alert']['host_risk_score']} mitre={res['alert']['mitre_techniques']}")

    # 4. Data Exfiltration (15 MB outbound burst)
    res = post_flow(base_url, {
        "flow_id": f"exfil-{uuid.uuid4().hex[:8]}",
        "src_ip": "10.20.14.55",
        "dst_ip": "45.155.205.99",
        "src_port": 60122,
        "dst_port": 443,
        "protocol": "TCP",
        "timestamp": now + 25.0,
        "bytes_out": 15 * 1024 * 1024,
        "bytes_in": 4096,
        "packets": [{"timestamp": now + 25.0, "size": 1460, "direction": "client_to_server"}],
    })
    print(f"  [+] Data Exfiltration -> risk={res['alert']['host_risk_score']} mitre={res['alert']['mitre_techniques']}")
    print("[*] Simulation complete.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Synthetic Enterprise NDR Traffic Replay")
    parser.add_argument("--url", default="http://localhost:8000", help="NDR API base URL")
    args = parser.parse_args()
    run_simulation(args.url)
