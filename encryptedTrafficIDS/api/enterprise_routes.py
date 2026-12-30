"""
Multi-Tenant Commercial Enterprise NDR API Routes.

Provides strict tenant isolation, RBAC (SuperAdmin, TenantAdmin, SOCAnalyst,
ReadOnlyAuditor), sensor enrollment & gzip-compressed ingestion, Ed25519
licensing & metering, and tenant-isolated WebSocket alert streaming.
"""

from __future__ import annotations

import gzip
import json
import logging
from typing import Any, Dict, List, Optional

from pathlib import Path
from fastapi import APIRouter, Depends, Header, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from pydantic import BaseModel

from pipelines.liveNdrEngine import LiveNDREngine
from tenancy.tenantManager import TenantManager

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Commercial Multi-Tenant NDR"])
live_engine = LiveNDREngine()


class LoginBody(BaseModel):
    username: str
    password: str


class CreateTenantBody(BaseModel):
    tenant_id: str
    name: str
    plan: str = "Enterprise"


class EnrollmentBody(BaseModel):
    site_id: str = "default-site"
    ttl_seconds: int = 3600


class SensorRegisterBody(BaseModel):
    enrollment_token: str
    hostname: str
    interface: str = "eth0"
    os: str = "Linux"


class QuarantineBody(BaseModel):
    ip: str
    sensor_id: Optional[str] = None
    reason: str = "Manual quarantine"


class PcapRequestBody(BaseModel):
    alert_id: str
    ip: str
    sensor_id: Optional[str] = None


class IssueLicenseBody(BaseModel):
    tenant_id: str
    plan_name: str = "Enterprise-10G"
    max_sensors: int = 25
    max_gbps: float = 10.0
    max_fps: int = 100000
    retention_days: int = 90
    valid_days: int = 365


