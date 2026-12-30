"""
Multi-Tenant Real-Time Live NDR Engine.

Enforces strict tenant isolation (tenant_id, site_id, sensor_id) across:
- Per-tenant stream partitions (ndr:stream:{tenant_id}:flows)
- Stage 1: Threat Intel IOC / JA4 + fast statistical triage
- Stage 2: Existing HybridCnnBiLstmAttention via EnterpriseInferenceRouter
- Stage 3: Per-tenant EntityRiskEngine (C2 Beaconing, Lateral Movement, Port Scan, Data Exfiltration -> MITRE ATT&CK)
- License metering & entitlement checks (SOAR, PCAP Forensics, SIEM Export)
- Remote sensor command queues (quarantine_ip, slice_pcap)
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections import defaultdict, deque
from typing import Any, Deque, Dict, List, Optional, Set

from fastapi import WebSocket

from correlation.entityRiskEngine import EntityRiskEngine
from integrations.siemExporters import SIEMIntegrationService
from licensing.licenseManager import LicenseManager
from pipelines.enterpriseInferenceRouter import EnterpriseInferenceRouter
from response.soarEngine import SOAREngine
from services.baseService import BaseService
from tenancy.tenantManager import TenantManager

logger = logging.getLogger(__name__)


class TenantWorkspace:
    """Isolated runtime state for a single customer tenant."""

    def __init__(self, tenant_id: str) -> None:
        self.tenant_id = tenant_id
        self.correlator = EntityRiskEngine()
        self.correlator.start()
        self.soar = SOAREngine()
        self.soar.start()
        self.recent_alerts: Deque[Dict[str, Any]] = deque(maxlen=500)
        self.recent_flows: Deque[Dict[str, Any]] = deque(maxlen=2000)
        self.sensors: Dict[str, Dict[str, Any]] = {}
        self.sensor_commands: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self.ws_connections: Set[WebSocket] = set()


class LiveNDREngine(BaseService):
    """Commercial Multi-Tenant NDR Orchestrator."""

    def __init__(self) -> None:
        super().__init__("LiveNDREngine", {})
        self.tenant_manager = TenantManager()
        self.license_manager = LicenseManager()
        self.router = EnterpriseInferenceRouter()
        self.siem = SIEMIntegrationService()
        self._workspaces: Dict[str, TenantWorkspace] = {}

    def _onStart(self) -> None:
        self.router.start()
        self.siem.start()
        for tid in self.tenant_manager.tenants:
            self.get_workspace(tid)

    def _onStop(self) -> None:
        self.siem.stop()
        self.router.stop()
        for ws in self._workspaces.values():
            ws.soar.stop()
            ws.correlator.stop()

    def process(self, data: Any) -> Any:
        return data

    def get_workspace(self, tenant_id: str) -> TenantWorkspace:
        if tenant_id not in self._workspaces:
            self._workspaces[tenant_id] = TenantWorkspace(tenant_id)
        return self._workspaces[tenant_id]

    def register_sensor(self, enrollment_token: str, hostname: str, interface: str, os_info: str) -> Dict[str, Any]:
        et = self.tenant_manager.consume_enrollment_token(enrollment_token)
        if not et:
            raise ValueError("Invalid, expired, or already used enrollment token")

        ws = self.get_workspace(et.tenant_id)
        if not self.license_manager.can_register_sensor(et.tenant_id, len(ws.sensors)):
            raise PermissionError(f"Tenant '{et.tenant_id}' reached licensed max_sensors quota")

        sensor_id = f"sns-{uuid.uuid4().hex[:10]}"
        api_key = self.tenant_manager.issue_sensor_api_key(et.tenant_id, et.site_id, sensor_id)
        ws.sensors[sensor_id] = {
            "sensor_id": sensor_id,
            "tenant_id": et.tenant_id,
            "site_id": et.site_id,
            "hostname": hostname,
            "interface": interface,
            "os": os_info,
            "status": "online",
            "registered_at": time.time(),
            "last_heartbeat": time.time(),
            "cpu_percent": 0.0,
            "memory_percent": 0.0,
            "packet_drop_rate": 0.0,
            "flows_sent": 0,
            "queued_offline": 0,
            "gbps_processed": 0.0,
        }
        return {"sensor_id": sensor_id, "tenant_id": et.tenant_id, "site_id": et.site_id, "api_key": api_key}

    def record_heartbeat(self, sensor_id: str, tenant_id: str, metrics: Dict[str, Any]) -> List[Dict[str, Any]]:
        ws = self.get_workspace(tenant_id)
        if sensor_id in ws.sensors:
            ws.sensors[sensor_id].update({
                "status": "online",
                "last_heartbeat": time.time(),
                "cpu_percent": metrics.get("cpu_percent", 0.0),
                "memory_percent": metrics.get("memory_percent", 0.0),
                "packet_drop_rate": metrics.get("packet_drop_rate", 0.0),
                "flows_sent": metrics.get("flows_sent", 0),
                "queued_offline": metrics.get("queued_offline", 0),
                "gbps_processed": metrics.get("gbps_processed", 0.0),
            })
        cmds = list(ws.sensor_commands.get(sensor_id, []))
        ws.sensor_commands[sensor_id].clear()
        return cmds

    def queue_sensor_command(self, tenant_id: str, command: Dict[str, Any], sensor_id: Optional[str] = None) -> int:
        ws = self.get_workspace(tenant_id)
        targets = [sensor_id] if sensor_id else list(ws.sensors.keys())
        for sid in targets:
            ws.sensor_commands[sid].append(command)
        return len(targets)

    async def ingest_sensor_batch(
        self,
        tenant_id: str,
        site_id: str,
        sensor_id: str,
        flows: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        if not self.isRunning:
            self.start()
        ws = self.get_workspace(tenant_id)
        total_bytes = sum(int(f.get("bytes_out", 0)) + int(f.get("bytes_in", 0)) for f in flows)
        self.license_manager.record_usage(tenant_id, len(flows), total_bytes, active_sensors=max(1, len(ws.sensors)))

        preds = self.router.route_batch(flows) if flows else []
        alerts_generated: List[Dict[str, Any]] = []

        for flow, pred in zip(flows, preds):
            corr = ws.correlator.consume_prediction(flow, pred)
            risk_score = float(corr["instant_risk"])
            severity = (
                "critical" if risk_score >= 90.0 else
                "high" if risk_score >= 75.0 else
                "medium" if risk_score >= 50.0 else
                "low"
            )
            mitre_ids = sorted({
                t["technique_id"]
                for m in corr.get("mitre_mappings", [])
                for t in m.get("techniques", [])
            })
            alert = {
                "alert_id": f"alt-{uuid.uuid4().hex[:10]}",
                "tenant_id": tenant_id,
                "site_id": site_id,
                "sensor_id": sensor_id,
                "timestamp": float(flow.get("timestamp") or time.time()),
                "flow_id": flow.get("flow_id"),
                "src_ip": flow.get("src_ip"),
                "dst_ip": flow.get("dst_ip"),
                "dst_port": flow.get("dst_port", 0),
                "protocol": flow.get("protocol", "TCP"),
                "threat_class": pred.get("threat_class", "Normal"),
                "risk_score": risk_score,
                "suspicious_score": pred.get("suspicious_score", risk_score),
                "host_risk_score": corr["host_risk_score"],
                "severity": severity,
                "mitre_techniques": mitre_ids,
                "behavioral_detections": corr["behavioral_detections"],
                "shap_features": pred.get("shap_features") or {},
                "attention_weights": pred.get("attention_weights"),
                "ja4": (flow.get("tls_info") or {}).get("ja4"),
                "sni": (flow.get("tls_info") or {}).get("sni"),
            }
            ws.recent_flows.appendleft(alert)

            if risk_score >= 40.0 or corr["behavioral_detections"] or pred.get("ioc_matches"):
                if self.license_manager.is_module_enabled(tenant_id, "soar"):
                    act = ws.soar.evaluate_alert(alert, flow=flow)
                    if act:
                        alert["soar_action"] = act.to_dict()
                        if act.status == "executed" and act.action_type == "auto_block":
                            ws.correlator.set_quarantined(act.target_ip, True)
                            self.queue_sensor_command(tenant_id, {"type": "quarantine_ip", "ip": act.target_ip}, sensor_id)
                if severity in ("high", "critical") and self.license_manager.is_module_enabled(tenant_id, "pcap_forensics"):
                    self.queue_sensor_command(tenant_id, {"type": "slice_pcap", "alert_id": alert["alert_id"], "ip": alert["src_ip"]}, sensor_id)
                if self.license_manager.is_module_enabled(tenant_id, "siem_export"):
                    self.siem.export_alert(alert)

                ws.recent_alerts.appendleft(alert)
                alerts_generated.append(alert)
                await self._broadcast_tenant(ws, {"type": "alert", "data": alert})

        return {"ingested": len(flows), "alerts_generated": len(alerts_generated)}

    @staticmethod
    async def _broadcast_tenant(ws: TenantWorkspace, payload: Dict[str, Any]) -> None:
        dead: List[WebSocket] = []
        for sock in list(ws.ws_connections):
            try:
                await sock.send_json(payload)
            except Exception:
                dead.append(sock)
        for sock in dead:
            ws.ws_connections.discard(sock)
