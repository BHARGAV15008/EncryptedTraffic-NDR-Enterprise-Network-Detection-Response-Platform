"""
Entity-Centric Behavioral Correlation & Risk Scoring Engine for Enterprise NDR.

Aggregates individual ML flow predictions and behavioral east-west detections
into stateful per-IP / Host / Subnet risk profiles backed by Redis (with
in-memory fallback), tracks network topology graphs, and generates AI Incident Narratives.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional

from services.baseService import BaseService
from utils.configLoader import ConfigLoader
from correlation.detectors import DetectorRegistry
from correlation.mitreMapper import MITREAttackMapper
from evaluation.explainability.narrativeGenerator import IncidentNarrativeGenerator

logger = logging.getLogger(__name__)


@dataclass
class HostProfile:
    ip: str
    subnet: str
    risk_score: float = 0.0
    risk_level: str = "low"
    flow_count: int = 0
    alert_count: int = 0
    quarantined: bool = False
    tactics: List[str] = field(default_factory=list)
    techniques: List[str] = field(default_factory=list)
    ja3_hashes: List[str] = field(default_factory=list)
    ja4_hashes: List[str] = field(default_factory=list)
    peers: List[str] = field(default_factory=list)
    first_seen: float = field(default_factory=time.time)
    last_seen: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class EntityScorerService(BaseService):
    """Stateful Host & Subnet Behavioral Correlation Service."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        if config is None:
            try:
                config = ConfigLoader().loadConfig("ndrConfig", "ndrConfigs").get("correlation", {})
            except Exception:
                config = {}
        super().__init__("EntityScorerService", config)
        self.alpha = float(self.config.get("ewma_alpha", 0.35))
        self.ttl = int(self.config.get("profile_ttl_seconds", 86400))
        self.subnet_prefix = int(self.config.get("subnet_prefix_v4", 24))
        self.thresholds = self.config.get("risk_thresholds", {
            "low": 25.0, "medium": 50.0, "high": 75.0, "critical": 90.0
        })
        self.detectors = DetectorRegistry.create_all(self.config.get("detectors", {}))
        self.mitre_mapper = MITREAttackMapper()
        self._redis = None
        self._profiles: Dict[str, HostProfile] = {}
        self._timelines: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self._edges: Dict[str, Dict[str, Any]] = {}
        self._mitre_counts: Counter = Counter()

    def _onStart(self) -> None:
        redis_url = self.config.get("redis_url")
        if redis_url:
            try:
                import redis
                client = redis.Redis.from_url(redis_url, decode_responses=True, socket_connect_timeout=2)
                client.ping()
                self._redis = client
                self.logger.info("Connected to Redis for stateful entity profiles")
            except Exception as exc:
                self.logger.warning(f"Redis unavailable ({exc}); using in-memory entity store")
                self._redis = None

    def _onStop(self) -> None:
        if self._redis:
            try:
                self._redis.close()
            except Exception:
                pass

    def process(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return self.correlate_flow(data)

    def _compute_subnet(self, ip: str) -> str:
        try:
            net = ipaddress.ip_network(f"{ip}/{self.subnet_prefix}", strict=False)
            return str(net)
        except ValueError:
            return "unknown"

    def _score_to_level(self, score: float) -> str:
        if score >= float(self.thresholds.get("critical", 90.0)):
            return "critical"
        if score >= float(self.thresholds.get("high", 75.0)):
            return "high"
        if score >= float(self.thresholds.get("medium", 50.0)):
            return "medium"
        return "low"

    def _get_or_create_profile(self, ip: str) -> HostProfile:
        if ip in self._profiles:
            return self._profiles[ip]
        if self._redis:
            try:
                raw = self._redis.get(f"ndr:entity:{ip}")
                if raw:
                    prof = HostProfile(**json.loads(raw))
                    self._profiles[ip] = prof
                    return prof
            except Exception:
                pass
        prof = HostProfile(ip=ip, subnet=self._compute_subnet(ip))
        self._profiles[ip] = prof
        return prof

    def _persist_profile(self, prof: HostProfile) -> None:
        self._profiles[prof.ip] = prof
        if self._redis:
            try:
                self._redis.setex(f"ndr:entity:{prof.ip}", self.ttl, json.dumps(prof.to_dict()))
                self._redis.zadd("ndr:entity:leaderboard", {prof.ip: prof.risk_score})
            except Exception:
                pass

    def correlate_flow(
        self,
        flow: Dict[str, Any],
        ml_prediction: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Correlate an analyzed flow + ML prediction with east-west behavioral detectors,
        update host/subnet risk profile, map to MITRE ATT&CK, and return enriched event.
        """
        src_ip = flow.get("src_ip", "0.0.0.0")
        dst_ip = flow.get("dst_ip", "0.0.0.0")
        now = float(flow.get("timestamp") or time.time())

        prof = self._get_or_create_profile(src_ip)
        prof.flow_count += 1
        prof.last_seen = now
        if dst_ip and dst_ip not in prof.peers:
            prof.peers = (prof.peers + [dst_ip])[-50:]

        tls_info = flow.get("tls_info") or {}
        if tls_info.get("ja3") and tls_info["ja3"] not in prof.ja3_hashes:
            prof.ja3_hashes = (prof.ja3_hashes + [tls_info["ja3"]])[-20:]
        if tls_info.get("ja4") and tls_info["ja4"] not in prof.ja4_hashes:
            prof.ja4_hashes = (prof.ja4_hashes + [tls_info["ja4"]])[-20:]

        behavioral_hits: List[Dict[str, Any]] = []
        for det in self.detectors:
            hit = det.analyze(flow)
            if hit:
                behavioral_hits.append(hit.to_dict())

        ml_score = float((ml_prediction or {}).get("threat_score", 0.0)) * 100.0
        ml_class = (ml_prediction or {}).get("threat_class", "Normal")
        ml_conf = float((ml_prediction or {}).get("confidence", 0.0))
        shap_feats = (ml_prediction or {}).get("shap_features")
        attn_weights = (ml_prediction or {}).get("attention_weights")

        beh_score = max((h["confidence"] * 100.0 for h in behavioral_hits), default=0.0)
        instant_risk = max(ml_score, beh_score)

        # Boost if both ML and behavioral detectors agree
        if ml_score >= 60.0 and beh_score >= 65.0:
            instant_risk = min(100.0, instant_risk + 12.0)

        prof.risk_score = round((self.alpha * instant_risk) + ((1.0 - self.alpha) * prof.risk_score), 2)
        prof.risk_level = self._score_to_level(prof.risk_score)

        mitre_mappings: List[Dict[str, Any]] = []
        if ml_class != "Normal" and ml_score >= 50.0:
            m = self.mitre_mapper.map_detection(ml_class, ml_conf, shap_feats, attn_weights)
            mitre_mappings.append(m)
        for hit in behavioral_hits:
            m = self.mitre_mapper.map_detection(hit["threat_label"], hit["confidence"], shap_feats, attn_weights)
            mitre_mappings.append(m)

        if mitre_mappings:
            prof.alert_count += 1
            for m in mitre_mappings:
                for t in m["techniques"]:
                    tid = t["technique_id"]
                    tactic = t["tactic_name"]
                    self._mitre_counts[f"{tid}:{t['technique_name']}"] += 1
                    if tid not in prof.techniques:
                        prof.techniques.append(tid)
                    if tactic not in prof.tactics:
                        prof.tactics.append(tactic)

            timeline_entry = {
                "timestamp": now,
                "flow_id": flow.get("flow_id"),
                "src_ip": src_ip,
                "dst_ip": dst_ip,
                "dst_port": flow.get("dst_port"),
                "protocol": flow.get("protocol"),
                "instant_risk": round(instant_risk, 2),
                "suspicious_score": float((ml_prediction or {}).get("suspicious_score", instant_risk)),
                "ml_class": ml_class,
                "behavioral_hits": behavioral_hits,
                "anomaly_reasons": list((ml_prediction or {}).get("anomaly_reasons") or []),
                "ioc_matches": list(flow.get("ioc_matches") or []),
                "bytes_out": int(flow.get("bytes_out") or 0),
                "bytes_in": int(flow.get("bytes_in") or 0),
                "mitre": mitre_mappings,
                "ja4": tls_info.get("ja4"),
                "sni": tls_info.get("sni"),
            }
            self._timelines[src_ip].append(timeline_entry)
            self._timelines[src_ip] = self._timelines[src_ip][-200:]

        # Update topology edge
        edge_key = f"{src_ip}->{dst_ip}"
        edge = self._edges.get(edge_key) or {
            "source": src_ip,
            "target": dst_ip,
            "protocol": flow.get("protocol", "TCP"),
            "flows": 0,
            "max_risk": 0.0,
            "last_seen": now,
        }
        edge["flows"] += 1
        edge["max_risk"] = round(max(edge["max_risk"], instant_risk), 2)
        edge["last_seen"] = now
        self._edges[edge_key] = edge

        self._persist_profile(prof)

        return {
            "flow_id": flow.get("flow_id"),
            "src_ip": src_ip,
            "dst_ip": dst_ip,
            "host_risk_score": prof.risk_score,
            "host_risk_level": prof.risk_level,
            "instant_risk": round(instant_risk, 2),
            "behavioral_detections": behavioral_hits,
            "mitre_mappings": mitre_mappings,
            "profile": prof.to_dict(),
        }

    def get_risk_leaderboard(self, limit: int = 25) -> List[Dict[str, Any]]:
        from evaluation.explainability.narrativeGenerator import build_suspicious_reasons_breakdown

        profiles = sorted(self._profiles.values(), key=lambda p: p.risk_score, reverse=True)
        out: List[Dict[str, Any]] = []
        for p in profiles[:limit]:
            d = p.to_dict()
            tl = self.get_host_timeline(p.ip, limit=15)
            d["suspicious_reasons"] = build_suspicious_reasons_breakdown(d, tl)
            out.append(d)
        return out

    def get_subnet_summary(self) -> List[Dict[str, Any]]:
        subnets: Dict[str, Dict[str, Any]] = {}
        for prof in self._profiles.values():
            s = subnets.setdefault(prof.subnet, {"subnet": prof.subnet, "host_count": 0, "max_risk": 0.0, "alerts": 0})
            s["host_count"] += 1
            s["max_risk"] = max(s["max_risk"], prof.risk_score)
            s["alerts"] += prof.alert_count
        return sorted(subnets.values(), key=lambda x: x["max_risk"], reverse=True)

    def get_host_timeline(self, ip: str, limit: int = 50) -> List[Dict[str, Any]]:
        return list(reversed(self._timelines.get(ip, [])[-limit:]))

    def get_topology_graph(self, limit: int = 150) -> Dict[str, Any]:
        edges = sorted(self._edges.values(), key=lambda e: e["max_risk"], reverse=True)[:limit]
        node_map: Dict[str, Dict[str, Any]] = {
            p.ip: {
                "id": p.ip,
                "subnet": p.subnet,
                "risk_score": p.risk_score,
                "risk_level": p.risk_level,
                "quarantined": p.quarantined,
                "role": "internal",
            }
            for p in self._profiles.values()
        }
        for e in edges:
            tgt = e["target"]
            if tgt and tgt not in node_map:
                is_hot = e["max_risk"] >= 75.0
                node_map[tgt] = {
                    "id": tgt,
                    "subnet": self._compute_subnet(tgt),
                    "risk_score": e["max_risk"],
                    "risk_level": self._score_to_level(e["max_risk"]),
                    "quarantined": False,
                    "role": "peer" if is_hot else "destination",
                }
        return {"nodes": list(node_map.values()), "edges": edges}

    def get_mitre_stats(self) -> List[Dict[str, Any]]:
        return [
            {"technique": k.split(":", 1)[0], "name": k.split(":", 1)[1], "count": v}
            for k, v in self._mitre_counts.most_common(30)
        ]

    def set_quarantined(self, ip: str, quarantined: bool = True) -> None:
        prof = self._get_or_create_profile(ip)
        prof.quarantined = quarantined
        self._persist_profile(prof)

    def generate_incident_narrative(
        self,
        ip: str,
        extra_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Generate a human-readable AI Incident Narrative using SHAP + MITRE + behavioral timeline."""
        prof = self._get_or_create_profile(ip)
        timeline = self.get_host_timeline(ip, limit=15)
        return IncidentNarrativeGenerator().generate(prof.to_dict(), timeline, extra_context=extra_context)
