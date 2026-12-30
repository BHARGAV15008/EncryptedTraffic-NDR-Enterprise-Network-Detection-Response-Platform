"""
Standalone Edge Network Sensor Agent for Commercial Multi-Tenant NDR.

Installed on customer Linux SPAN/TAP/mirror ports or VPC traffic mirrors:
- Auto-registers with Central Console via one-time enrollment token
- Captures live packets (AF_PACKET / LiveKernelSocketCollector)
- Extracts bidirectional flows, JA3/JA3S/JA4, and edge TLS/temporal features
  so raw customer payloads never leave their network
- Retains a 60-second local RawPacketRingBuffer for On-Demand Smart PCAP Slicing
- Streams gzip-compressed flow batches over HTTPS/mTLS with an automatic
  local SQLite ring-buffer queue when connectivity drops
- Executes remote quarantine (nftables/iptables) and PCAP slice commands
"""

from __future__ import annotations

import argparse
import gzip
import json
import logging
import os
import platform
import shutil
import signal
import sqlite3
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dataLoaders.streaming.packetIngestor import (
    AFPacketCollector,
    FlowAggregator,
    LiveKernelSocketCollector,
    RawPacketRingBuffer,
    detect_default_interface,
)
from response.soarEngine import SmartPCAPSlicer

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s - EdgeSensor - %(levelname)s - %(message)s")
logger = logging.getLogger("EdgeSensor")


class SQLiteRingQueue:
    """Persistent local SQLite buffer for resilient offline flow queuing."""

    def __init__(self, db_path: str = "sensor_queue.db", max_rows: int = 50000) -> None:
        self.db_path = db_path
        self.max_rows = max_rows
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.execute("CREATE TABLE IF NOT EXISTS flow_queue (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, payload TEXT)")
        self._conn.commit()

    def enqueue_batch(self, flows: List[Dict[str, Any]]) -> None:
        now = time.time()
        with self._lock:
            self._conn.executemany(
                "INSERT INTO flow_queue (ts, payload) VALUES (?, ?)",
                [(now, json.dumps(f, default=str)) for f in flows],
            )
            self._conn.execute(
                f"DELETE FROM flow_queue WHERE id NOT IN (SELECT id FROM flow_queue ORDER BY id DESC LIMIT {self.max_rows})"
            )
            self._conn.commit()

    def dequeue_batch(self, limit: int = 128) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute("SELECT id, payload FROM flow_queue ORDER BY id ASC LIMIT ?", (limit,)).fetchall()
            if not rows:
                return []
            ids = [r[0] for r in rows]
            self._conn.execute(f"DELETE FROM flow_queue WHERE id IN ({','.join('?' * len(ids))})", ids)
            self._conn.commit()
            return [json.loads(r[1]) for r in rows]

    def count(self) -> int:
        with self._lock:
            return int(self._conn.execute("SELECT COUNT(*) FROM flow_queue").fetchone()[0])

    def close(self) -> None:
        with self._lock:
            self._conn.close()


