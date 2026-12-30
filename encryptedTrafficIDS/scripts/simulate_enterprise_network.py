"""
Multi-Subnet Enterprise Network Traffic Replay & Verification Script.

Replays:
- Normal TLS 1.3 web traffic across corporate subnets
- Periodic C2 Beaconing (T1071.001, T1573)
- East-West Lateral Movement across SMB/RDP/WinRM (T1021, T1046)
- Encrypted DNS Tunneling (T1071.004, T1572)
- Data Exfiltration burst (T1041, T1048)

Verifies:
- Live Alerts, Host Risk Leaderboard, Topology Attack Graph, Incident Narratives, and Smart PCAP Download.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_enterprise_pipeline import api_get, api_post, main as run_base_pipeline


def main() -> int:
    parser = argparse.ArgumentParser(description="Simulate Multi-Subnet Enterprise Network Traffic")
    parser.add_argument("--url", default="http://localhost:8000")
    args = parser.parse_args()

    # Ingest Passive Identity (AD/Okta) for 10.20.14.55
    ident = api_post(args.url, "/api/v1/soc/identities/ingest", {
        "ip": "10.20.14.55",
        "username": "john.doe",
        "hostname": "ENG-LAPTOP-042",
        "os_type": "Ubuntu 24.04",
        "role": "Workstation",
        "source": "okta_ad_passive",
    })
    print(f"  [+] Identity mapped: {ident['identity']['ip']} -> User: {ident['identity']['username']}")

    # Run base multi-subnet attack replay
    sys.argv = [sys.argv[0], "--url", args.url]
    rc = run_base_pipeline()
    if rc != 0:
        return rc

    # Replay Shadow AI LLM exfiltration + Quantum-Weak RSA/TLSv1.0 + QUIC/ECH C2
    api_post(args.url, "/api/v1/soc/ingest", {
        "flow_id": "shadow-ai-001",
        "src_ip": "10.20.14.55",
        "dst_ip": "104.18.7.192",
        "src_port": 54321,
        "dst_port": 443,
        "protocol": "TCP",
        "bytes_out": 48000,
        "bytes_in": 2048,
        "tls_info": {"sni": "api.openai.com", "tls_version": "TLSv1.0", "key_exchange": "RSA"},
        "packets": [
            {"timestamp": 1700000000.0, "size": 1400, "direction": "client_to_server"},
            *[{"timestamp": 1700000000.1 + i * 0.05, "size": 128, "direction": "server_to_client"} for i in range(6)],
        ],
    })
    api_post(args.url, "/api/v1/soc/ingest", {
        "flow_id": "quic-ech-c2-001",
        "src_ip": "10.20.14.88",
        "dst_ip": "198.51.100.77",
        "src_port": 59000,
        "dst_port": 443,
        "protocol": "UDP",
        "bytes_out": 1024,
        "bytes_in": 1024,
        "tls_info": {"quic": True, "ech": True, "tls_version": "13", "key_exchange": "X25519MLKEM768"},
        "packets": [{"timestamp": 1700000001.0 + i * 0.1, "size": 256, "direction": "client_to_server"} for i in range(5)],
    })

    # Verify PQC Posture, Shadow AI, Narrative, Topology & Analyst Feedback
    posture = api_get(args.url, "/api/v1/soc/crypto-posture")
    shadow = api_get(args.url, "/api/v1/soc/shadow-ai")
    nar = api_get(args.url, "/api/v1/soc/narratives/10.20.14.55")
    topo = api_get(args.url, "/api/v1/soc/topology")
    fb = api_post(args.url, "/api/v1/soc/feedback", {"ip": "10.20.14.88", "verdict": "benign", "analyst": "soc-lead"})

    assert posture["total_audited_hosts"] >= 2
    assert len(shadow["events"]) >= 1
    assert "10.20.14.55" in nar.get("narrative", "")
    assert len(topo.get("edges", [])) > 0
    assert fb["feedback"]["verdict"] == "benign"
    print(f"  [+] PQC Posture verified: {posture['total_audited_hosts']} hosts, avg_score={posture['avg_pqc_readiness_score']}%")
    print(f"  [+] Shadow AI verified: {len(shadow['events'])} LLM exfiltration event(s)")
    print(f"  [+] Incident Narrative verified: {nar.get('kill_chain_stage')} | Risk={nar.get('risk_score')}")
    print(f"  [+] Topology Graph verified: {len(topo['nodes'])} nodes, {len(topo['edges'])} edges")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
