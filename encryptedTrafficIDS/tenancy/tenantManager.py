"""
Multi-Tenant Control Plane, RBAC, and JWT/API-Key Authentication for Commercial NDR.

Provides strict tenant isolation (tenant_id, site_id, sensor_id), role-based
access control (SuperAdmin, TenantAdmin, SOCAnalyst, ReadOnlyAuditor), and
one-time sensor enrollment tokens.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import uuid
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any, Dict, List, Optional, Set


class Role(str, Enum):
    SUPER_ADMIN = "SuperAdmin"
    TENANT_ADMIN = "TenantAdmin"
    SOC_ANALYST = "SOCAnalyst"
    READ_ONLY_AUDITOR = "ReadOnlyAuditor"


ROLE_PERMISSIONS: Dict[Role, Set[str]] = {
    Role.SUPER_ADMIN: {
        "tenants:manage", "license:manage", "sensors:manage", "alerts:read",
        "soar:execute", "pcap:download", "settings:write",
    },
    Role.TENANT_ADMIN: {
        "sensors:manage", "alerts:read", "soar:execute", "pcap:download", "settings:write",
    },
    Role.SOC_ANALYST: {
        "alerts:read", "soar:execute", "pcap:download",
    },
    Role.READ_ONLY_AUDITOR: {
        "alerts:read",
    },
}


@dataclass
class Tenant:
    tenant_id: str
    name: str
    plan: str = "Enterprise"
    created_at: float = field(default_factory=time.time)
    sites: List[str] = field(default_factory=lambda: ["default-site"])

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class UserAccount:
    username: str
    password_hash: str
    role: Role
    tenant_id: str
    email: str = ""

    def to_public_dict(self) -> Dict[str, Any]:
        return {
            "username": self.username,
            "role": self.role.value,
            "tenant_id": self.tenant_id,
            "email": self.email,
            "permissions": sorted(ROLE_PERMISSIONS.get(self.role, set())),
        }


@dataclass
class EnrollmentToken:
    token: str
    tenant_id: str
    site_id: str
    expires_at: float
    used: bool = False


class TenantManager:
    """Manages customer tenants, RBAC users, JWTs, API keys, and sensor enrollment tokens."""

    def __init__(self, jwt_secret: Optional[str] = None) -> None:
        self._jwt_secret = (jwt_secret or os.getenv("NDR_JWT_SECRET", "ndr-enterprise-jwt-secret-change-me")).encode("utf-8")
        self.tenants: Dict[str, Tenant] = {}
        self.users: Dict[str, UserAccount] = {}
        self.api_keys: Dict[str, Dict[str, str]] = {}
        self.enrollment_tokens: Dict[str, EnrollmentToken] = {}
        self._seed_defaults()

    @staticmethod
    def _hash_password(password: str) -> str:
        return hashlib.sha256(password.encode("utf-8")).hexdigest()

    def _seed_defaults(self) -> None:
        self.create_tenant("acme-corp", "Acme Enterprise Corp", plan="Enterprise")
        self.create_tenant("globex-fin", "Globex Financial Services", plan="Enterprise")

        self.create_user("superadmin", "admin123", Role.SUPER_ADMIN, "acme-corp", "superadmin@ndr.local")
        self.create_user("alice.acme", "acme123", Role.TENANT_ADMIN, "acme-corp", "alice@acme.example")
        self.create_user("bob.globex", "globex123", Role.SOC_ANALYST, "globex-fin", "bob@globex.example")
        self.create_user("auditor.acme", "audit123", Role.READ_ONLY_AUDITOR, "acme-corp", "audit@acme.example")

    def create_tenant(self, tenant_id: str, name: str, plan: str = "Enterprise") -> Tenant:
        if tenant_id in self.tenants:
            return self.tenants[tenant_id]
        t = Tenant(tenant_id=tenant_id, name=name, plan=plan)
        self.tenants[tenant_id] = t
        return t

    def list_tenants(self) -> List[Dict[str, Any]]:
        return [t.to_dict() for t in self.tenants.values()]

    def create_user(self, username: str, password: str, role: Role, tenant_id: str, email: str = "") -> UserAccount:
        user = UserAccount(
            username=username,
            password_hash=self._hash_password(password),
            role=role,
            tenant_id=tenant_id,
            email=email,
        )
        self.users[username] = user
        return user

    def authenticate(self, username: str, password: str) -> Optional[Dict[str, Any]]:
        user = self.users.get(username)
        if not user or user.password_hash != self._hash_password(password):
            return None
        token = self.issue_jwt(user)
        return {"token": token, "user": user.to_public_dict()}

    def issue_jwt(self, user: UserAccount, ttl_seconds: int = 86400) -> str:
        header = base64.urlsafe_b64encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode()).decode().rstrip("=")
        payload = base64.urlsafe_b64encode(json.dumps({
            "sub": user.username,
            "role": user.role.value,
            "tenant_id": user.tenant_id,
            "exp": int(time.time()) + ttl_seconds,
        }).encode()).decode().rstrip("=")
        signing_input = f"{header}.{payload}".encode("utf-8")
        sig = base64.urlsafe_b64encode(hmac.new(self._jwt_secret, signing_input, hashlib.sha256).digest()).decode().rstrip("=")
        return f"{header}.{payload}.{sig}"

    def verify_jwt(self, token: str) -> Optional[Dict[str, Any]]:
        try:
            parts = token.split(".")
            if len(parts) != 3:
                return None
            header_b64, payload_b64, sig_b64 = parts
            signing_input = f"{header_b64}.{payload_b64}".encode("utf-8")
            expected_sig = base64.urlsafe_b64encode(
                hmac.new(self._jwt_secret, signing_input, hashlib.sha256).digest()
            ).decode().rstrip("=")
            if not hmac.compare_digest(sig_b64, expected_sig):
                return None
            padded = payload_b64 + "=" * (-len(payload_b64) % 4)
            claims = json.loads(base64.urlsafe_b64decode(padded.encode("utf-8")))
            if claims.get("exp", 0) < time.time():
                return None
            return claims
        except Exception:
            return None

    def create_enrollment_token(self, tenant_id: str, site_id: str = "default-site", ttl_seconds: int = 3600) -> EnrollmentToken:
        tok = f"enr_{secrets.token_urlsafe(24)}"
        et = EnrollmentToken(
            token=tok,
            tenant_id=tenant_id,
            site_id=site_id,
            expires_at=time.time() + ttl_seconds,
        )
        self.enrollment_tokens[tok] = et
        return et

    def consume_enrollment_token(self, token: str) -> Optional[EnrollmentToken]:
        et = self.enrollment_tokens.get(token)
        if not et or et.used or et.expires_at < time.time():
            return None
        et.used = True
        return et

    def issue_sensor_api_key(self, tenant_id: str, site_id: str, sensor_id: str) -> str:
        api_key = f"ndr_sk_{secrets.token_hex(20)}"
        self.api_keys[api_key] = {"tenant_id": tenant_id, "site_id": site_id, "sensor_id": sensor_id}
        return api_key

    def verify_sensor_api_key(self, api_key: str) -> Optional[Dict[str, str]]:
        return self.api_keys.get(api_key)

    @staticmethod
    def has_permission(role_str: str, permission: str) -> bool:
        try:
            role = Role(role_str)
        except ValueError:
            return False
        return permission in ROLE_PERMISSIONS.get(role, set())
