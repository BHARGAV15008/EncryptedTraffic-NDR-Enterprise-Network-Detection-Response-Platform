"""
SOC & NDR API Routes (WebSockets, Asset Risk, MITRE ATT&CK, Topology, SOAR, PCAP).

Mounted into api/threat_detection_api.py to power the React SOC Dashboard
and autonomous NDR workflows.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import shutil
import tempfile
import threading
import time
import uuid
from collections import deque
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Set

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel

from correlation.assetIdentityEngine import AssetIdentityEngine
from correlation.entityRiskEngine import EntityRiskEngine
from correlation.noiseSuppressor import NoiseSuppressor
from correlation.shadowAiDetector import ShadowAiDetector
from dataLoaders.streaming.multiFormatCaptureAnalyzer import MultiFormatCaptureAnalyzer, distinguish_traffic_category
from dataLoaders.streaming.packetIngestor import (
    AFPacketCollector,
    LiveKernelSocketCollector,
    detect_default_interface,
    detect_gateway_interfaces,
)
from dataLoaders.streaming.streamingPipeline import StreamingIngestionService
from features.encryptedAudit.cryptoPostureAuditor import CryptoPostureAuditor
from features.featureEngineering.ja_fingerprinter import JAFingerprinter
from integrations.siemExporters import SIEMIntegrationService
from pipelines.enterpriseInferenceRouter import EnterpriseInferenceRouter
from response.soarEngine import SOAREngine, SmartPCAPSlicer
from response.threatIntelService import ThreatIntelService

logger = logging.getLogger(__name__)

router = APIRouter(tags=["SOC & NDR"])


class QuarantineRequest(BaseModel):
    ip: str
    reason: str = "Manual SOC quarantine"
    analyst: str = "soc-analyst"


class PlaybookApprovalRequest(BaseModel):
    approve: bool = True
    analyst: str = "soc-analyst"


class AlertStreamHub:
    """Manages active WebSocket connections for real-time alert broadcasting."""

    def __init__(self) -> None:
        self._connections: Set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        async with self._lock:
            self._connections.add(ws)

    async def disconnect(self, ws: WebSocket) -> None:
        async with self._lock:
            self._connections.discard(ws)

    async def broadcast(self, message: Dict[str, Any]) -> None:
        async with self._lock:
            targets = list(self._connections)
        dead: List[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                for ws in dead:
                    self._connections.discard(ws)


class NDRRuntime:
    """Singleton coordinator for all NDR services."""

    def __init__(self) -> None:
        self.streaming = StreamingIngestionService()
        self.router = EnterpriseInferenceRouter()
        self.threat_intel = ThreatIntelService()
        self.correlator = EntityRiskEngine()
        self.soar = SOAREngine(ring_buffer=self.streaming.packet_ring)
        self.siem = SIEMIntegrationService()
        self.ja_fingerprinter = JAFingerprinter()
        self.crypto_auditor = CryptoPostureAuditor()
        self.shadow_ai = ShadowAiDetector()
        self.identity_engine = AssetIdentityEngine()
        self.noise_suppressor = NoiseSuppressor()
        self.ws_hub = AlertStreamHub()
        self.recent_alerts: Deque[Dict[str, Any]] = deque(maxlen=1000)
        self.recent_flows: Deque[Dict[str, Any]] = deque(maxlen=5000)
        self.live_kernel_collector: Optional[LiveKernelSocketCollector] = None
        self._bg_stop = threading.Event()
        self._bg_thread: Optional[threading.Thread] = None
        self._started = False

    def start(self) -> None:
        if self._started:
            return
        self.threat_intel.start()
        self.router.start()
        self.correlator.start()
        self.soar.start()
        self.siem.start()
        try:
            self.streaming.start()
            if self.streaming.aggregator:
                self.streaming.aggregator.on_flow_ready = lambda flow: self.process_flow_sync(flow)
            if not (self.streaming.af_collector and self.streaming.af_collector._running):
                self.live_kernel_collector = LiveKernelSocketCollector(
                    on_flow_ready=lambda flow: self.process_flow_sync(flow),
                    interface="auto",
                )
                self.live_kernel_collector.start()
        except Exception as exc:
            logger.warning(f"Streaming service started in degraded mode: {exc}")

        self._bg_stop.clear()
        self._bg_thread = threading.Thread(target=self._background_analyzer_loop, daemon=True, name="NDRBackgroundAnalyzer")
        self._bg_thread.start()
        self._started = True

    def _background_analyzer_loop(self) -> None:
        """Continuously flushes expired flows and maintains live background telemetry."""
        while not self._bg_stop.is_set():
            try:
                if self.streaming.aggregator:
                    self.streaming.aggregator.flush_expired()
            except Exception as exc:
                logger.debug(f"Background flush error: {exc}")
            self._bg_stop.wait(5.0)

    def stop(self) -> None:
        if not self._started:
            return
        self._bg_stop.set()
        if self._bg_thread and self._bg_thread.is_alive():
            self._bg_thread.join(timeout=2.0)
        if self.live_kernel_collector:
            self.live_kernel_collector.stop()
        self.streaming.stop()
        self.siem.stop()
        self.soar.stop()
        self.correlator.stop()
        self.router.stop()
        self.threat_intel.stop()
        self._started = False

    def process_flow_sync(
        self,
        flow: Dict[str, Any],
        ml_prediction: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Run full NDR pipeline (JA4 -> Threat Intel -> Correlation -> SOAR -> SIEM)."""
        if not self._started:
            self.start()

        # 1. JA3/JA3S/JA4 TLS Fingerprinting + PQC/Crypto Audit + Passive Identity
        ja_res = self.ja_fingerprinter.extract_from_flow_dict(flow)
        tls_info = flow.setdefault("tls_info", {})
        if ja_res.ja3 and "ja3" not in tls_info:
            tls_info["ja3"] = ja_res.ja3
        if ja_res.ja4 and "ja4" not in tls_info:
            tls_info["ja4"] = ja_res.ja4
        if ja_res.sni and "sni" not in tls_info:
            tls_info["sni"] = ja_res.sni

        ident = self.identity_engine.infer_role_from_flow(flow)
        crypto_res = self.crypto_auditor.audit_flow(flow)
        shadow_hit = self.shadow_ai.analyze(flow)

        # 2. Tiered Inference Router (Stage 1 Triage + Stage 2 Existing Model) & Threat Intel
        if ml_prediction is None:
            routed = self.router.route_batch([flow])
            ml_pred = dict(routed[0]) if routed else {}
        else:
            ml_pred = dict(ml_prediction)

        if shadow_hit:
            ml_pred["threat_class"] = "Exfiltration"
            ml_pred["threat_score"] = max(float(ml_pred.get("threat_score", 0.0)), shadow_hit.confidence)
        if crypto_res.get("quic_ech", {}).get("suspicious_ech_c2"):
            ml_pred["threat_score"] = max(float(ml_pred.get("threat_score", 0.0)), 0.78)
            if ml_pred.get("threat_class", "Normal") == "Normal":
                ml_pred["threat_class"] = "Malware"

        ti_res = self.threat_intel.enrich_flow(flow)
        if ti_res["ioc_hit"]:
            base_score = float(ml_pred.get("threat_score", 0.0))
            ml_pred["threat_score"] = min(1.0, max(base_score, 0.85))
            if ml_pred.get("threat_class", "Normal") == "Normal":
                ml_pred["threat_class"] = "Malware"
            ml_pred["confidence"] = max(float(ml_pred.get("confidence", 0.0)), 0.92)

        # 3. Entity Correlation & MITRE ATT&CK Mapping + False-Positive Suppression
        corr = self.correlator.consume_prediction(flow, ml_pred)
        sup_res = self.noise_suppressor.evaluate_suppression(
            flow,
            float(corr["instant_risk"]),
            asset_role=ident.role if ident else None,
        )
        corr["instant_risk"] = sup_res["adjusted_risk"]

        alert_id = f"alt-{uuid.uuid4().hex[:10]}"
        mitre_ids = sorted({
            t["technique_id"]
            for m in corr.get("mitre_mappings", [])
            for t in m.get("techniques", [])
        })
        instant_risk = float(corr["instant_risk"])
        alert_severity = (
            "critical" if instant_risk >= 90.0 else
            "high" if instant_risk >= 75.0 else
            "medium" if instant_risk >= 50.0 else
            "low"
        )
        alert_record = {
            "alert_id": alert_id,
            "timestamp": float(flow.get("timestamp") or time.time()),
            "flow_id": flow.get("flow_id"),
            "src_ip": flow.get("src_ip"),
            "dst_ip": flow.get("dst_ip"),
            "dst_port": flow.get("dst_port", 0),
            "protocol": flow.get("protocol", "TCP"),
            "threat_class": ml_pred.get("threat_class", "Normal"),
            "risk_score": instant_risk,
            "suspicious_score": float(ml_pred.get("suspicious_score", instant_risk)),
            "anomaly_reasons": ml_pred.get("anomaly_reasons") or [],
            "host_risk_score": corr["host_risk_score"],
            "severity": alert_severity,
            "mitre_techniques": mitre_ids,
            "behavioral_detections": corr["behavioral_detections"],
            "ioc_matches": ti_res["matches"],
            "ja4": tls_info.get("ja4"),
            "sni": tls_info.get("sni"),
            "username": ident.username if ident else "",
            "hostname": ident.hostname if ident else "",
            "asset_role": ident.role if ident else "Workstation",
            "pqc_score": crypto_res["host_pqc_score"],
            "shadow_ai": bool(shadow_hit),
            "shap_features": ml_pred.get("shap_features") or {},
            "attention_weights": ml_pred.get("attention_weights"),
            "pcap_available": False,
        }

        # 4. SOAR Evaluation & Smart PCAP Slicing
        action = self.soar.evaluate_alert(alert_record, flow=flow)
        if action:
            alert_record["soar_action"] = action.to_dict()
            alert_record["pcap_available"] = bool(action.pcap_path)
            if action.status == "executed" and action.action_type == "auto_block":
                self.correlator.set_quarantined(action.target_ip, True)

        # 5. Record Argus-style flow telemetry & SIEM Export for notable events
        pkts = flow.get("packets") or []
        bytes_out = int(flow.get("bytes_out", 0) or sum(int(p.get("size", 0)) for p in pkts if p.get("direction") == "client_to_server"))
        bytes_in = int(flow.get("bytes_in", 0) or sum(int(p.get("size", 0)) for p in pkts if p.get("direction") != "client_to_server"))
        traffic_cat = flow.get("traffic_category") or distinguish_traffic_category(
            flow, str((flow.get("metadata") or {}).get("raw_label", ""))
        )
        raw_hex = SmartPCAPSlicer._synthesize_frame(
            str(flow.get("src_ip") or "0.0.0.0"),
            str(flow.get("dst_ip") or "0.0.0.0"),
            int(flow.get("src_port") or 0),
            int(flow.get("dst_port") or 0),
            max(24, min(128, bytes_out or 64)),
            protocol=str(flow.get("protocol") or "TCP"),
        ).hex()
        flow_record = {
            **alert_record,
            "src_port": flow.get("src_port", 0),
            "bytes_out": bytes_out,
            "bytes_in": bytes_in,
            "packet_count": len(pkts),
            "traffic_category": traffic_cat,
            "ja3": tls_info.get("ja3"),
            "tls_version": tls_info.get("tls_version"),
            "source_format": (flow.get("metadata") or {}).get("source_format", "live"),
            "packets_preview": pkts[:12],
            "raw_hex": raw_hex,
        }
        self.recent_flows.appendleft(flow_record)

        if corr["instant_risk"] >= 40.0 or corr["behavioral_detections"] or ti_res["ioc_hit"]:
            self.recent_alerts.appendleft(alert_record)
            self.siem.export_alert(alert_record)

        return flow_record

    async def process_flow(
        self,
        flow: Dict[str, Any],
        ml_prediction: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        flow_record = self.process_flow_sync(flow, ml_prediction)
        await self.ws_hub.broadcast({"type": "flow", "data": flow_record})
        if flow_record["risk_score"] >= 40.0 or flow_record["behavioral_detections"] or flow_record["ioc_matches"]:
            await self.ws_hub.broadcast({"type": "alert", "data": flow_record})
        return flow_record


ndr_runtime = NDRRuntime()


@router.websocket("/ws/alerts")
async def websocket_alerts(websocket: WebSocket) -> None:
    await ndr_runtime.ws_hub.connect(websocket)
    try:
        await websocket.send_json({
            "type": "snapshot",
            "data": list(ndr_runtime.recent_alerts)[:25],
        })
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await ndr_runtime.ws_hub.disconnect(websocket)
    except Exception:
        await ndr_runtime.ws_hub.disconnect(websocket)


@router.get("/api/v1/soc/overview")
async def get_soc_overview() -> Dict[str, Any]:
    if not ndr_runtime._started:
        ndr_runtime.start()
    leaderboard = ndr_runtime.correlator.get_risk_leaderboard(limit=100)
    quarantined = sum(1 for h in leaderboard if h.get("quarantined"))
    critical = sum(1 for h in leaderboard if h.get("risk_level") == "critical")
    high = sum(1 for h in leaderboard if h.get("risk_level") == "high")
    return {
        "total_hosts": len(leaderboard),
        "critical_hosts": critical,
        "high_risk_hosts": high,
        "quarantined_hosts": quarantined,
        "total_alerts": len(ndr_runtime.recent_alerts),
        "total_flows": len(ndr_runtime.recent_flows),
        "pending_playbooks": len(ndr_runtime.soar.list_actions(status="pending")),
        "siem_exported": ndr_runtime.siem.exported_count,
        "packets_buffered": len(ndr_runtime.streaming.packet_ring),
    }


@router.get("/api/v1/soc/alerts")
async def get_soc_alerts(limit: int = 50) -> Dict[str, Any]:
    return {"alerts": list(ndr_runtime.recent_alerts)[:limit]}


@router.get("/api/v1/soc/flows")
async def get_soc_flows(limit: int = 500) -> Dict[str, Any]:
    """Argus-style live flow telemetry table (benign + malicious, with traffic categories & JA3/JA4)."""
    items = list(ndr_runtime.recent_flows)
    return {"total": len(items), "flows": items if limit <= 0 else items[:limit]}


@router.get("/api/v1/soc/packets")
async def get_live_packets(limit: int = 500) -> Dict[str, Any]:
    """Wireshark-style live packet stream from ring buffer or recent flows."""
    ring = ndr_runtime.streaming.packet_ring
    with ring._lock:
        raw_pkts = list(ring._buffer)[-limit:] if limit > 0 else list(ring._buffer)
    if raw_pkts:
        packets = [
            {
                "timestamp": p.timestamp,
                "src_ip": p.src_ip,
                "dst_ip": p.dst_ip,
                "src_port": p.src_port,
                "dst_port": p.dst_port,
                "protocol": p.protocol,
                "length": p.size,
                "info": f"{p.protocol} {p.src_port} -> {p.dst_port} Len={p.size}",
                "raw_hex": (
                    p.raw_frame[:256].hex()
                    if getattr(p, "raw_frame", None)
                    else SmartPCAPSlicer._synthesize_frame(
                        p.src_ip,
                        p.dst_ip,
                        p.src_port,
                        p.dst_port,
                        max(24, min(128, int(p.size or 64))),
                        protocol=str(p.protocol or "TCP"),
                    ).hex()
                ),
            }
            for p in reversed(raw_pkts)
        ]
        return {"source": "af_packet_ring", "packets": packets}

    # Synthesize packet view from recent flows when AF_PACKET is not capturing
    packets = []
    cap = limit if limit > 0 else 2000
    for f in list(ndr_runtime.recent_flows):
        for p in f.get("packets_preview", [])[:3]:
            pkt_src = f["src_ip"] if p.get("direction", "client_to_server") == "client_to_server" else f["dst_ip"]
            pkt_dst = f["dst_ip"] if p.get("direction", "client_to_server") == "client_to_server" else f["src_ip"]
            pkt_len = int(p.get("size", 64) or 64)
            packets.append({
                "flow_ref": f,
                "timestamp": p.get("timestamp", f["timestamp"]),
                "src_ip": pkt_src,
                "dst_ip": pkt_dst,
                "src_port": f.get("src_port", 0),
                "dst_port": f.get("dst_port", 0),
                "protocol": f.get("protocol", "TCP"),
                "length": pkt_len,
                "traffic_category": f.get("traffic_category", "Encrypted"),
                "ja4": f.get("ja4"),
                "sni": f.get("sni"),
                "raw_hex": f.get("raw_hex") or SmartPCAPSlicer._synthesize_frame(
                    str(pkt_src or "0.0.0.0"),
                    str(pkt_dst or "0.0.0.0"),
                    int(f.get("src_port", 0) or 0),
                    int(f.get("dst_port", 0) or 0),
                    max(24, min(128, pkt_len)),
                    protocol=str(f.get("protocol") or "TCP"),
                ).hex(),
                "info": f"{f.get('traffic_category', 'Flow')} | {f.get('threat_class', 'Normal')} | Risk={f.get('risk_score', 0)}",
            })
            if len(packets) >= cap:
                break
        if len(packets) >= cap:
            break
    return {"source": "flow_stream", "packets": packets}


@router.get("/api/v1/soc/assets")
async def get_asset_leaderboard(limit: int = 25) -> Dict[str, Any]:
    from evaluation.explainability.narrativeGenerator import build_suspicious_reasons_breakdown

    assets = ndr_runtime.correlator.get_risk_leaderboard(limit=limit)
    posture = ndr_runtime.crypto_auditor.get_posture_summary()
    crypto_by_ip = {h["ip"]: h for h in posture.get("hosts", []) if h.get("ip")}
    shadow_events = ndr_runtime.shadow_ai.get_summary().get("events", [])
    for asset in assets:
        ip = asset.get("ip")
        if ip in crypto_by_ip or any(e.get("src_ip") == ip for e in shadow_events):
            tl = ndr_runtime.correlator.get_host_timeline(ip, limit=15)
            asset["suspicious_reasons"] = build_suspicious_reasons_breakdown(
                asset,
                tl,
                extra_context={
                    "crypto_host": crypto_by_ip.get(ip),
                    "shadow_ai_events": [e for e in shadow_events if e.get("src_ip") == ip],
                },
            )
    return {
        "assets": assets,
        "subnets": ndr_runtime.correlator.get_subnet_summary(),
    }


@router.get("/api/v1/soc/assets/{ip}/timeline")
async def get_asset_timeline(ip: str, limit: int = 50) -> Dict[str, Any]:
    return {"ip": ip, "timeline": ndr_runtime.correlator.get_host_timeline(ip, limit=limit)}


@router.get("/api/v1/soc/narratives/{ip}")
async def get_incident_narrative(ip: str) -> Dict[str, Any]:
    posture = ndr_runtime.crypto_auditor.get_posture_summary()
    crypto_host = next((h for h in posture.get("hosts", []) if h.get("ip") == ip), None)
    shadow_events = [
        e for e in ndr_runtime.shadow_ai.get_summary().get("events", [])
        if e.get("src_ip") == ip
    ]
    return ndr_runtime.correlator.generate_incident_narrative(
        ip,
        extra_context={"crypto_host": crypto_host, "shadow_ai_events": shadow_events},
    )


@router.get("/api/v1/soc/topology")
async def get_network_topology(limit: int = 150) -> Dict[str, Any]:
    return ndr_runtime.correlator.get_topology_graph(limit=limit)


@router.get("/api/v1/soc/mitre")
async def get_mitre_stats() -> Dict[str, Any]:
    return {"techniques": ndr_runtime.correlator.get_mitre_stats()}


@router.get("/api/v1/soc/pcap/{alert_id}")
async def download_alert_pcap(alert_id: str) -> FileResponse:
    pcap_path = ndr_runtime.soar.get_pcap_path(alert_id)
    if not pcap_path or not Path(pcap_path).exists():
        raise HTTPException(status_code=404, detail=f"PCAP slice not found for alert {alert_id}")
    return FileResponse(path=pcap_path, media_type="application/vnd.tcpdump.pcap", filename=f"{alert_id}.pcap")


@router.get("/api/v1/soc/playbooks")
async def list_playbooks(status: Optional[str] = None) -> Dict[str, Any]:
    return {"actions": ndr_runtime.soar.list_actions(status=status)}


@router.post("/api/v1/soc/playbooks/{action_id}/approve")
async def approve_playbook_action(action_id: str, req: PlaybookApprovalRequest) -> Dict[str, Any]:
    try:
        action = ndr_runtime.soar.approve_action(action_id, analyst=req.analyst, approve=req.approve)
        if action.status == "approved":
            ndr_runtime.correlator.set_quarantined(action.target_ip, True)
        return {"action": action.to_dict()}
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Action {action_id} not found")


@router.post("/api/v1/soc/quarantine")
async def quarantine_host(req: QuarantineRequest) -> Dict[str, Any]:
    action = ndr_runtime.soar.quarantine_ip(req.ip, analyst=req.analyst, reason=req.reason)
    ndr_runtime.correlator.set_quarantined(req.ip, True)
    await ndr_runtime.ws_hub.broadcast({"type": "quarantine", "data": action.to_dict()})
    return {"action": action.to_dict()}


@router.post("/api/v1/soc/ingest")
async def ingest_flow_event(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Ingest a flow event (with optional pre-computed ml_prediction) into the NDR correlation pipeline."""
    ml_pred = payload.pop("ml_prediction", None)
    alert = await ndr_runtime.process_flow(payload, ml_pred)
    return {"status": "processed", "alert": alert}


class CaptureStartRequest(BaseModel):
    interface: str = "auto"
    subnet_filter: Optional[str] = None


class AnalyzeFileRequest(BaseModel):
    file_path: str
    max_records: int = 0  # 0 = entire file
    ingest_to_soc: bool = True


@router.get("/api/v1/soc/capture/status")
async def get_capture_status() -> Dict[str, Any]:
    af = ndr_runtime.streaming.af_collector
    nf = ndr_runtime.streaming.netflow_collector
    lk = ndr_runtime.live_kernel_collector
    af_active = bool(af and af._running)
    lk_active = bool(lk and lk._running)
    return {
        "available_interfaces": detect_gateway_interfaces(),
        "default_gateway_interface": detect_default_interface(),
        "af_packet_active": af_active or lk_active,
        "capture_backend": "af_packet" if af_active else ("live_kernel_sockets" if lk_active else "standby"),
        "af_packet_interface": af.interface if af else detect_default_interface(),
        "packets_captured": (af.packets_captured if af else 0) + (lk.flows_captured if lk else 0),
        "netflow_records": nf.records_parsed if nf else 0,
        "packets_buffered": len(ndr_runtime.streaming.packet_ring),
        "flows_published": ndr_runtime.streaming.producer.published_count if ndr_runtime.streaming.producer else 0,
    }


@router.post("/api/v1/soc/capture/start")
async def start_gateway_capture(req: CaptureStartRequest) -> Dict[str, Any]:
    if not ndr_runtime._started:
        ndr_runtime.start()
    if ndr_runtime.streaming.af_collector:
        ndr_runtime.streaming.af_collector.stop()
    if ndr_runtime.live_kernel_collector:
        ndr_runtime.live_kernel_collector.stop()

    # Wire FlowAggregator -> ndr_runtime.process_flow_sync so live captured flows enter SOC
    if ndr_runtime.streaming.aggregator:
        ndr_runtime.streaming.aggregator.on_flow_ready = lambda flow: ndr_runtime.process_flow_sync(flow)

    ndr_runtime.streaming.af_collector = AFPacketCollector(
        interface=req.interface,
        aggregator=ndr_runtime.streaming.aggregator,
        packet_ring=ndr_runtime.streaming.packet_ring,
    )
    started_af = ndr_runtime.streaming.af_collector.start()
    if started_af:
        return {
            "started": True,
            "backend": "af_packet",
            "interface": ndr_runtime.streaming.af_collector.interface,
            "note": f"Raw AF_PACKET capture active on {ndr_runtime.streaming.af_collector.interface}",
        }

    # Zero-privilege live kernel socket capture (/proc/net/tcp + /proc/net/udp)
    ndr_runtime.live_kernel_collector = LiveKernelSocketCollector(
        on_flow_ready=lambda flow: ndr_runtime.process_flow_sync(flow),
        interface=req.interface,
        subnet_filter=req.subnet_filter,
    )
    started_lk = ndr_runtime.live_kernel_collector.start()
    return {
        "started": started_lk,
        "backend": "live_kernel_sockets" if started_lk else "none",
        "interface": ndr_runtime.streaming.af_collector.interface,
        "note": (
            f"Live kernel socket capture active on {ndr_runtime.streaming.af_collector.interface} (/proc/net/tcp+udp). "
            "For raw L2 frames, grant CAP_NET_RAW."
            if started_lk
            else "Capture unavailable."
        ),
    }


@router.post("/api/v1/soc/capture/stop")
async def stop_gateway_capture() -> Dict[str, Any]:
    if ndr_runtime.streaming.af_collector:
        ndr_runtime.streaming.af_collector.stop()
    if ndr_runtime.live_kernel_collector:
        ndr_runtime.live_kernel_collector.stop()
    return {"stopped": True}


@router.post("/api/v1/soc/reset")
async def reset_telemetry() -> Dict[str, Any]:
    """Clear all stored flows, alerts, host profiles, topology edges, and SOAR actions."""
    ndr_runtime.recent_alerts.clear()
    ndr_runtime.recent_flows.clear()
    ndr_runtime.correlator._profiles.clear()
    ndr_runtime.correlator._timelines.clear()
    ndr_runtime.correlator._edges.clear()
    ndr_runtime.correlator._mitre_counts.clear()
    ndr_runtime.soar.actions.clear()
    ndr_runtime.soar.pcap_index.clear()
    return {"status": "cleared"}


def _run_full_model_file_analysis(report: Dict[str, Any], ingest_to_soc: bool) -> Dict[str, Any]:
    """Run every parsed flow through EnterpriseInferenceRouter + EntityRiskEngine + ThreatIntel."""
    flows = report["flows"]
    if not ndr_runtime._started:
        ndr_runtime.start()

    routed_preds = ndr_runtime.router.route_batch(flows) if flows else []
    threat_counts: Dict[str, int] = {}
    suspicious_flows: List[Dict[str, Any]] = []
    suspicious_scores: List[float] = []
    benign_count = 0
    unidentified_count = 0

    for flow, model_pred in zip(flows, routed_preds):
        ds_pred = flow.get("ml_prediction") or {}
        ds_cls = ds_pred.get("threat_class", "Normal")
        m_cls = model_pred.get("threat_class", "Normal")

        # Combine dataset ground-truth (if known attack) with full model + behavioral prediction
        merged = dict(model_pred)
        if ds_cls not in ("Normal", "Unknown"):
            merged["threat_class"] = ds_cls
            merged["threat_score"] = max(float(model_pred.get("threat_score", 0.0)), float(ds_pred.get("threat_score", 0.0)))
        elif m_cls == "Unknown":
            merged["threat_class"] = "Unidentified Suspicious"

        susp_score = round(
            max(float(merged.get("suspicious_score", 0.0)), float(merged.get("threat_score", 0.0)) * 100.0),
            2,
        )
        merged["suspicious_score"] = susp_score

        if ingest_to_soc:
            rec = ndr_runtime.process_flow_sync(flow, merged)
            final_cls = rec["threat_class"]
            final_score = max(susp_score, float(rec["risk_score"]))
            reasons = list(dict.fromkeys((merged.get("anomaly_reasons") or []) + [b["detector_name"] for b in rec.get("behavioral_detections", [])]))
        else:
            final_cls = merged["threat_class"]
            final_score = susp_score
            reasons = merged.get("anomaly_reasons") or []

        if final_cls == "Normal" and final_score >= 40.0:
            final_cls = "Unidentified Suspicious"

        threat_counts[final_cls] = threat_counts.get(final_cls, 0) + 1
        suspicious_scores.append(final_score)

        if final_cls == "Unidentified Suspicious":
            unidentified_count += 1

        if final_cls != "Normal" or final_score >= 40.0:
            if len(suspicious_flows) < 150:
                suspicious_flows.append({
                    "flow_id": flow.get("flow_id"),
                    "src_ip": flow.get("src_ip"),
                    "src_port": flow.get("src_port", 0),
                    "dst_ip": flow.get("dst_ip"),
                    "dst_port": flow.get("dst_port", 0),
                    "protocol": flow.get("protocol", "TCP"),
                    "traffic_category": flow.get("traffic_category", "Encrypted"),
                    "threat_class": final_cls,
                    "risk_score": final_score,
                    "suspicious_score": final_score,
                    "raw_label": (flow.get("metadata") or {}).get("raw_label", ""),
                    "reason": ", ".join(reasons) if reasons else f"Detected {final_cls}",
                })
        else:
            benign_count += 1

    return {
        "flows_extracted": len(flows),
        "benign_flows": benign_count,
        "suspicious_flows_count": len(flows) - benign_count,
        "unidentified_suspicious_count": unidentified_count,
        "avg_suspicious_score": round(sum(suspicious_scores) / max(len(suspicious_scores), 1), 2),
        "max_suspicious_score": round(max(suspicious_scores, default=0.0), 2),
        "traffic_categories": report["traffic_categories"],
        "threat_breakdown": threat_counts,
        "suspicious_flows": suspicious_flows,
    }


@router.post("/api/v1/soc/analyze-file")
async def analyze_capture_file(req: AnalyzeFileRequest) -> Dict[str, Any]:
    """Analyze & distinguish PCAP, PCAPNG, CSV, ARFF, or JSONL traffic captures."""
    t0 = time.perf_counter()
    target_path = Path(req.file_path)
    if not target_path.is_absolute() and not target_path.exists():
        pkg_relative = Path(__file__).resolve().parent.parent / req.file_path
        if pkg_relative.exists():
            target_path = pkg_relative

    analyzer = MultiFormatCaptureAnalyzer()
    try:
        report = analyzer.analyze_file(target_path, max_records=req.max_records if req.max_records > 0 else None)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    summary = _run_full_model_file_analysis(report, req.ingest_to_soc)
    if req.ingest_to_soc:
        await ndr_runtime.ws_hub.broadcast({"type": "snapshot", "data": list(ndr_runtime.recent_alerts)[:25]})

    return {
        "file": report["file"],
        "detected_format": report["detected_format"],
        "ingested_to_soc": summary["flows_extracted"] if req.ingest_to_soc else 0,
        "processing_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        **summary,
    }


@router.post("/api/v1/soc/upload-analyze")
async def upload_and_analyze_capture(
    file: UploadFile = File(...),
    max_records: int = Form(0),
    ingest_to_soc: bool = Form(True),
) -> Dict[str, Any]:
    """Upload a PCAP, PCAPNG, CSV, ARFF, or JSONL capture file, distinguish traffic, and ingest into SOC."""
    t0 = time.perf_counter()
    suffix = Path(file.filename or "capture.pcap").suffix or ".pcap"
    tmp_dir = Path(tempfile.mkdtemp(prefix="ndr_upload_"))
    tmp_path = tmp_dir / f"upload{suffix}"
    try:
        with open(tmp_path, "wb") as out:
            shutil.copyfileobj(file.file, out)
        analyzer = MultiFormatCaptureAnalyzer()
        report = analyzer.analyze_file(tmp_path, max_records=max_records if max_records > 0 else None)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    summary = _run_full_model_file_analysis(report, ingest_to_soc)
    if ingest_to_soc:
        await ndr_runtime.ws_hub.broadcast({"type": "snapshot", "data": list(ndr_runtime.recent_alerts)[:25]})

    return {
        "filename": file.filename,
        "detected_format": report["detected_format"],
        "ingested_to_soc": summary["flows_extracted"] if ingest_to_soc else 0,
        "processing_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        **summary,
    }


# ----------------------------------------------------------------------------
# Gateway Network Configuration, Login & Company Profile
# ----------------------------------------------------------------------------
_PROFILE_PATH = Path(__file__).resolve().parent.parent / "configs" / "ndrConfigs" / "gateway_profile.json"


def _load_gateway_profile() -> Dict[str, Any]:
    defaults = {
        "company_name": "Acme Enterprise Security",
        "org_id": "ORG-NDR-001",
        "gateway_site": "HQ-Core-Gateway-01",
        "analyst_name": "SOC Lead",
        "soc_email": "soc@enterprise.local",
        "interface": detect_default_interface(),
        "capture_mode": "af_packet",
        "bpf_filter": "ip and (tcp or udp)",
        "ring_buffer_mb": 128,
        "netflow_port": 2055,
        "ipfix_port": 4739,
        "auto_block_threshold": ndr_runtime.soar.auto_block_threshold,
        "analyst_approval_threshold": ndr_runtime.soar.approval_threshold,
        "dry_run": ndr_runtime.soar.dry_run,
        "siem_cef_host": "127.0.0.1",
        "siem_cef_port": 514,
    }
    if _PROFILE_PATH.exists():
        try:
            saved = json.loads(_PROFILE_PATH.read_text(encoding="utf-8"))
            defaults.update(saved)
        except Exception:
            pass
    return defaults


class LoginRequest(BaseModel):
    username: str
    password: str
    company_name: Optional[str] = None
    gateway_site: Optional[str] = None


@router.post("/api/v1/soc/auth/login")
async def soc_login(req: LoginRequest) -> Dict[str, Any]:
    if not req.username.strip() or not req.password.strip():
        raise HTTPException(status_code=400, detail="Username and password are required")
    profile = _load_gateway_profile()
    profile["analyst_name"] = req.username.strip()
    if req.company_name:
        profile["company_name"] = req.company_name.strip()
    if req.gateway_site:
        profile["gateway_site"] = req.gateway_site.strip()
    _PROFILE_PATH.parent.mkdir(parents=True, exist_ok=True)
    _PROFILE_PATH.write_text(json.dumps(profile, indent=2), encoding="utf-8")
    token = hashlib.sha256(f"{req.username}:{time.time()}".encode("utf-8")).hexdigest()[:32]
    return {"token": token, "user": req.username, "profile": profile}


@router.get("/api/v1/soc/settings")
async def get_gateway_settings() -> Dict[str, Any]:
    return {
        "profile": _load_gateway_profile(),
        "available_interfaces": detect_gateway_interfaces(),
        "default_gateway_interface": detect_default_interface(),
    }


@router.post("/api/v1/soc/settings")
async def update_gateway_settings(payload: Dict[str, Any]) -> Dict[str, Any]:
    profile = _load_gateway_profile()
    profile.update(payload)
    _PROFILE_PATH.parent.mkdir(parents=True, exist_ok=True)
    _PROFILE_PATH.write_text(json.dumps(profile, indent=2), encoding="utf-8")

    if "auto_block_threshold" in payload:
        ndr_runtime.soar.auto_block_threshold = float(payload["auto_block_threshold"])
    if "analyst_approval_threshold" in payload:
        ndr_runtime.soar.approval_threshold = float(payload["analyst_approval_threshold"])
    if "dry_run" in payload:
        ndr_runtime.soar.dry_run = bool(payload["dry_run"])

    return {"status": "saved", "profile": profile}


# ----------------------------------------------------------------------------
# Market-Gap Endpoints: PQC Posture, Shadow AI, Passive Identity & Feedback
# ----------------------------------------------------------------------------
@router.get("/api/v1/soc/crypto-posture")
async def get_crypto_posture() -> Dict[str, Any]:
    return ndr_runtime.crypto_auditor.get_posture_summary()


@router.get("/api/v1/soc/shadow-ai")
async def get_shadow_ai_events() -> Dict[str, Any]:
    return ndr_runtime.shadow_ai.get_summary()


class ShadowAiPolicyBody(BaseModel):
    domain: str
    policy: str  # approve | block | reset


@router.post("/api/v1/soc/shadow-ai/policy")
async def set_shadow_ai_policy(body: ShadowAiPolicyBody) -> Dict[str, Any]:
    return ndr_runtime.shadow_ai.set_domain_policy(body.domain, body.policy)


@router.get("/api/v1/soc/identities")
async def list_identities() -> Dict[str, Any]:
    return {"identities": ndr_runtime.identity_engine.list_identities()}


@router.post("/api/v1/soc/identities/ingest")
async def ingest_identity_event(payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        ident = ndr_runtime.identity_engine.ingest_event(payload)
        return {"identity": ident.to_dict()}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class AnalystFeedbackBody(BaseModel):
    ip: str
    verdict: str  # benign | threat
    analyst: str = "soc-analyst"
    note: str = ""


@router.post("/api/v1/soc/feedback")
async def submit_analyst_feedback(body: AnalystFeedbackBody) -> Dict[str, Any]:
    try:
        entry = ndr_runtime.noise_suppressor.submit_feedback(body.ip, body.verdict, body.analyst, body.note)
        return {"feedback": entry}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/metrics/prometheus", include_in_schema=False)
async def prometheus_metrics() -> PlainTextResponse:
    """Prometheus scrape endpoint for live background NDR telemetry."""
    posture = ndr_runtime.crypto_auditor.get_posture_summary()
    af = ndr_runtime.streaming.af_collector
    lk = ndr_runtime.live_kernel_collector
    pkts = (af.packets_captured if af else 0) + (lk.flows_captured if lk else 0)
    lines = [
        "# HELP ndr_flows_total Total live and analyzed flows",
        "# TYPE ndr_flows_total counter",
        f"ndr_flows_total {len(ndr_runtime.recent_flows)}",
        "# HELP ndr_alerts_total Total correlated security alerts",
        "# TYPE ndr_alerts_total counter",
        f"ndr_alerts_total {len(ndr_runtime.recent_alerts)}",
        "# HELP ndr_hosts_monitored Total tracked internal/external hosts",
        "# TYPE ndr_hosts_monitored gauge",
        f"ndr_hosts_monitored {len(ndr_runtime.correlator._profiles)}",
        "# HELP ndr_pqc_readiness_score Average Post-Quantum Cryptography readiness score",
        "# TYPE ndr_pqc_readiness_score gauge",
        f"ndr_pqc_readiness_score {posture.get('avg_pqc_readiness_score', 0.0)}",
        "# HELP ndr_shadow_ai_events Total Shadow AI LLM exfiltration detections",
        "# TYPE ndr_shadow_ai_events counter",
        f"ndr_shadow_ai_events {len(ndr_runtime.shadow_ai.events)}",
        "# HELP ndr_packets_captured Total packets/sockets captured by background sensors",
        "# TYPE ndr_packets_captured counter",
        f"ndr_packets_captured {pkts}",
    ]
    return PlainTextResponse("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")
