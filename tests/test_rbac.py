"""Tests for RBAC helpers."""

import pytest
from fastapi import HTTPException

from app.models import Role, User
from app.utils.rbac import (
    can_manage_user,
    has_permission,
    require_roles,
    role_level,
)


def _user(role: str) -> User:
    return User(id=1, username=role, password_hash="", role=role)


def test_role_level():
    assert role_level("superadmin") == 3
    assert role_level("admin") == 2
    assert role_level("viewer") == 1
    assert role_level("nope") == 0


def test_has_permission():
    sa = _user("superadmin")
    assert has_permission(sa, "delete_user")
    admin = _user("admin")
    assert has_permission(admin, "score")
    assert not has_permission(admin, "delete_user")
    assert not has_permission(admin, "manage_ai_models")
    viewer = _user("viewer")
    assert has_permission(viewer, "view")
    assert not has_permission(viewer, "score")
    assert not has_permission(viewer, "upload_resume")


def test_can_manage_user():
    sa = _user("superadmin")
    admin = _user("admin")
    viewer = _user("viewer")
    other_sa = User(id=2, username="other", password_hash="", role="superadmin")
    assert can_manage_user(sa, other_sa)
    assert can_manage_user(admin, viewer)
    assert not can_manage_user(admin, other_sa)
    assert not can_manage_user(viewer, viewer)


def test_require_roles_dependency():
    dep = require_roles(Role.SuperAdmin)
    assert dep(user=_user("superadmin")).role == "superadmin"
    with pytest.raises(HTTPException) as exc:
        dep(user=_user("viewer"))
    assert exc.value.status_code == 403
