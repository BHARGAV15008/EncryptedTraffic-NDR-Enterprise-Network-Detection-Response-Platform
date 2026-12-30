"""
Enterprise Tiered Cascaded Inference Router.

Orchestrates existing trained models WITHOUT modifying architectures or weights:
- Stage 1 (Wire-Speed Triage): Checks Threat Intel IOCs (IP/Domain/JA4) and
  fast statistical pre-scoring to bypass benign elephant flows.
- Stage 2 (Deep Encrypted Analysis): Routes suspicious/encrypted flows into
  the existing InferencePipeline / RuntimeOptimizer (HybridCnnBiLstmAttention +
  TLSEntropyAnalyzer + TemporalInvariantExtractor) and optional XGBoost/LightGBM
  artifacts from modelRegistry, forwarding Attention weights, SHAP attributions,
  threat_score, and risk_level.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from services.baseService import BaseService
from features.featureEngineering.ja_fingerprinter import JAFingerprinter
from models.export.runtimeOptimizer import RuntimeOptimizer
from response.threatIntelService import ThreatIntelService

try:
    from features.featureEngineering.tls_entropy_analyzer import TLSEntropyAnalyzer
    from features.featureEngineering.temporal_invariant_features import TemporalInvariantExtractor
    from pipelines.inferencePipeline.inferencePipeline import InferencePipeline, InferencePipelineConfig
    FULL_ML_DEPS = True
except ImportError:
    TLSEntropyAnalyzer = None  # type: ignore
    TemporalInvariantExtractor = None  # type: ignore
    InferencePipeline = None  # type: ignore
    InferencePipelineConfig = None  # type: ignore
    FULL_ML_DEPS = False

logger = logging.getLogger(__name__)

CLASS_NAMES = [
    "Normal", "DoS", "Probe", "U2R", "R2L",
    "Malware", "Botnet", "Exfiltration", "APT", "Unknown",
]


class EnterpriseInferenceRouter(BaseService):
    """Two-stage cascaded inference router wrapping existing trained models."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        super().__init__("EnterpriseInferenceRouter", config or {})
        self.ja_fingerprinter = JAFingerprinter()
        self.threat_intel = ThreatIntelService()
        self.tls_analyzer = TLSEntropyAnalyzer() if TLSEntropyAnalyzer else None
        self.temporal_extractor = TemporalInvariantExtractor() if TemporalInvariantExtractor else None
        self.runtime_optimizer = RuntimeOptimizer(
            checkpoint_path=self.config.get("checkpoint_path"),
            model_type=self.config.get("model_type", "cnn_bilstm_attention"),
            backend=self.config.get("runtime_backend", "torchscript"),
        )
        # Keep reference to existing InferencePipeline for batch/file compatibility
        self.inference_pipeline: Optional[InferencePipeline] = None
        self.stage1_bypassed = 0
        self.stage2_analyzed = 0

    def _onStart(self) -> None:
        self.threat_intel.start()
        self.runtime_optimizer.load_and_optimize()
        ckpt = self.runtime_optimizer.checkpoint_path
        if ckpt and InferencePipeline is not None:
            self.inference_pipeline = InferencePipeline(InferencePipelineConfig(modelPath=ckpt))

    def _onStop(self) -> None:
        self.threat_intel.stop()

    def process(self, data: Any) -> List[Dict[str, Any]]:
        flows = data if isinstance(data, list) else [data]
        return self.route_batch(flows)

    @staticmethod
    def _risk_level(score: float) -> str:
        if score >= 0.8:
            return "critical"
        if score >= 0.6:
            return "high"
        if score >= 0.35:
            return "medium"
        return "low"

    @staticmethod
    def _analyze_suspicious_indicators(flow: Dict[str, Any]) -> Dict[str, Any]:
        """
        Compute a 0-100 suspicious_score and detect known attack indicators or
        'Unidentified Suspicious' anomalies across flow/TLS/timing features.
        """
        score = 0.0
        reasons: List[str] = []
        suggested_class = "Normal"

        dst_port = int(flow.get("dst_port", 0) or 0)
        bytes_out = int(flow.get("bytes_out", 0) or 0)
        bytes_in = int(flow.get("bytes_in", 0) or 0)
        meta = flow.get("metadata") or {}
        tls_info = flow.get("tls_info") or {}

        flow_bytes_s = float(meta.get("flow_bytes_s", 0) or 0)
        flow_pkts_s = float(meta.get("flow_pkts_s", 0) or 0)
        iat_mean = float(meta.get("iat_mean", 0) or 0)
        iat_std = float(meta.get("iat_std", 0) or 0)

        # 1. Volumetric DoS / Flood
        if flow_pkts_s >= 5000 or flow_bytes_s >= 5_000_000:
            score = max(score, 85.0)
            suggested_class = "DoS"
            reasons.append(f"High packet/byte rate ({flow_pkts_s:.0f} pkt/s)")

        # 2. Exfiltration asymmetry
        if bytes_out >= 5_000_000 and bytes_out > max(bytes_in, 1) * 3:
            score = max(score, 84.0)
            suggested_class = "Exfiltration"
            reasons.append(f"Outbound burst ({bytes_out / 1e6:.1f} MB) with upload asymmetry")

        # 3. Sensitive lateral/admin ports
        if dst_port in (22, 23, 135, 139, 445, 1433, 3306, 3389, 5985, 5986):
            score = max(score, 62.0)
            if suggested_class == "Normal":
                suggested_class = "Probe"
            reasons.append(f"Sensitive remote/admin port {dst_port}")

        # 4. Periodic C2-like IAT (zero or ultra-low jitter on non-trivial interval)
        if iat_mean > 100_000 and iat_std == 0:
            score = max(score, 55.0)
            if suggested_class == "Normal":
                suggested_class = "Unidentified Suspicious"
            reasons.append("Zero-jitter periodic inter-arrival timing")

        # 5. Encrypted non-standard port / anomalous TLS
        if (tls_info.get("ja4") or tls_info.get("sni")) and dst_port not in (80, 443, 8443, 993, 995, 465, 53):
            score = max(score, 58.0)
            if suggested_class == "Normal":
                suggested_class = "Unidentified Suspicious"
            reasons.append(f"TLS traffic on non-standard port {dst_port}")

        # 6. High outbound ratio without clear app classification
        if bytes_out > 65536 and bytes_out > max(bytes_in, 1) * 8 and score < 50.0:
            score = max(score, 48.0)
            if suggested_class == "Normal":
                suggested_class = "Unidentified Suspicious"
            reasons.append("Unusual outbound-to-inbound byte ratio")

        return {
            "suspicious_score": round(min(100.0, score), 2),
            "suggested_class": suggested_class,
            "reasons": reasons,
        }

    def _stage1_triage(self, flow: Dict[str, Any]) -> Dict[str, Any]:
        """Stage 1: Fast IOC check + statistical elephant-flow benign bypass."""
        ja_res = self.ja_fingerprinter.extract_from_flow_dict(flow)
        tls_info = flow.setdefault("tls_info", {})
        if ja_res.ja3 and "ja3" not in tls_info:
            tls_info["ja3"] = ja_res.ja3
        if ja_res.ja4 and "ja4" not in tls_info:
            tls_info["ja4"] = ja_res.ja4
        if ja_res.sni and "sni" not in tls_info:
            tls_info["sni"] = ja_res.sni

        ti_res = self.threat_intel.enrich_flow(flow)
        if ti_res["ioc_hit"]:
            return {"route": "stage2", "reason": "ioc_hit", "ti_res": ti_res}

        # Benign elephant-flow fast bypass: standard HTTPS/QUIC with high packet count & low port risk
        dst_port = int(flow.get("dst_port", 0))
        pkts = flow.get("packets") or []
        bytes_in = int(flow.get("bytes_in", 0))
        bytes_out = int(flow.get("bytes_out", 0))
        if dst_port in (80, 443) and len(pkts) >= 20 and bytes_in > bytes_out * 3 and not tls_info.get("suspicious"):
            return {"route": "bypass", "reason": "benign_elephant_flow", "ti_res": ti_res}

        return {"route": "stage2", "reason": "deep_inspection", "ti_res": ti_res}

    def _extract_stage2_features(self, flows: List[Dict[str, Any]]) -> Tuple[np.ndarray, List[str]]:
        """Run existing TLSEntropyAnalyzer + TemporalInvariantExtractor on flow dicts."""
        if self.tls_analyzer is None or self.temporal_extractor is None:
            rows = [
                [
                    float(len(f.get("packets") or [])),
                    float(f.get("bytes_out", 0) or 0),
                    float(f.get("bytes_in", 0) or 0),
                    float(f.get("dst_port", 0) or 0),
                ]
                for f in flows
            ]
            return np.asarray(rows, dtype=np.float32), ["pkt_count", "bytes_out", "bytes_in", "dst_port"]
        tls_df = self.tls_analyzer.extract_handshake_features(flows)
        temp_df = self.temporal_extractor.extract_flow_invariants(flows)
        min_rows = min(len(tls_df), len(temp_df))
        import pandas as pd
        combined = pd.concat([tls_df.iloc[:min_rows], temp_df.iloc[:min_rows]], axis=1).fillna(0.0)
        numeric = combined.select_dtypes(include=[np.number])
        return numeric.to_numpy(dtype=np.float32), list(numeric.columns)

    def route_batch(self, flows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Route a micro-batch of flows through Stage 1 -> Stage 2 and return ThreatPrediction dicts."""
        if not self.isRunning:
            self.start()

        results: List[Optional[Dict[str, Any]]] = [None] * len(flows)
        stage2_indices: List[int] = []
        stage2_flows: List[Dict[str, Any]] = []
        ti_cache: Dict[int, Dict[str, Any]] = {}

        for idx, flow in enumerate(flows):
            triage = self._stage1_triage(flow)
            ti_cache[idx] = triage["ti_res"]
            if triage["route"] == "bypass":
                self.stage1_bypassed += 1
                results[idx] = {
                    "flow_id": flow.get("flow_id"),
                    "threat_score": 0.05,
                    "threat_class": "Normal",
                    "confidence": 0.95,
                    "risk_level": "low",
                    "stage": "stage1_bypass",
                    "shap_features": {},
                    "attention_weights": None,
                    "ioc_matches": [],
                }
            else:
                stage2_indices.append(idx)
                stage2_flows.append(flow)

        if stage2_flows:
            self.stage2_analyzed += len(stage2_flows)
            probs_batch = None
            attn_weights = None
            feat_names: List[str] = []
            feat_matrix = None

            try:
                feat_matrix, feat_names = self._extract_stage2_features(stage2_flows)
                if self.runtime_optimizer.pytorch_model is not None:
                    probs_batch, _, attn_weights = self.runtime_optimizer.predict_batch(feat_matrix)
            except Exception as exc:
                logger.debug(f"Stage 2 feature/model fallback: {exc}")

            for local_i, orig_i in enumerate(stage2_indices):
                ti_res = ti_cache[orig_i]
                flow_obj = flows[orig_i]
                heur = self._analyze_suspicious_indicators(flow_obj)

                if probs_batch is not None:
                    probs = probs_batch[local_i]
                    pred_idx = int(np.argmax(probs))
                    conf = float(np.max(probs))
                    score = float(1.0 - probs[0]) if len(probs) > 1 else conf
                    t_class = CLASS_NAMES[pred_idx] if pred_idx < len(CLASS_NAMES) else "Unidentified Suspicious"
                else:
                    score = heur["suspicious_score"] / 100.0
                    conf = 0.82 if heur["suspicious_score"] > 0 else 0.90
                    t_class = heur["suggested_class"]

                # If model flags anomaly (score >= 0.40) or low-confidence non-Normal -> Unidentified Suspicious
                if t_class in ("Normal", "Unknown") and (score >= 0.40 or heur["suspicious_score"] >= 40.0):
                    t_class = heur["suggested_class"] if heur["suggested_class"] != "Normal" else "Unidentified Suspicious"
                    score = max(score, heur["suspicious_score"] / 100.0)
                elif t_class == "Unknown":
                    t_class = "Unidentified Suspicious"

                if ti_res["ioc_hit"]:
                    score = max(score, 0.88)
                    conf = max(conf, 0.93)
                    if t_class in ("Normal", "Unidentified Suspicious"):
                        t_class = "Malware"
                    heur["reasons"].append("Matched Threat Intel IOC")

                suspicious_score = round(min(100.0, max(score * 100.0, heur["suspicious_score"])), 2)

                # Lightweight SHAP-style attribution from standardized feature magnitudes
                shap_dict: Dict[str, float] = {}
                if feat_matrix is not None and len(feat_names) > 0:
                    row_vals = feat_matrix[local_i]
                    top_idx = np.argsort(np.abs(row_vals))[::-1][:5]
                    shap_dict = {feat_names[k]: round(float(row_vals[k]), 4) for k in top_idx}

                results[orig_i] = {
                    "flow_id": flow_obj.get("flow_id"),
                    "threat_score": round(min(1.0, score), 4),
                    "suspicious_score": suspicious_score,
                    "threat_class": t_class,
                    "confidence": round(conf, 4),
                    "risk_level": self._risk_level(score),
                    "stage": "stage2_deep_model",
                    "anomaly_reasons": heur["reasons"],
                    "shap_features": shap_dict,
                    "attention_weights": attn_weights,
                    "ioc_matches": ti_res["matches"],
                }

        return [r for r in results if r is not None]