class EdgeSensorAgent:
    """Customer-side Edge NDR Sensor Agent."""

    def __init__(
        self,
        console_url: str,
        enrollment_token: Optional[str] = None,
        interface: str = "auto",
        state_file: str = "sensor_state.json",
        ca_cert: Optional[str] = None,
        client_cert: Optional[str] = None,
        client_key: Optional[str] = None,
        dry_run_quarantine: bool = True,
    ) -> None:
        self.console_url = console_url.rstrip("/")
        self.enrollment_token = enrollment_token
        self.interface = detect_default_interface() if interface == "auto" else interface
        self.state_file = Path(state_file)
        self.dry_run_quarantine = dry_run_quarantine

        self.ssl_ctx = self._build_ssl_context(ca_cert, client_cert, client_key)
        self.sensor_id: Optional[str] = None
        self.tenant_id: Optional[str] = None
        self.site_id: Optional[str] = None
        self.api_key: Optional[str] = None

        self.packet_ring = RawPacketRingBuffer(max_packets=100000)
        self.pcap_slicer = SmartPCAPSlicer(output_dir="sensor_pcaps", pre_sec=30.0, post_sec=30.0)
        self.queue = SQLiteRingQueue(db_path=str(self.state_file.parent / "sensor_queue.db"))
        self._batch_lock = threading.Lock()
        self._pending_batch: List[Dict[str, Any]] = []

        self.aggregator = FlowAggregator(on_flow_ready=self._on_flow)
        self.af_collector: Optional[AFPacketCollector] = None
        self.kernel_collector: Optional[LiveKernelSocketCollector] = None
        self._running = False
        self.flows_sent = 0
        self.bytes_observed = 0

    @staticmethod
    def _build_ssl_context(ca_cert: Optional[str], client_cert: Optional[str], client_key: Optional[str]) -> Optional[ssl.SSLContext]:
        if not (ca_cert or client_cert):
            return None
        ctx = ssl.create_default_context(cafile=ca_cert)
        if client_cert and client_key:
            ctx.load_cert_chain(certfile=client_cert, keyfile=client_key)
        return ctx

    def _http_post(self, path: str, payload: Any, compress: bool = False) -> Dict[str, Any]:
        url = f"{self.console_url}{path}"
        raw = json.dumps(payload, default=str).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["X-Sensor-Key"] = self.api_key
        if compress:
            raw = gzip.compress(raw)
            headers["Content-Encoding"] = "gzip"
        req = urllib.request.Request(url, data=raw, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=10, context=self.ssl_ctx) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def register(self) -> bool:
        if self.state_file.exists():
            saved = json.loads(self.state_file.read_text(encoding="utf-8"))
            self.sensor_id = saved.get("sensor_id")
            self.tenant_id = saved.get("tenant_id")
            self.site_id = saved.get("site_id")
            self.api_key = saved.get("api_key")
            if self.sensor_id and self.api_key:
                logger.info(f"Loaded existing sensor identity {self.sensor_id} (tenant={self.tenant_id})")
                return True

        if not self.enrollment_token:
            raise ValueError("Enrollment token required for initial sensor registration")

        res = self._http_post("/api/v1/enterprise/sensors/register", {
            "enrollment_token": self.enrollment_token,
            "hostname": platform.node(),
            "interface": self.interface,
            "os": platform.platform(),
        })
        self.sensor_id = res["sensor_id"]
        self.tenant_id = res["tenant_id"]
        self.site_id = res["site_id"]
        self.api_key = res["api_key"]
        self.state_file.write_text(json.dumps({
            "sensor_id": self.sensor_id,
            "tenant_id": self.tenant_id,
            "site_id": self.site_id,
            "api_key": self.api_key,
        }, indent=2), encoding="utf-8")
        logger.info(f"Registered sensor {self.sensor_id} for tenant={self.tenant_id}, site={self.site_id}")
        return True

    def _on_flow(self, flow: Dict[str, Any]) -> None:
        self.bytes_observed += int(flow.get("bytes_out", 0)) + int(flow.get("bytes_in", 0))
        with self._batch_lock:
            self._pending_batch.append(flow)

    def _flush_loop(self) -> None:
        while self._running:
            time.sleep(1.5)
            batch: List[Dict[str, Any]] = []
            with self._batch_lock:
                if self._pending_batch:
                    batch = self._pending_batch[:128]
                    self._pending_batch = self._pending_batch[128:]

            # Drain any offline SQLite backlog first
            queued = self.queue.dequeue_batch(limit=128)
            combined = queued + batch
            if not combined or not self.sensor_id:
                continue

            try:
                self._http_post(f"/api/v1/enterprise/sensors/{self.sensor_id}/ingest", {"flows": combined}, compress=True)
                self.flows_sent += len(combined)
            except Exception as exc:
                logger.warning(f"Console unreachable ({exc}); buffering {len(combined)} flows to SQLite queue")
                self.queue.enqueue_batch(combined)

    def _heartbeat_loop(self) -> None:
        while self._running:
            time.sleep(10.0)
            if not self.sensor_id:
                continue
            try:
                import psutil
                cpu = psutil.cpu_percent()
                mem = psutil.virtual_memory().percent
            except Exception:
                cpu, mem = 0.0, 0.0
            try:
                resp = self._http_post(f"/api/v1/enterprise/sensors/{self.sensor_id}/heartbeat", {
                    "cpu_percent": cpu,
                    "memory_percent": mem,
                    "packet_drop_rate": 0.0,
                    "flows_sent": self.flows_sent,
                    "queued_offline": self.queue.count(),
                    "gbps_processed": round((self.bytes_observed * 8) / 1e9, 6),
                })
                for cmd in resp.get("commands", []):
                    self._execute_command(cmd)
            except Exception as exc:
                logger.debug(f"Heartbeat failed: {exc}")

    def _execute_command(self, cmd: Dict[str, Any]) -> None:
        ctype = cmd.get("type")
        if ctype == "quarantine_ip":
            ip = cmd.get("ip")
            if self.dry_run_quarantine:
                logger.info(f"[SENSOR DRY-RUN] Quarantine IP {ip}")
            else:
                subprocess.run(["iptables", "-I", "FORWARD", "-s", ip, "-j", "DROP"], check=False)
        elif ctype == "slice_pcap":
            alert_id = cmd.get("alert_id", f"edge-{int(time.time())}")
            target_ip = cmd.get("ip", "0.0.0.0")
            pcap_path = self.pcap_slicer.slice_for_alert(alert_id, target_ip, time.time(), self.packet_ring)
            logger.info(f"Edge PCAP slice saved to {pcap_path}")

    def start(self) -> None:
        self.register()
        self._running = True
        self.af_collector = AFPacketCollector(
            interface=self.interface,
            aggregator=self.aggregator,
            packet_ring=self.packet_ring,
        )
        if not self.af_collector.start():
            self.kernel_collector = LiveKernelSocketCollector(
                on_flow_ready=self._on_flow,
                interface=self.interface,
            )
            self.kernel_collector.start()

        threading.Thread(target=self._flush_loop, daemon=True, name="SensorFlush").start()
        threading.Thread(target=self._heartbeat_loop, daemon=True, name="SensorHeartbeat").start()
        logger.info(f"EdgeSensorAgent active on {self.interface} -> {self.console_url}")

    def stop(self) -> None:
        self._running = False
        if self.af_collector:
            self.af_collector.stop()
        if self.kernel_collector:
            self.kernel_collector.stop()
        self.queue.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Commercial NDR Edge Sensor Agent")
    parser.add_argument("--console-url", default=os.getenv("NDR_CONSOLE_URL", "http://localhost:8000"))
    parser.add_argument("--token", default=os.getenv("NDR_ENROLLMENT_TOKEN"))
    parser.add_argument("--interface", default=os.getenv("NDR_INTERFACE", "auto"))
    args = parser.parse_args()

    agent = EdgeSensorAgent(console_url=args.console_url, enrollment_token=args.token, interface=args.interface)
    agent.start()
    stop_flag = False

    def _sig(*_a):
        global stop_flag
        stop_flag = True

    signal.signal(signal.SIGINT, _sig)
    signal.signal(signal.SIGTERM, _sig)
    while not stop_flag:
        time.sleep(1.0)
    agent.stop()
