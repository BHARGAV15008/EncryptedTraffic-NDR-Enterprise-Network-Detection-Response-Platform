"""
Enterprise SIEM Exporters for Wazuh, Splunk, IBM QRadar, and Elastic SIEM.

Implements:
- CEF (Common Event Format)
- LEEF (Log Event Extended Format)
- RFC 5424 Syslog
with UDP, TCP, and rotating file transports, following the Service & Registry pattern.
"""

from __future__ import annotations

import abc
import logging
import socket
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Type

from services.baseService import BaseService
from utils.configLoader import ConfigLoader

logger = logging.getLogger(__name__)


def _cef_escape(val: str) -> str:
    return str(val).replace("\\", "\\\\").replace("|", "\\|").replace("=", "\\=")


def _severity_to_int(sev: str) -> int:
    return {"low": 3, "medium": 5, "high": 8, "critical": 10}.get(sev.lower(), 5)


class BaseSIEMExporter(abc.ABC):
    name: str = "base"

    def __init__(self, config: Dict[str, Any], vendor: str, product: str, version: str) -> None:
        self.config = config
        self.vendor = vendor
        self.product = product
        self.version = version

    @abc.abstractmethod
    def format_event(self, alert: Dict[str, Any]) -> str:
        raise NotImplementedError

    def send(self, alert: Dict[str, Any]) -> bool:
        message = self.format_event(alert)
        transport = self.config.get("transport", "file")
        host = self.config.get("host", "127.0.0.1")
        port = int(self.config.get("port", 514))

        try:
            if transport in ("syslog_udp", "udp"):
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                    sock.sendto(message.encode("utf-8"), (host, port))
                return True
            if transport in ("syslog_tcp", "tcp"):
                with socket.create_connection((host, port), timeout=2.0) as sock:
                    sock.sendall((message + "\n").encode("utf-8"))
                return True
            file_path = Path(self.config.get("file_path", f"logs/siem_{self.name}.log"))
            if not file_path.is_absolute():
                file_path = Path(__file__).resolve().parent.parent / file_path
            file_path.parent.mkdir(parents=True, exist_ok=True)
            with open(file_path, "a", encoding="utf-8") as fh:
                fh.write(message + "\n")
            return True
        except Exception as exc:
            logger.debug(f"SIEM export ({self.name}/{transport}) failed: {exc}")
            return False


class CEFExporter(BaseSIEMExporter):
    """Common Event Format (CEF:0) exporter for Splunk, Wazuh, and Elastic SIEM."""

    name = "cef"

    def format_event(self, alert: Dict[str, Any]) -> str:
        sig_id = _cef_escape(alert.get("threat_class") or alert.get("alert_id", "NDR-ALERT"))
        name = _cef_escape(alert.get("event_name") or f"NDR Detection: {sig_id}")
        sev = _severity_to_int(str(alert.get("severity", "high")))

        mitre_list = alert.get("mitre_techniques") or []
        mitre_str = ",".join(mitre_list) if isinstance(mitre_list, list) else str(mitre_list)

        ext = [
            f"src={alert.get('src_ip', '0.0.0.0')}",
            f"dst={alert.get('dst_ip', '0.0.0.0')}",
            f"dpt={alert.get('dst_port', 0)}",
            f"proto={alert.get('protocol', 'TCP')}",
            f"cs1={_cef_escape(mitre_str)}",
            "cs1Label=MitreAttackIDs",
            f"cfp1={float(alert.get('risk_score', 0.0)):.2f}",
            "cfp1Label=EntityRiskScore",
            f"externalId={_cef_escape(str(alert.get('flow_id', '')))}",
        ]
        return (
            f"CEF:0|{_cef_escape(self.vendor)}|{_cef_escape(self.product)}|"
            f"{_cef_escape(self.version)}|{sig_id}|{name}|{sev}|{' '.join(ext)}"
        )


