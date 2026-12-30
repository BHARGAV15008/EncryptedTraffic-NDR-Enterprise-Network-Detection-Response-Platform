"""
Stateful Entity-Centric Risk Engine.

Consumes ThreatPrediction outputs from the existing InferencePipeline /
EnterpriseInferenceRouter and maintains rolling per-Host, per-IP, and
per-Subnet risk scores in Redis with MITRE ATT&CK correlation.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from correlation.entityScorer import EntityScorerService, HostProfile


class EntityRiskEngine(EntityScorerService):
    """
    Enterprise Entity Risk Engine consuming ThreatPrediction dicts
    and correlating C2 Beaconing, Lateral Movement, and Data Exfiltration.
    """

    def consume_prediction(
        self,
        flow: Dict[str, Any],
        threat_prediction: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Consume a single ThreatPrediction output from InferencePipeline/Router."""
        return self.correlate_flow(flow=flow, ml_prediction=threat_prediction)

    def consume_batch(
        self,
        flows: List[Dict[str, Any]],
        threat_predictions: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """Consume a micro-batch of flows and their ThreatPrediction outputs."""
        return [
            self.consume_prediction(flow, pred)
            for flow, pred in zip(flows, threat_predictions)
        ]


__all__ = ["EntityRiskEngine", "HostProfile"]
