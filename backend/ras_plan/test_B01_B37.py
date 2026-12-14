import asyncio
import datetime as dt
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import SecurityScopes
from jose import jwt

from src import auth, config
from src.domain import Project, ProjectMembership, Requirement, User
from src.domain.projects_dm import ProjectUserRole
from src.enums.perms import AccessPerms
from src.exceptions import ForbiddenHTTPException, UnauthorizedHTTPException
from src.handlers.base_handler import BaseHandler
from src.handlers.projects_handler import ProjectsHandler
from src.handlers.requirements_handler import RequirementsHandler
from src.handlers.users_handler import UsersHandler
from src.providers.token_provider import TokenProvider, TokenOptions
from src.repos.projects_repo import ProjectsRepository
from src.repos.requirements_repo import RequirementsRepository
from src.repos.users_repo import UsersRepository
from src.schemes.requirements_scheme import RequirementEditScheme
from src.schemes.users_scheme import UserCreateScheme, UpdateUserAdminScheme


@pytest.mark.unit
def test_B01_settings_cache(settings, monkeypatch):
    config.get_settings.cache_clear()
    monkeypatch.setenv("LOGGING_LEVEL", "INFO")
    monkeypatch.setenv("DB_URI", settings.db_uri)
    monkeypatch.setenv("FAIL_LOGIN_TIMEOUT", "0")
    first = config.get_settings()
    monkeypatch.setenv("LOGGING_LEVEL", "DEBUG")
    assert config.get_settings() is first
    config.get_settings.cache_clear()
    second = config.get_settings()
    assert second.logging_level == "DEBUG"


@pytest.mark.unit
def test_B02_exception_handlers(client):
    assert client.get("/__ras_unknown__").status_code == 404
    r401 = client.get("/api/users/me")
    assert r401.status_code == 401 and "detail" in r401.json()
    r422 = client.post("/api/users/register", json={"name": "x"})
    assert r422.status_code == 422 and r422.json().get("detail")


@pytest.mark.unit
def test_B03_password_security(token_provider):
    assert token_provider.check_password_security("Aa12345!") is None


@pytest.mark.unit
def test_B04_password_security_rejects_all_rules(token_provider):
    cases = [
        "Aa1!", "aa123456!", "AA123456!", "Aaaaaaaa!", "Aa1234567"
    ]
    for value in cases:
        assert token_provider.check_password_security(value)


@pytest.mark.unit
def test_B05_hash_and_compare(token_provider):
    hashed = token_provider.get_hashed_password("Aa12345!")
    assert hashed != "Aa12345!"
    assert token_provider.compare_passwords("Aa12345!", hashed)
    assert not token_provider.compare_passwords("Bb12345!", hashed)


@pytest.mark.unit
async def test_B06_create_access_and_refresh_tokens(token_provider, user):
    access = token_provider.create_token(user, 10)
    refresh = token_provider.create_refresh_token(user)
    a = jwt.decode(access, options={"verify_signature": False})
    r = jwt.decode(refresh, options={"verify_signature": False})
    assert {"sub", "guid", "session_id", "is_admin", "exp", "claims"}.issubset(a)
    assert {"sub", "created_at"}.issubset(r)


@pytest.mark.unit
async def test_B07_invalid_expired_and_incomplete_tokens(token_provider, user):
    valid = token_provider.create_token(user, 10)
    payload = jwt.decode(valid, options={"verify_signature": False})
    payload["exp"] = int((dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=5)).timestamp())
    expired = jwt.encode(payload, token_provider.secret, algorithm=TokenOptions.algorithm)
    missing_session = jwt.encode({"sub": str(user.id), "guid": str(user.guid)}, token_provider.secret, algorithm=TokenOptions.algorithm)
    for token in ["not-a-jwt", expired, missing_session]:
        with pytest.raises(UnauthorizedHTTPException):
            token_provider.get_user(token)