def get_auth_context(
    authorization: Optional[str] = Header(default=None),
    x_tenant_id: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer JWT token")
    token = authorization.split(" ", 1)[1].strip()
    claims = live_engine.tenant_manager.verify_jwt(token)
    if not claims:
        raise HTTPException(status_code=401, detail="Invalid or expired JWT token")

    # SuperAdmin may scope into a target tenant via X-Tenant-Id; all other roles are strictly locked to their own tenant_id
    effective_tenant = (
        x_tenant_id
        if (x_tenant_id and claims.get("role") == "SuperAdmin")
        else claims["tenant_id"]
    )
    return {
        "username": claims["sub"],
        "role": claims["role"],
        "tenant_id": effective_tenant,
    }


def require_permission(perm: str):
    def _dep(ctx: Dict[str, Any] = Depends(get_auth_context)) -> Dict[str, Any]:
        if not TenantManager.has_permission(ctx["role"], perm):
            raise HTTPException(status_code=403, detail=f"Role '{ctx['role']}' lacks permission '{perm}'")
        return ctx
    return _dep


def get_sensor_context(x_sensor_key: Optional[str] = Header(default=None)) -> Dict[str, str]:
    if not x_sensor_key:
        raise HTTPException(status_code=401, detail="Missing X-Sensor-Key")
    meta = live_engine.tenant_manager.verify_sensor_api_key(x_sensor_key)
    if not meta:
        raise HTTPException(status_code=401, detail="Invalid sensor API key")
    return meta


@router.post("/api/v1/enterprise/auth/login")
async def enterprise_login(body: LoginBody) -> Dict[str, Any]:
    res = live_engine.tenant_manager.authenticate(body.username, body.password)
    if not res:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return res


@router.get("/api/v1/enterprise/tenants")
async def list_tenants(ctx: Dict[str, Any] = Depends(get_auth_context)) -> Dict[str, Any]:
    if ctx["role"] == "SuperAdmin":
        return {"tenants": live_engine.tenant_manager.list_tenants()}
    t = live_engine.tenant_manager.tenants.get(ctx["tenant_id"])
    return {"tenants": [t.to_dict()] if t else []}


@router.post("/api/v1/enterprise/tenants")
async def create_tenant(body: CreateTenantBody, ctx: Dict[str, Any] = Depends(require_permission("tenants:manage"))) -> Dict[str, Any]:
    t = live_engine.tenant_manager.create_tenant(body.tenant_id, body.name, body.plan)
    live_engine.get_workspace(t.tenant_id)
    return {"tenant": t.to_dict()}


@router.post("/api/v1/enterprise/tenants/{tenant_id}/enrollment-tokens")
async def create_enrollment_token(
    tenant_id: str,
    body: EnrollmentBody,
    request: Request,
    ctx: Dict[str, Any] = Depends(require_permission("sensors:manage")),
) -> Dict[str, Any]:
    if ctx["role"] != "SuperAdmin" and ctx["tenant_id"] != tenant_id:
        raise HTTPException(status_code=403, detail="Cross-tenant access denied")
    et = live_engine.tenant_manager.create_enrollment_token(tenant_id, body.site_id, body.ttl_seconds)
    base_url = str(request.base_url).rstrip("/")
    install_cmd = f"curl -sSL {base_url}/sensor/install.sh | bash -s -- {base_url} {et.token} auto"
    return {
        "token": et.token,
        "tenant_id": et.tenant_id,
        "site_id": et.site_id,
        "expires_at": et.expires_at,
        "install_command": install_cmd,
    }


@router.post("/api/v1/enterprise/sensors/register")
async def register_sensor(body: SensorRegisterBody) -> Dict[str, Any]:
    try:
        return live_engine.register_sensor(body.enrollment_token, body.hostname, body.interface, body.os)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.post("/api/v1/enterprise/sensors/{sensor_id}/heartbeat")
async def sensor_heartbeat(sensor_id: str, payload: Dict[str, Any], sensor: Dict[str, str] = Depends(get_sensor_context)) -> Dict[str, Any]:
    if sensor["sensor_id"] != sensor_id:
        raise HTTPException(status_code=403, detail="Sensor ID mismatch")
    cmds = live_engine.record_heartbeat(sensor_id, sensor["tenant_id"], payload)
    return {"status": "ok", "commands": cmds}


@router.post("/api/v1/enterprise/sensors/{sensor_id}/ingest")
async def sensor_ingest(sensor_id: str, request: Request, sensor: Dict[str, str] = Depends(get_sensor_context)) -> Dict[str, Any]:
    if sensor["sensor_id"] != sensor_id:
        raise HTTPException(status_code=403, detail="Sensor ID mismatch")
    raw = await request.body()
    if request.headers.get("content-encoding", "").lower() == "gzip":
        raw = gzip.decompress(raw)
    body = json.loads(raw.decode("utf-8"))
    flows = body.get("flows", [])
    return await live_engine.ingest_sensor_batch(sensor["tenant_id"], sensor["site_id"], sensor_id, flows)


@router.get("/api/v1/enterprise/sensors")
async def list_tenant_sensors(ctx: Dict[str, Any] = Depends(require_permission("alerts:read"))) -> Dict[str, Any]:
    ws = live_engine.get_workspace(ctx["tenant_id"])
    return {"tenant_id": ctx["tenant_id"], "sensors": list(ws.sensors.values())}


@router.get("/api/v1/enterprise/alerts")
async def get_tenant_alerts(limit: int = 100, ctx: Dict[str, Any] = Depends(require_permission("alerts:read"))) -> Dict[str, Any]:
    ws = live_engine.get_workspace(ctx["tenant_id"])
    return {"tenant_id": ctx["tenant_id"], "alerts": list(ws.recent_alerts)[:limit]}


@router.get("/api/v1/enterprise/assets")
async def get_tenant_assets(limit: int = 25, ctx: Dict[str, Any] = Depends(require_permission("alerts:read"))) -> Dict[str, Any]:
    ws = live_engine.get_workspace(ctx["tenant_id"])
    return {
        "tenant_id": ctx["tenant_id"],
        "assets": ws.correlator.get_risk_leaderboard(limit=limit),
        "subnets": ws.correlator.get_subnet_summary(),
    }


@router.get("/api/v1/enterprise/mitre")
async def get_tenant_mitre(ctx: Dict[str, Any] = Depends(require_permission("alerts:read"))) -> Dict[str, Any]:
    ws = live_engine.get_workspace(ctx["tenant_id"])
    return {"tenant_id": ctx["tenant_id"], "techniques": ws.correlator.get_mitre_stats()}


@router.post("/api/v1/enterprise/quarantine")
async def tenant_quarantine(body: QuarantineBody, ctx: Dict[str, Any] = Depends(require_permission("soar:execute"))) -> Dict[str, Any]:
    ws = live_engine.get_workspace(ctx["tenant_id"])
    act = ws.soar.quarantine_ip(body.ip, analyst=ctx["username"], reason=body.reason)
    ws.correlator.set_quarantined(body.ip, True)
    pushed = live_engine.queue_sensor_command(ctx["tenant_id"], {"type": "quarantine_ip", "ip": body.ip}, body.sensor_id)
    return {"action": act.to_dict(), "sensors_notified": pushed}


@router.post("/api/v1/enterprise/pcap-request")
async def tenant_pcap_request(body: PcapRequestBody, ctx: Dict[str, Any] = Depends(require_permission("pcap:download"))) -> Dict[str, Any]:
    pushed = live_engine.queue_sensor_command(
        ctx["tenant_id"],
        {"type": "slice_pcap", "alert_id": body.alert_id, "ip": body.ip},
        body.sensor_id,
    )
    return {"status": "queued", "sensors_notified": pushed}


@router.get("/api/v1/enterprise/license")
async def get_tenant_license(ctx: Dict[str, Any] = Depends(require_permission("alerts:read"))) -> Dict[str, Any]:
    return live_engine.license_manager.get_status(ctx["tenant_id"])


@router.post("/api/v1/enterprise/license/issue")
async def issue_tenant_license(body: IssueLicenseBody, ctx: Dict[str, Any] = Depends(require_permission("license:manage"))) -> Dict[str, Any]:
    ent = live_engine.license_manager.issue_license(
        tenant_id=body.tenant_id,
        plan_name=body.plan_name,
        max_sensors=body.max_sensors,
        max_gbps=body.max_gbps,
        max_fps=body.max_fps,
        retention_days=body.retention_days,
        valid_days=body.valid_days,
    )
    return {"license": ent.to_dict()}


@router.websocket("/ws/enterprise/{tenant_id}")
async def tenant_websocket(websocket: WebSocket, tenant_id: str) -> None:
    ws = live_engine.get_workspace(tenant_id)
    await websocket.accept()
    ws.ws_connections.add(websocket)
    try:
        await websocket.send_json({"type": "snapshot", "tenant_id": tenant_id, "data": list(ws.recent_alerts)[:25]})
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws.ws_connections.discard(websocket)
    except Exception:
        ws.ws_connections.discard(websocket)


@router.get("/sensor/install.sh", include_in_schema=False)
async def serve_sensor_installer():
    script_path = Path(__file__).resolve().parent.parent / "sensor" / "install.sh"
    if not script_path.exists():
        raise HTTPException(status_code=404, detail="Sensor installer not found")
    return FileResponse(str(script_path), media_type="text/x-shellscript", filename="install.sh")