class LEEFExporter(BaseSIEMExporter):
    """Log Event Extended Format (LEEF:2.0) exporter for IBM QRadar."""

    name = "leef"

    def format_event(self, alert: Dict[str, Any]) -> str:
        event_id = alert.get("threat_class") or "NDR_ALERT"
        ts_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        attrs = [
            f"devTime={ts_iso}",
            f"src={alert.get('src_ip', '0.0.0.0')}",
            f"dst={alert.get('dst_ip', '0.0.0.0')}",
            f"dstPort={alert.get('dst_port', 0)}",
            f"proto={alert.get('protocol', 'TCP')}",
            f"sev={_severity_to_int(str(alert.get('severity', 'high')))}",
            f"riskScore={float(alert.get('risk_score', 0.0)):.2f}",
            f"cat={alert.get('threat_class', 'Anomaly')}",
        ]
        return f"LEEF:2.0|{self.vendor}|{self.product}|{self.version}|{event_id}|\t" + "\t".join(attrs)


class SyslogExporter(BaseSIEMExporter):
    """RFC 5424 Structured Syslog exporter for Wazuh, Splunk, and Elastic."""

    name = "syslog"

    def format_event(self, alert: Dict[str, Any]) -> str:
        facility = int(self.config.get("facility", 13))
        sev_map = {"critical": 2, "high": 3, "medium": 4, "low": 6}
        rfc_sev = sev_map.get(str(alert.get("severity", "high")).lower(), 4)
        pri = facility * 8 + rfc_sev
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        host = socket.gethostname()
        msg_id = alert.get("alert_id", "NDR")
        sd = (
            f'[ndr@49152 src="{alert.get("src_ip", "")}" dst="{alert.get("dst_ip", "")}" '
            f'risk="{float(alert.get("risk_score", 0.0)):.2f}" class="{alert.get("threat_class", "Anomaly")}"]'
        )
        msg = alert.get("narrative") or f"Detected {alert.get('threat_class')} from {alert.get('src_ip')}"
        return f"<{pri}>1 {ts} {host} {self.product} - {msg_id} {sd} {msg}"


class SIEMRegistry:
    """Registry for SIEM exporter formats."""

    _exporters: Dict[str, Type[BaseSIEMExporter]] = {
        "cef": CEFExporter,
        "leef": LEEFExporter,
        "syslog": SyslogExporter,
    }

    @classmethod
    def register(cls, name: str, exporter_cls: Type[BaseSIEMExporter]) -> None:
        cls._exporters[name.lower()] = exporter_cls

    @classmethod
    def list_available(cls) -> List[str]:
        return sorted(cls._exporters.keys())

    @classmethod
    def create(cls, name: str, config: Dict[str, Any], vendor: str, product: str, version: str) -> BaseSIEMExporter:
        key = name.lower()
        if key not in cls._exporters:
            raise ValueError(f"Unknown SIEM exporter '{name}'. Available: {cls.list_available()}")
        return cls._exporters[key](config, vendor, product, version)


class SIEMIntegrationService(BaseService):
    """Dispatches NDR alerts to all enabled SIEM exporters."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        if config is None:
            try:
                config = ConfigLoader().loadConfig("ndrConfig", "ndrConfigs").get("siem", {})
            except Exception:
                config = {}
        super().__init__("SIEMIntegrationService", config)
        self.exporters: List[BaseSIEMExporter] = []
        self.exported_count = 0

    def _onStart(self) -> None:
        vendor = self.config.get("device_vendor", "EncryptedTrafficNDR")
        product = self.config.get("device_product", "NDR-Platform")
        version = self.config.get("device_version", "2.0.0")
        exp_cfg = self.config.get("exporters", {})
        self.exporters = []
        for name in SIEMRegistry.list_available():
            cfg = exp_cfg.get(name, {})
            if cfg.get("enabled", False):
                self.exporters.append(SIEMRegistry.create(name, cfg, vendor, product, version))
        self.logger.info(f"SIEMIntegrationService active with exporters: {[e.name for e in self.exporters]}")

    def _onStop(self) -> None:
        self.exporters.clear()

    def process(self, data: Dict[str, Any]) -> Dict[str, bool]:
        return self.export_alert(data)

    def export_alert(self, alert: Dict[str, Any]) -> Dict[str, bool]:
        results: Dict[str, bool] = {}
        for exp in self.exporters:
            ok = exp.send(alert)
            results[exp.name] = ok
            if ok:
                self.exported_count += 1
        return results