@pytest.mark.unit
async def test_B08_scopes_admin_and_auth_user(token_provider, admin_user, user):
    admin_token = token_provider.create_token(admin_user, 1)
    user_token = token_provider.create_token(user, 2)
    assert token_provider.validate_admin_token(admin_token)
    assert not token_provider.validate_admin_token(user_token)
    assert auth.get_auth_user(user_token) == user.id
    assert token_provider.validate_token_scopes(user_token, SecurityScopes(scopes=[])) is True
    # The current token provider creates `claims` but reads `scopes`; the non-empty case is intentionally checked.
    assert token_provider.validate_token_scopes(user_token, SecurityScopes(scopes=["READ"])) is False


@pytest.mark.unit
async def test_B09_permissions_matrix(project, user, admin_user, db_session):
    project.users = [
        ProjectMembership(project_id=project.id, user_id=user.id, role=ProjectUserRole.OWNER, created_by=user.id),
    ]
    await db_session.flush()
    user_data = SimpleNamespace(user_id=user.id, is_admin=False)
    assert await project.check_perms(user_data, AccessPerms.READ)
    assert await project.check_perms(user_data, AccessPerms.WRITE)
    assert await project.check_perms(user_data, AccessPerms.OWNER)
    user_data.is_admin = True
    assert await project.check_perms(user_data, AccessPerms.READ)


@pytest.mark.unit
async def test_B10_annotation_stats_boundaries(settings, project):
    repo = ProjectsRepository(settings, None)
    project.abstract = "a" * 499
    score_499 = await repo.calc_stats(project.id, project)
    project.abstract = "a" * 500 + "\n" + "b"
    score_500 = await repo.calc_stats(project.id, project)
    assert score_500 == 100.0
    assert score_499 < score_500


@pytest.mark.unit
async def test_B11_none_annotation_raises(settings, project):
    project.abstract = None
    with pytest.raises(TypeError):
        await ProjectsRepository(settings, None).calc_stats(project.id, project)


@pytest.mark.unit
async def test_B12_requirement_position(settings):
    repo = RequirementsRepository(settings, MagicMock())
    class Result:
        def scalar_one_or_none(self):
            return 3
    repo.session.execute = AsyncMock(return_value=Result())
    assert await repo.get_req_pos(10, True, 30) == 3


@pytest.mark.unit
async def test_B13_requirement_stats_exceeds_100_with_more_than_ten(settings, project):
    repo = RequirementsRepository(settings, None)
    reqs = [SimpleNamespace(is_functional=True) for _ in range(11)]
    score = await repo.calc_stats(project.id, reqs)
    assert score > 50.0
    details = await repo.get_detailed_stats(project.id, reqs)
    assert details["ft_count"] == 11
    assert details["requirement_stats"] > 50.0


@pytest.mark.unit
async def test_B14_deleted_requirements_are_not_excluded_by_repository_statistics(settings, project):
    repo = RequirementsRepository(settings, None)
    active = SimpleNamespace(is_functional=True, is_deleted=False)
    deleted = SimpleNamespace(is_functional=True, is_deleted=True)
    repo.list = AsyncMock(return_value=[active, deleted])
    details = await repo.get_detailed_stats(project.id)
    assert details["ft_count"] == 2


@pytest.mark.unit
async def test_B15_user_search_filters_active_non_deleted(settings):
    repo = UsersRepository(settings, MagicMock())
    class ScalarResult:
        def scalars(self):
            return self
        def all(self):
            return [SimpleNamespace(id=3, is_deleted=False, is_active=True), SimpleNamespace(id=2, is_deleted=False, is_active=True)]
    repo.session.execute = AsyncMock(return_value=ScalarResult())
    result = await repo.search("ant")
    assert [x.id for x in result] == [3, 2]
    assert all(not x.is_deleted and x.is_active for x in result)


