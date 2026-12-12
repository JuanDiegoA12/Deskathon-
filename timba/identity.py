"""Server-side identities and credentials for the loopback service."""

import re
from dataclasses import dataclass, field
from enum import StrEnum
from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID


class AccessProfile(StrEnum):
    LOCAL = "local"
    MULTIUSER = "multiuser"


class Role(StrEnum):
    OPERATOR = "operator"
    ADMIN = "admin"


class IdentityDenied(PermissionError):
    """The requesting identity is missing or lacks the management role."""


@dataclass(frozen=True)
class Actor:
    user_id: UUID
    name: str
    role: Role
    verifier: bytes = field(repr=False)


@dataclass(frozen=True)
class IssuedCredential:
    actor: Actor
    token: str = field(repr=False)


def identity_name(name: str) -> str:
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", name):
        raise ValueError("Usa un nombre de usuario de 1 a 64 caracteres alfanuméricos, guiones o guiones bajos.")
    return name.lower()


def issue_credential(user_id: UUID, name: str, role: Role) -> IssuedCredential:
    token = token_urlsafe(32)
    return IssuedCredential(Actor(user_id, name, role, sha256(token.encode("ascii")).digest()), token)


def credential_verifier(token: str) -> bytes | None:
    if not re.fullmatch(r"[a-zA-Z0-9_-]{43}", token):
        return None
    return sha256(token.encode("ascii")).digest()
