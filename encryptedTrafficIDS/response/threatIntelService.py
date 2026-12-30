"""
Threat Intelligence Enrichment Service for Enterprise NDR.

Supports:
- Local IOC blocklists (IP, CIDR, Domain, JA3, JA4)
- MISP REST API indicator synchronization
- STIX 2.1 / TAXII 2.1 collection polling
"""

from __future__ import annotations

import ipaddress
import json
import logging
import threading
import time
import urllib.request
import urllib.error
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from services.baseService import BaseService
from utils.configLoader import ConfigLoader

logger = logging.getLogger(__name__)


class ThreatIntelService(BaseService):
    """Enriches flows and alerts against MISP, STIX/TAXII, and local IOC feeds."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        if config is None:
            try:
                config = ConfigLoader().loadConfig("ndrConfig", "ndrConfigs").get("threat_intel", {})
            except Exception:
                config = {}
        super().__init__("ThreatIntelService", config)
        self.ioc_ips: Set[str] = set()
        self.ioc_cidrs: List[ipaddress._BaseNetwork] = []
        self.ioc_domains: Set[str] = set()
        self.ioc_ja3: Set[str] = set()
        self.ioc_ja4: Set[str] = set()
        self._ioc_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._poll_thread: Optional[threading.Thread] = None
        self.last_sync_ts: Optional[float] = None

    def _onStart(self) -> None:
        self.load_local_blocklist()
        if self.config.get("misp", {}).get("enabled") or self.config.get("taxii", {}).get("enabled"):
            self._stop_event.clear()
            self._poll_thread = threading.Thread(target=self._sync_loop, daemon=True, name="ThreatIntelSync")
            self._poll_thread.start()

    def _onStop(self) -> None:
        self._stop_event.set()
        if self._poll_thread and self._poll_thread.is_alive():
            self._poll_thread.join(timeout=2.0)

    def process(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return self.enrich_flow(data)

    def load_local_blocklist(self) -> int:
        raw_path = self.config.get("local_blocklist_path", "configs/ndrConfigs/ioc_blocklist.json")
        path = Path(raw_path)
        if not path.is_absolute():
            path = Path(__file__).resolve().parent.parent / raw_path
        if not path.exists():
            self.logger.warning(f"Local IOC blocklist not found at {path}")
            return 0

        data = json.loads(path.read_text(encoding="utf-8"))
        count = 0
        with self._ioc_lock:
            for item in data.get("ips", []):
                if "/" in item:
                    self.ioc_cidrs.append(ipaddress.ip_network(item, strict=False))
                else:
                    self.ioc_ips.add(item.strip())
                count += 1
            for dom in data.get("domains", []):
                self.ioc_domains.add(dom.strip().lower())
                count += 1
            for h in data.get("ja3", []):
                self.ioc_ja3.add(h.strip().lower())
                count += 1
            for h in data.get("ja4", []):
                self.ioc_ja4.add(h.strip().lower())
                count += 1
        self.last_sync_ts = time.time()
        self.logger.info(f"Loaded {count} local IOCs")
        return count

    def sync_misp(self) -> int:
        misp_cfg = self.config.get("misp", {})
        if not misp_cfg.get("enabled") or not misp_cfg.get("api_key"):
            return 0
        url = f"{misp_cfg['url'].rstrip('/')}/attributes/restSearch"
        payload = json.dumps({"returnFormat": "json", "type": ["ip-dst", "ip-src", "domain", "ja3-fingerprint-md5"], "limit": 5000}).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Authorization": misp_cfg["api_key"],
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        added = 0
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            attrs = body.get("response", {}).get("Attribute", [])
            with self._ioc_lock:
                for attr in attrs:
                    t = attr.get("type", "")
                    v = str(attr.get("value", "")).strip()
                    if not v:
                        continue
                    if t in ("ip-dst", "ip-src"):
                        self.ioc_ips.add(v)
                    elif t == "domain":
                        self.ioc_domains.add(v.lower())
                    elif t == "ja3-fingerprint-md5":
                        self.ioc_ja3.add(v.lower())
                    added += 1
            self.last_sync_ts = time.time()
        except Exception as exc:
            self.logger.warning(f"MISP sync failed: {exc}")
        return added

    def sync_taxii(self) -> int:
        taxii_cfg = self.config.get("taxii", {})
        if not taxii_cfg.get("enabled") or not taxii_cfg.get("collection_id"):
            return 0
        base = taxii_cfg["discovery_url"].rstrip("/")
        url = f"{base}/collections/{taxii_cfg['collection_id']}/objects/"
        req = urllib.request.Request(url, headers={"Accept": "application/taxii+json;version=2.1"})
        added = 0
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                bundle = json.loads(resp.read().decode("utf-8"))
            with self._ioc_lock:
                for obj in bundle.get("objects", []):
                    if obj.get("type") != "indicator":
                        continue
                    pattern = obj.get("pattern", "")
                    if "ipv4-addr:value" in pattern:
                        val = pattern.split("'")[1] if "'" in pattern else ""
                        if val:
                            self.ioc_ips.add(val)
                            added += 1
                    elif "domain-name:value" in pattern:
                        val = pattern.split("'")[1] if "'" in pattern else ""
                        if val:
                            self.ioc_domains.add(val.lower())
                            added += 1
            self.last_sync_ts = time.time()
        except Exception as exc:
            self.logger.warning(f"TAXII sync failed: {exc}")
        return added

    def _sync_loop(self) -> None:
        while not self._stop_event.is_set():
            self.sync_misp()
            self.sync_taxii()
            self._stop_event.wait(900)

    def _ip_in_iocs(self, ip: str) -> bool:
        if ip in self.ioc_ips:
            return True
        if self.ioc_cidrs:
            try:
                ip_obj = ipaddress.ip_address(ip)
                return any(ip_obj in net for net in self.ioc_cidrs)
            except ValueError:
                return False
        return False

    def enrich_flow(self, flow: Dict[str, Any]) -> Dict[str, Any]:
        """Check flow src/dst IPs, SNI/DNS domain, and JA3/JA4 against IOC feeds."""
        matches: List[Dict[str, str]] = []
        src_ip = flow.get("src_ip", "")
        dst_ip = flow.get("dst_ip", "")
        tls_info = flow.get("tls_info") or {}
        meta = flow.get("metadata") or {}
        domain = (tls_info.get("sni") or meta.get("dns_query") or "").lower()
        ja3 = (tls_info.get("ja3") or "").lower()
        ja4 = (tls_info.get("ja4") or "").lower()

        with self._ioc_lock:
            if src_ip and self._ip_in_iocs(src_ip):
                matches.append({"type": "ip", "field": "src_ip", "value": src_ip, "source": "threat_intel"})
            if dst_ip and self._ip_in_iocs(dst_ip):
                matches.append({"type": "ip", "field": "dst_ip", "value": dst_ip, "source": "threat_intel"})
            if domain and domain in self.ioc_domains:
                matches.append({"type": "domain", "field": "sni/dns", "value": domain, "source": "threat_intel"})
            if ja3 and ja3 in self.ioc_ja3:
                matches.append({"type": "ja3", "field": "tls.ja3", "value": ja3, "source": "threat_intel"})
            if ja4 and ja4 in self.ioc_ja4:
                matches.append({"type": "ja4", "field": "tls.ja4", "value": ja4, "source": "threat_intel"})

        return {
            "ioc_hit": len(matches) > 0,
            "matches": matches,
            "risk_boost": 30.0 if matches else 0.0,
        }

    def add_ioc(self, ioc_type: str, value: str) -> None:
        with self._ioc_lock:
            val = value.strip()
            if ioc_type == "ip":
                self.ioc_ips.add(val)
            elif ioc_type == "domain":
                self.ioc_domains.add(val.lower())
            elif ioc_type == "ja3":
                self.ioc_ja3.add(val.lower())
            elif ioc_type == "ja4":
                self.ioc_ja4.add(val.lower())