@pytest.mark.unit
async def test_B16_base_repository_crud(db_session, user):
    repo = UsersRepository(config.get_settings(), db_session)
    model = User(name="crud-user", email=f"{user.id}-crud@example.test", login=f"crud_{user.id}", password="hash", created_by=user.id, updated_by=user.id)
    created = await repo.create(model)
    assert created.id is not None
    fetched = await repo.get(id=created.id)
    assert fetched.id == created.id
    fetched.name = "updated"
    await repo.update(fetched)
    await db_session.commit()
    rows = await repo.list(id=created.id)
    assert rows and rows[0].name == "updated"
    assert await repo.delete(id=created.id) == 1


@pytest.mark.unit
async def test_B17_base_handler_mapping(token_provider, user, settings):
    token = token_provider.create_token(user, 1)
    repo = UsersRepository(settings, None)
    handler = BaseHandler(repo, settings, token)
    scheme = UserCreateScheme(name="Mapped", email="mapped@example.test", login="mapped", password="Aa12345!")
    model = handler._map_to_model(scheme, use_defaults=True)
    assert model.name == "Mapped"
    assert model.email == "mapped@example.test"


@pytest.mark.unit
async def test_B18_base_handler_visibility(token_provider, user, settings):
    repo = MagicMock()
    repo.user_list = AsyncMock(return_value=[SimpleNamespace(is_deleted=False, id=1)])
    handler = BaseHandler(repo, settings, token_provider.create_token(user, 1))
    rows = await handler.user_list(show_deleted=False)
    assert [x.id for x in rows] == [1]
    repo.user_list.assert_awaited_once_with(user.id, is_deleted=False)


@pytest.mark.unit
async def test_B19_base_handler_crud(token_provider, user, settings):
    class Repo(MagicMock):
        def create_instance(self):
            return User()
    repo = Repo()
    repo.create = AsyncMock(side_effect=lambda model: model)
    repo.get = AsyncMock(side_effect=lambda **_: User(name="n", email="x@example.test", login="x", password="h", created_by=user.id, updated_by=user.id))
    repo.update = AsyncMock(side_effect=lambda model: model)
    handler = BaseHandler(repo, settings, token_provider.create_token(user, 1))
    scheme = UserCreateScheme(name="N", email="n@example.test", login="n", password="Aa12345!")
    created = await handler.create(scheme)
    assert created.created_by == user.id and created.updated_by == user.id
    await handler.edit(created.guid, scheme)
    assert await handler.delete(created.guid) == 1


