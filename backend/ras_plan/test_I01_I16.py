import subprocess

import pytest
from sqlalchemy import inspect

from src.enums.perms import AccessPerms


def register_payload(prefix="integration"):
    import uuid
    u = uuid.uuid4().hex[:10]
    return {
        "name": f"{prefix}-{u}",
        "email": f"{prefix}-{u}@example.test",
        "login": f"{prefix}_{u}",
        "password": "Aa12345!",
    }


@pytest.mark.integration
def test_I01_registration_creates_user_session_and_tokens(client, db_session):
    p = register_payload("i1")
    response = client.post("/api/users/register", json=p, headers={"User-Agent": "I1", "X-Real-IP": "192.0.2.21"})
    assert response.status_code == 200
    body = response.json()
    assert body["access_token"] and body["refresh_token"] and body["token_type"] == "Bearer"


@pytest.mark.integration
async def test_I02_login_by_login_and_email(client, user):
    by_login = client.post("/api/users/login", data={"username": user.login, "password": "Aa12345!"})
    by_email = client.post("/api/users/login", data={"username": user.email, "password": "Aa12345!"})
    assert by_login.status_code == 200 and by_email.status_code == 200
    assert by_login.json()["access_token"] and by_email.json()["access_token"]


@pytest.mark.integration
async def test_I03_refresh_session_then_retry_protected_request(client, refresh_session, user, token_provider):
    response = client.post("/api/users/refresh", json={"refresh_token": refresh_session.refresh_token}, headers={"X-Real-IP": refresh_session.ip_addr, "User-Agent": refresh_session.browser})
    assert response.status_code == 200
    new_access = response.json()["access_token"]
    profile = client.get("/api/users/me", headers={"Authorization": f"Bearer {new_access}"})
    assert profile.status_code == 200


@pytest.mark.integration
async def test_I04_client_server_authorization_contract(client, project):
    assert client.get("/api/projects").status_code == 401
    assert client.get(f"/api/projects/{project.guid}", headers={"Authorization": "Bearer invalid"}).status_code == 401


