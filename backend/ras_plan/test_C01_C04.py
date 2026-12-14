import datetime as dt

import pytest
from jose import jwt

from src.config import get_settings
from src.providers.token_provider import TokenOptions


@pytest.mark.security
def test_C01_invalid_signature_and_expired_jwt(client, user, token_provider):
    valid = token_provider.create_token(user, 1)
    payload = jwt.decode(valid, options={"verify_signature": False})
    bad_signature = valid[:-1] + ("A" if valid[-1] != "A" else "B")
    expired_payload = dict(payload)
    expired_payload["exp"] = int((dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=5)).timestamp())
    expired = jwt.encode(expired_payload, get_settings().secret_key, algorithm=TokenOptions.algorithm)
    for token in [bad_signature, expired]:
        response = client.get("/api/users/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401
        assert "detail" in response.json()
        assert "email" not in response.json()


@pytest.mark.security
def test_C02_project_data_isolation(client, project, member_user, token_provider):
    token = token_provider.create_token(member_user, 2)
    headers = {"Authorization": f"Bearer {token}"}
    listed = client.get("/api/projects", headers=headers)
    assert listed.status_code == 200
    assert str(project.guid) not in {x["guid"] for x in listed.json()}
    direct = client.get(f"/api/projects/{project.guid}", headers=headers)
    assert direct.status_code in {403, 404}
    assert direct.status_code != 200


@pytest.mark.security
def test_C03_uuid_and_priority_validation(client, auth_headers, project):
    bad_uuid = client.get("/api/requirements/123", headers=auth_headers)
    assert bad_uuid.status_code == 422
    bad_priority = client.post(
        f"/api/projects/{project.guid}/requirements",
        json={"title": "Bad", "description": "Bad", "priority": 3, "is_functional": True},
        headers=auth_headers,
    )
    # The backend schema currently does not constrain priority to 0..2; this assertion is the security criterion from the plan.
    assert bad_priority.status_code == 422


@pytest.mark.security
def test_C04_refresh_rejects_ip_and_user_agent_mismatch(client, refresh_session):
    base = {"refresh_token": refresh_session.refresh_token}
    bad_ip = client.post("/api/users/refresh", json=base, headers={"X-Real-IP": "198.51.100.10", "User-Agent": refresh_session.browser})
    bad_ua = client.post("/api/users/refresh", json=base, headers={"X-Real-IP": refresh_session.ip_addr, "User-Agent": "OtherBrowser/9.9"})
    assert bad_ip.status_code == 401
    assert bad_ua.status_code == 401