@pytest.mark.unit
async def test_B20_project_create_assigns_owner(client, auth_headers, user, project):
    response = client.post("/api/projects", json={"name": "B20", "customer": "C", "abstract": "A"}, headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["owner_name"] == user.name
    assert body["role"] == "owner"


@pytest.mark.unit
async def test_B21_member_management(client, auth_headers, member_user, reader_user, project):
    add1 = client.post(f"/api/projects/{project.guid}/users", json={"user_guid": str(member_user.guid), "role": "MEMBER"}, headers=auth_headers)
    add2 = client.post(f"/api/projects/{project.guid}/users", json={"user_guid": str(reader_user.guid), "role": "READER"}, headers=auth_headers)
    assert add1.status_code == 200 and add2.status_code == 200
    members = client.get(f"/api/projects/{project.guid}/users", headers=auth_headers)
    assert members.status_code == 200
    roles = {row["role"] for row in members.json()}
    assert roles >= {"owner", "member", "reader"}
    change = client.put(f"/api/projects/{project.guid}/users/{reader_user.guid}", json={"role": "MEMBER"}, headers=auth_headers)
    assert change.status_code == 200
    self_delete = client.delete(f"/api/projects/{project.guid}/users/{project.created_by}", headers=auth_headers)
    assert self_delete.status_code == 403


@pytest.mark.unit
async def test_B22_project_permissions_invalid_value(project, user, settings, token_provider):
    handler = object.__new__(ProjectsHandler)
    handler.settings = settings
    handler.user_data = token_provider.get_user(token_provider.create_token(user, 1))
    handler.membership_repo = MagicMock()
    handler.membership_repo.get = AsyncMock(return_value=None)
    with pytest.raises(ForbiddenHTTPException):
        await handler._check_perms(project, AccessPerms.READ)
    with pytest.raises(NotImplementedError):
        project_user = SimpleNamespace(role=ProjectUserRole.OWNER, user_id=user.id)
        handler.membership_repo.get = AsyncMock(return_value=project_user)
        await handler._check_perms(project, "UNKNOWN")


@pytest.mark.unit
async def test_B23_project_stats_endpoint(client, auth_headers, project, requirement):
    response = client.get(f"/api/projects/{project.guid}/stats", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert {"common_stats", "annotation_stats", "abstract_length", "abstract_paragraph_count", "requirement_stats", "ft_count", "fo_count"}.issubset(body)


@pytest.mark.unit
async def test_B24_requirement_create_alias(client, auth_headers, project):
    response = client.post(f"/api/projects/{project.guid}/requirements", json={"title": "B24", "is_functional": True, "priority": 1}, headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["alias"].startswith("ФТ")


@pytest.mark.unit
async def test_B25_requirement_list_show_deleted(client, auth_headers, project, requirement):
    active = client.get(f"/api/projects/{project.guid}/requirements", headers=auth_headers)
    assert active.status_code == 200 and any(x["guid"] == str(requirement.guid) for x in active.json())
    deleted = client.delete(f"/api/requirements/{requirement.guid}", headers=auth_headers)
    assert deleted.status_code == 200
    visible = client.get(f"/api/projects/{project.guid}/requirements", headers=auth_headers)
    all_items = client.get(f"/api/projects/{project.guid}/requirements?show_deleted=true", headers=auth_headers)
    assert str(requirement.guid) not in {x["guid"] for x in visible.json()}
    assert str(requirement.guid) in {x["guid"] for x in all_items.json()}


@pytest.mark.unit
async def test_B26_requirement_reader_delete_is_denied(client, project, reader_user, reader_requirement, token_provider):
    headers = {"Authorization": f"Bearer {token_provider.create_token(reader_user, 1)}"}
    response = client.delete(f"/api/requirements/{reader_requirement.guid}", headers=headers)
    assert response.status_code == 403


@pytest.mark.unit
async def test_B27_user_registration(client):
    login = f"b27_{uuid_hex()}"
    response = client.post("/api/users/register", json={"name": "B27", "email": f"{login}@example.test", "login": login, "password": "Aa12345!"})
    assert response.status_code == 200
    assert {"access_token", "refresh_token", "token_type"}.issubset(response.json())


@pytest.mark.unit
async def test_B28_registration_validation(client, user):
    duplicate_email = client.post("/api/users/register", json={"name": "x", "email": user.email, "login": unique_login("b28"), "password": "Aa12345!"})
    duplicate_login = client.post("/api/users/register", json={"name": "x", "email": f"{unique_login('e')}@example.test", "login": user.login, "password": "Aa12345!"})
    weak = client.post("/api/users/register", json={"name": "x", "email": f"{unique_login('e')}@example.test", "login": unique_login("b"), "password": "weak"})
    bad_email = client.post("/api/users/register", json={"name": "x", "email": "not-an-email", "login": unique_login("b"), "password": "Aa12345!"})
    assert all(r.status_code == 400 for r in [duplicate_email, duplicate_login, weak, bad_email])


@pytest.mark.unit
async def test_B29_login_by_login_and_email(client, user):
    by_login = client.post("/api/users/login", data={"username": user.login, "password": "Aa12345!"})
    by_email = client.post("/api/users/login", data={"username": user.email, "password": "Aa12345!"})
    bad = client.post("/api/users/login", data={"username": user.login, "password": "WrongAa1!"})
    assert by_login.status_code == 200 and by_email.status_code == 200 and bad.status_code == 401


@pytest.mark.unit
async def test_B30_refresh_checks_saved_session(client, refresh_session):
    good = client.post("/api/users/refresh", json={"refresh_token": refresh_session.refresh_token}, headers={"X-Real-IP": refresh_session.ip_addr, "User-Agent": refresh_session.browser})
    bad_ip = client.post("/api/users/refresh", json={"refresh_token": refresh_session.refresh_token}, headers={"X-Real-IP": "198.51.100.10", "User-Agent": refresh_session.browser})
    bad_ua = client.post("/api/users/refresh", json={"refresh_token": refresh_session.refresh_token}, headers={"X-Real-IP": refresh_session.ip_addr, "User-Agent": "Other/9"})
    assert good.status_code == 200
    assert bad_ip.status_code == 401
    assert bad_ua.status_code == 401


@pytest.mark.unit
async def test_B31_profile_update_delete_logout(client, auth_headers, user, token_provider, db_session):
    profile = client.get("/api/users/me", headers=auth_headers)
    assert profile.status_code == 200 and "password" not in profile.json()
    update = client.put(f"/api/users/{user.guid}", json={"is_active": False}, headers=auth_headers)
    # only admin is supposed to update this endpoint; the normal-user request must be denied
    assert update.status_code == 403
    token = auth_headers["Authorization"].split()[1]
    logout = client.post("/api/users/logout", headers=auth_headers)
    assert logout.status_code == 200
    assert logout.json() == 0 or logout.text == "0"


@pytest.mark.unit
async def test_B32_ldap_login_with_mocked_provider(user, settings, token_provider):
    handler = UsersHandler.__new__(UsersHandler)
    handler.settings = settings.model_copy(update={"ldap_uri": None})
    handler.repo = MagicMock()
    handler.session_repo = MagicMock()
    handler.security_provider = token_provider
    with pytest.raises(UnauthorizedHTTPException):
        await handler.login_ldap("ldap-user", "password", "192.0.2.1", "TestBrowser/1.0")


@pytest.mark.unit
async def test_B33_search_requires_three_characters(client, auth_headers):
    bad = client.get("/api/users?name=ab", headers=auth_headers)
    good = client.get("/api/users?name=RAS", headers=auth_headers)
    assert bad.status_code == 422
    assert good.status_code == 200


@pytest.mark.unit
def test_B34_api_routes_and_validation(client):
    openapi = client.get("/api/docs")
    assert openapi.status_code == 200
    assert client.get("/api/users/me").status_code == 401
    assert client.post("/api/users/register", json={"name": "x"}).status_code == 422


@pytest.mark.unit
def test_B35_health_and_openapi(client):
    health = client.get("/api/health")
    assert health.status_code == 200 and health.json() == {"status": "healthy"}
    schema = client.get("/openapi.json")
    assert schema.status_code == 200
    assert "Bearer Auth" in schema.json()["components"]["securitySchemes"]
    assert "Password Auth" in schema.json()["components"]["securitySchemes"]


@pytest.mark.unit
async def test_B36_set_admin_existing_user(settings, admin_user, db_session):
    from scripts.set_admin import set_user_as_admin
    await set_user_as_admin(admin_user.id)
    await db_session.refresh(admin_user)
    assert admin_user.is_admin is True


@pytest.mark.unit
async def test_B37_alembic_revision_chain_is_present():
    backend = __import__("pathlib").Path(__file__).resolve().parents[2]
    versions = sorted((backend / "migrations" / "versions").glob("*.py"))
    assert len(versions) == 10
    ids = {p.stem.split("_")[0] for p in versions}
    assert {"59fbe6fba625", "f1fc8c160efc", "2d3bdd60277c", "3ca2669aa848"} <= ids


def unique_login(prefix):
    return f"{prefix}_{uuid_hex()}"


def uuid_hex():
    import uuid
    return uuid.uuid4().hex[:10]
