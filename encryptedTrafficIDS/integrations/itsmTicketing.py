"""
Enterprise ITSM Ticketing Connectors (Jira & ServiceNow) for NDR Incidents.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import urllib.request
from typing import Any, Dict, Optional

from services.baseService import BaseService

logger = logging.getLogger(__name__)


class ITSMService(BaseService):
    """Creates Jira issues or ServiceNow incidents for HIGH/CRITICAL NDR alerts."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        super().__init__("ITSMService", config or {})
        self.tickets_created = 0

    def _onStart(self) -> None:
        pass

    def _onStop(self) -> None:
        pass

    def process(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return self.create_ticket(data)

    def create_ticket(self, alert: Dict[str, Any]) -> Dict[str, Any]:
        summary = f"[NDR {str(alert.get('severity', 'HIGH')).upper()}] {alert.get('threat_class')} on {alert.get('src_ip')}"
        description = alert.get("narrative") or f"Risk={alert.get('risk_score')}, MITRE={alert.get('mitre_techniques')}"
        results: Dict[str, Any] = {"summary": summary}

        jira_url = self.config.get("jira_url") or os.getenv("JIRA_URL", "")
        if jira_url:
            try:
                auth = base64.b64encode(f"{os.getenv('JIRA_USER', '')}:{os.getenv('JIRA_TOKEN', '')}".encode()).decode()
                payload = {
                    "fields": {
                        "project": {"key": self.config.get("jira_project", "SEC")},
                        "summary": summary,
                        "description": description,
                        "issuetype": {"name": "Incident"},
                    }
                }
                req = urllib.request.Request(
                    f"{jira_url.rstrip('/')}/rest/api/2/issue",
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json", "Authorization": f"Basic {auth}"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    results["jira"] = json.loads(resp.read().decode("utf-8"))
                    self.tickets_created += 1
            except Exception as exc:
                results["jira_error"] = str(exc)

        snow_url = self.config.get("servicenow_url") or os.getenv("SERVICENOW_URL", "")
        if snow_url:
            try:
                payload = {"short_description": summary, "description": description, "urgency": "1"}
                req = urllib.request.Request(
                    f"{snow_url.rstrip('/')}/api/now/table/incident",
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    results["servicenow"] = json.loads(resp.read().decode("utf-8"))
                    self.tickets_created += 1
            except Exception as exc:
                results["servicenow_error"] = str(exc)

        return results
