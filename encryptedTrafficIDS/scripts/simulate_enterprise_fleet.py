"""
Multi-Company Live Traffic & Tenant Isolation Simulator.

Simulates 2 separate customer companies ('acme-corp' and 'globex-fin') with
multiple branch sensors streaming live normal + encrypted C2/exfiltration
traffic concurrently, and verifies strict zero cross-tenant leakage.
"""

from __future__ import annotations

import argparse
import gzip
import json
import time
import urllib.request
import uuid


def req_json(url: str, method: str = "GET", payload=None, headers=None, compress: bool = False):
    hdrs = {"Content-Type": "application/json", **(headers or {})}
    data = None
    if payload is not None:
        raw = json.dumps(payload).encode("utf-8")
        if compress:
            raw = gzip.compress(raw)
            hdrs["Content-Encoding"] = "gzip"
        data = raw
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Multi-Company NDR Fleet Simulator")
    parser.add_argument("--url", default="http://localhost:8000")
    args = parser.parse_args()
    base = args.url.rstrip("/")

    # 1. Authenticate as SuperAdmin, Acme TenantAdmin, and Globex SOCAnalyst
    super_tok = req_json(f"{base}/api/v1/enterprise/auth/login", "POST", {"username": "superadmin", "password": "admin123"})["token"]
    acme_tok = req_json(f"{base}/api/v1/enterprise/auth/login", "POST", {"username": "alice.acme", "password": "acme123"})["token"]
    globex_tok = req_json(f"{base}/api/v1/enterprise/auth/login", "POST", {"username": "bob.globex", "password": "globex123"})["token"]
    print("[1/4] Authenticated SuperAdmin, Acme Corp (TenantAdmin), and Globex Fin (SOCAnalyst).")

    # 2. Generate enrollment tokens & register branch sensors for both companies
    acme_enr = req_json(
        f"{base}/api/v1/enterprise/tenants/acme-corp/enrollment-tokens",
        "POST",
        {"site_id": "acme-nyc-dc1"},
        headers={"Authorization": f"Bearer {super_tok}"},
    )
    globex_enr = req_json(
        f"{base}/api/v1/enterprise/tenants/globex-fin/enrollment-tokens",
        "POST",
        {"site_id": "globex-ldn-hq"},
        headers={"Authorization": f"Bearer {super_tok}"},
    )

    acme_sensor = req_json(f"{base}/api/v1/enterprise/sensors/register", "POST", {
        "enrollment_token": acme_enr["token"], "hostname": "acme-gw-01", "interface": "eth0", "os": "Ubuntu 24.04",
    })
    globex_sensor = req_json(f"{base}/api/v1/enterprise/sensors/register", "POST", {
        "enrollment_token": globex_enr["token"], "hostname": "globex-gw-01", "interface": "ens5", "os": "RHEL 9",
    })
    print(f"[2/4] Registered sensors: acme={acme_sensor['sensor_id']}, globex={globex_sensor['sensor_id']}")

    # 3. Stream gzip-compressed normal + attack flows from both customer sensors
    now = time.time()
    acme_flows = [
        {"flow_id": f"acme-norm-{i}", "src_ip": "10.10.1.25", "dst_ip": "142.250.190.46", "src_port": 50000 + i, "dst_port": 443, "protocol": "TCP", "timestamp": now + i, "bytes_out": 512, "bytes_in": 4096, "packets": [{"timestamp": now + i, "size": 512, "direction": "client_to_server"}]}
        for i in range(3)
    ] + [
        {"flow_id": f"acme-c2-{i}", "src_ip": "10.10.5.99", "dst_ip": "185.220.101.45", "src_port": 52000 + i, "dst_port": 443, "protocol": "TCP", "timestamp": now + i * 2.0, "bytes_out": 256, "bytes_in": 256, "tls_info": {"ja4": "t13d1516h2_8daaf6152771_e5627efa2ab1", "sni": "c2-beacon-update.evil-cdn.net"}, "packets": [{"timestamp": now + i * 2.0, "size": 256, "direction": "client_to_server"}]}
        for i in range(6)
    ]

    globex_flows = [
        {"flow_id": f"globex-exfil-1", "src_ip": "172.16.88.12", "dst_ip": "45.155.205.99", "src_port": 60100, "dst_port": 443, "protocol": "TCP", "timestamp": now, "bytes_out": 25_000_000, "bytes_in": 1024, "packets": [{"timestamp": now, "size": 1460, "direction": "client_to_server"}]}
    ]

    r_acme = req_json(f"{base}/api/v1/enterprise/sensors/{acme_sensor['sensor_id']}/ingest", "POST", {"flows": acme_flows}, headers={"X-Sensor-Key": acme_sensor["api_key"]}, compress=True)
    r_globex = req_json(f"{base}/api/v1/enterprise/sensors/{globex_sensor['sensor_id']}/ingest", "POST", {"flows": globex_flows}, headers={"X-Sensor-Key": globex_sensor["api_key"]}, compress=True)
    print(f"[3/4] Ingested compressed batches: acme={r_acme}, globex={r_globex}")

    # 4. Verify strict tenant isolation
    acme_alerts = req_json(f"{base}/api/v1/enterprise/alerts", headers={"Authorization": f"Bearer {acme_tok}"})["alerts"]
    globex_alerts = req_json(f"{base}/api/v1/enterprise/alerts", headers={"Authorization": f"Bearer {globex_tok}"})["alerts"]

    assert all(a["tenant_id"] == "acme-corp" for a in acme_alerts) and len(acme_alerts) > 0
    assert all(a["tenant_id"] == "globex-fin" for a in globex_alerts) and len(globex_alerts) > 0
    assert not any(a["src_ip"] == "172.16.88.12" for a in acme_alerts), "Cross-tenant leak detected!"
    assert not any(a["src_ip"] == "10.10.5.99" for a in globex_alerts), "Cross-tenant leak detected!"

    acme_lic = req_json(f"{base}/api/v1/enterprise/license", headers={"Authorization": f"Bearer {acme_tok}"})
    print(f"[4/4] Tenant isolation & licensing verified! acme_alerts={len(acme_alerts)}, globex_alerts={len(globex_alerts)}, acme_plan={acme_lic['license']['plan_name']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