@pytest.mark.integration
async def test_I05_create_project_assigns_owner(client, auth_headers, user, db_session, project):
    payload = {"name": "I5 project", "customer": "Customer", "abstract": "Description"}
    response = client.post("/api/projects", json=payload, headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == payload["name"]
    assert body["role"] == "owner"
    assert body["owner_name"] == user.name


@pytest.mark.integration
async def test_I06_project_list_isolated_by_membership(client, auth_headers, user, member_user, project, token_provider):
    user2_token = token_provider.create_token(member_user, 2)
    own = client.get("/api/projects", headers=auth_headers)
    other = client.get("/api/projects", headers={"Authorization": f"Bearer {user2_token}"})
    assert own.status_code == 200 and other.status_code == 200
    assert str(project.guid) in {x["guid"] for x in own.json()}
    assert str(project.guid) not in {x["guid"] for x in other.json()}


@pytest.mark.integration
async def test_I07_edit_project_persists(client, auth_headers, project):
    payload = {"customer": "Updated I7", "abstract": "Updated paragraph 1\nUpdated paragraph 2"}
    response = client.put(f"/api/projects/{project.guid}", json=payload, headers=auth_headers)
    assert response.status_code == 200
    fresh = client.get(f"/api/projects/{project.guid}", headers=auth_headers)
    assert fresh.status_code == 200
    assert fresh.json()["customer"] == payload["customer"]
    assert fresh.json()["abstract"] == payload["abstract"]


@pytest.mark.integration
async def test_I08_members_and_roles_cycle(client, auth_headers, project, member_user, reader_user):
    add_member = client.post(f"/api/projects/{project.guid}/users", json={"user_guid": str(member_user.guid), "role": "MEMBER"}, headers=auth_headers)
    add_reader = client.post(f"/api/projects/{project.guid}/users", json={"user_guid": str(reader_user.guid), "role": "READER"}, headers=auth_headers)
    assert add_member.status_code == 200 and add_reader.status_code == 200
    listed = client.get(f"/api/projects/{project.guid}/users", headers=auth_headers)
    assert listed.status_code == 200
    roles = {x["role"] for x in listed.json()}
    assert roles >= {"owner", "member", "reader"}
    updated = client.put(f"/api/projects/{project.guid}/users/{reader_user.guid}", json={"role": "MEMBER"}, headers=auth_headers)
    assert updated.status_code == 200
    removed = client.delete(f"/api/projects/{project.guid}/users/{reader_user.guid}", headers=auth_headers)
    assert removed.status_code == 200
    self_delete = client.delete(f"/api/projects/{project.guid}/users/{project.created_by}", headers=auth_headers)
    assert self_delete.status_code == 403


@pytest.mark.integration
async def test_I09_role_matrix_for_projects_and_requirements(client, auth_headers, project, member_user, reader_user, token_provider, requirement):
    member = {"Authorization": f"Bearer {token_provider.create_token(member_user, 2)}"}
    reader = {"Authorization": f"Bearer {token_provider.create_token(reader_user, 3)}"}
    assert client.get(f"/api/projects/{project.guid}", headers=reader).status_code == 200
    assert client.put(f"/api/projects/{project.guid}", json={"customer": "member"}, headers=member).status_code == 200
    # The report's acceptance criterion is 403 for READER. Current project code is intentionally exercised here.
    response = client.delete(f"/api/requirements/{requirement.guid}", headers=reader)
    assert response.status_code == 403


@pytest.mark.integration
async def test_I10_create_functional_requirement(client, auth_headers, project):
    response = client.post(f"/api/projects/{project.guid}/requirements", json={"title": "I10", "description": "FT", "priority": 1, "is_functional": True}, headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["is_functional"] is True
    assert body["alias"].startswith("ФТ")
    assert body["project_guid"] == str(project.guid)


@pytest.mark.integration
async def test_I11_create_functional_constraint(client, auth_headers, project):
    response = client.post(f"/api/projects/{project.guid}/requirements", json={"title": "I11", "description": "FO", "priority": 1, "is_functional": False}, headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["is_functional"] is False
    assert body["alias"].startswith("ФО")


@pytest.mark.integration
async def test_I12_requirement_list_and_logical_delete(client, auth_headers, project, requirement):
    listed = client.get(f"/api/projects/{project.guid}/requirements", headers=auth_headers)
    assert listed.status_code == 200
    assert str(requirement.guid) in {x["guid"] for x in listed.json()}
    deleted = client.delete(f"/api/requirements/{requirement.guid}", headers=auth_headers)
    assert deleted.status_code == 200
    active = client.get(f"/api/projects/{project.guid}/requirements", headers=auth_headers)
    all_items = client.get(f"/api/projects/{project.guid}/requirements?show_deleted=true", headers=auth_headers)
    assert str(requirement.guid) not in {x["guid"] for x in active.json()}
    assert str(requirement.guid) in {x["guid"] for x in all_items.json()}


@pytest.mark.integration
async def test_I13_edit_requirement_and_reader_denial(client, auth_headers, reader_user, token_provider, requirement):
    updated = client.put(f"/api/requirements/{requirement.guid}", json={"title": "I13 updated", "description": "Updated", "priority": 2}, headers=auth_headers)
    assert updated.status_code == 200
    reader = {"Authorization": f"Bearer {token_provider.create_token(reader_user, 3)}"}
    denied = client.put(f"/api/requirements/{requirement.guid}", json={"title": "Reader"}, headers=reader)
    assert denied.status_code == 403


@pytest.mark.integration
async def test_I14_delete_requirement_permissions(client, auth_headers, token_provider, reader_user, reader_requirement, requirement):
    owner_delete = client.delete(f"/api/requirements/{requirement.guid}", headers=auth_headers)
    assert owner_delete.status_code == 200
    reader = {"Authorization": f"Bearer {token_provider.create_token(reader_user, 3)}"}
    reader_delete = client.delete(f"/api/requirements/{reader_requirement.guid}", headers=reader)
    assert reader_delete.status_code == 403


@pytest.mark.integration
async def test_I15_dashboard_stats_match_repository_contract(client, auth_headers, project, requirement):
    response = client.get(f"/api/projects/{project.guid}/stats", headers=auth_headers)
    assert response.status_code == 200
    stats = response.json()
    assert all(k in stats for k in ["common_stats", "annotation_stats", "abstract_length", "abstract_paragraph_count", "requirement_stats", "ft_count", "fo_count"])
    assert stats["ft_count"] >= 1
    assert stats["fo_count"] >= 0


@pytest.mark.integration
async def test_I16_alembic_orm_repository_compatibility(settings, db_engine):
    # The project uses ten Alembic revisions; the operational migration check is part of the test.
    backend_dir = __import__("pathlib").Path(__file__).resolve().parents[2]
    result = subprocess.run(["alembic", "current"], cwd=backend_dir, capture_output=True, text=True, check=True)
    assert result.returncode == 0
    assert "head" in result.stdout.lower() or "head" in result.stderr.lower()
    async with db_engine.connect() as conn:
        names = await conn.run_sync(lambda sync_conn: inspect(sync_conn).get_table_names())
    assert {"users", "usersessions", "projects", "projectmemberships", "requirements"}.issubset(names)
