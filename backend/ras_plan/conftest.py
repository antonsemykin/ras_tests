import os
import uuid
from dataclasses import dataclass
from pathlib import Path

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# The parent backend/conftest.py already accepts --pghost/--pguser/--pgpass/--pgdb.
# We keep an explicit fallback so the suite can also be started directly with env vars.
os.environ.setdefault("DB_URI", "postgresql+asyncpg://postgres:postgres@localhost/ras_test")
os.environ.setdefault("SECRET_KEY", "ras-test-secret")
os.environ.setdefault("FAIL_LOGIN_TIMEOUT", "0")
os.environ.setdefault("LOGGING_LEVEL", "debug")

from src import config
from src.domain import Project, ProjectMembership, Requirement, User, UserSession
from src.domain.projects_dm import ProjectUserRole
from src.main import app
from src.providers.token_provider import TokenProvider
from src.repos.base import get_root_engine


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def settings():
    config.get_settings.cache_clear()
    return config.get_settings()


@pytest.fixture(scope="session")
def token_provider(settings):
    return TokenProvider(settings)


@pytest_asyncio.fixture(scope="session")
async def db_engine():
    engine = create_async_engine(config.get_settings().db_uri, pool_pre_ping=True)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(db_engine):
    maker = async_sessionmaker(bind=db_engine, autoflush=True, expire_on_commit=False)
    async with maker() as session:
        yield session
        await session.rollback()


async def _flush_user(session, user: User) -> User:
    session.add(user)
    await session.flush()
    user.created_by = user.id
    user.updated_by = user.id
    await session.commit()
    await session.refresh(user)
    return user


def unique(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


@pytest_asyncio.fixture
async def user(db_session, token_provider):
    login = unique("user")
    model = User(
        name="RAS Test User",
        email=f"{login}@example.test",
        login=login,
        password=token_provider.get_hashed_password("Aa12345!"),
        created_by=0,
        updated_by=0,
        is_admin=False,
        is_active=True,
        is_deleted=False,
    )
    return await _flush_user(db_session, model)


@pytest_asyncio.fixture
async def admin_user(db_session, token_provider):
    login = unique("admin")
    model = User(
        name="RAS Test Admin",
        email=f"{login}@example.test",
        login=login,
        password=token_provider.get_hashed_password("Aa12345!"),
        created_by=0,
        updated_by=0,
        is_admin=True,
        is_active=True,
        is_deleted=False,
    )
    return await _flush_user(db_session, model)


@pytest_asyncio.fixture
async def member_user(db_session, token_provider):
    login = unique("member")
    model = User(
        name="RAS Test Member",
        email=f"{login}@example.test",
        login=login,
        password=token_provider.get_hashed_password("Aa12345!"),
        created_by=0,
        updated_by=0,
        is_admin=False,
        is_active=True,
        is_deleted=False,
    )
    return await _flush_user(db_session, model)


@pytest_asyncio.fixture
async def reader_user(db_session, token_provider):
    login = unique("reader")
    model = User(
        name="RAS Test Reader",
        email=f"{login}@example.test",
        login=login,
        password=token_provider.get_hashed_password("Aa12345!"),
        created_by=0,
        updated_by=0,
        is_admin=False,
        is_active=True,
        is_deleted=False,
    )
    return await _flush_user(db_session, model)


def token_for(user: User, token_provider: TokenProvider, session_id: int = 1) -> str:
    return token_provider.create_token(user, session_id=session_id)


@pytest.fixture
def auth_headers(user, token_provider):
    return {"Authorization": f"Bearer {token_for(user, token_provider)}"}


@pytest.fixture
def admin_headers(admin_user, token_provider):
    return {"Authorization": f"Bearer {token_for(admin_user, token_provider)}"}


@pytest.fixture
async def project(db_session, user):
    project = Project(
        name=unique("project"),
        customer="RAS customer",
        abstract="First paragraph\nSecond paragraph",
        owner_name=user.name,
        created_by=user.id,
        updated_by=user.id,
        annotation_stats=0.0,
        requirement_stats=0.0,
        is_deleted=False,
    )
    db_session.add(project)
    await db_session.flush()
    membership = ProjectMembership(
        project_id=project.id,
        user_id=user.id,
        role=ProjectUserRole.OWNER,
        created_by=user.id,
    )
    db_session.add(membership)
    await db_session.commit()
    await db_session.refresh(project)
    return project


@pytest.fixture
async def project_with_members(db_session, project, member_user, reader_user):
    db_session.add(ProjectMembership(project_id=project.id, user_id=member_user.id, role=ProjectUserRole.MEMBER, created_by=project.created_by))
    db_session.add(ProjectMembership(project_id=project.id, user_id=reader_user.id, role=ProjectUserRole.READER, created_by=project.created_by))
    await db_session.commit()
    return project


@pytest_asyncio.fixture
async def requirement(db_session, project, user):
    req = Requirement(
        project_id=project.id,
        title=unique("req"),
        priority=1,
        is_functional=True,
        description="Test requirement",
        alias="ФТ1",
        created_by=user.id,
        updated_by=user.id,
        is_deleted=False,
    )
    db_session.add(req)
    await db_session.commit()
    await db_session.refresh(req)
    return req


@pytest_asyncio.fixture
async def reader_requirement(db_session, project, reader_user):
    req = Requirement(
        project_id=project.id,
        title=unique("reader_req"),
        priority=1,
        is_functional=True,
        description="Reader test requirement",
        alias="ФТ1",
        created_by=reader_user.id,
        updated_by=reader_user.id,
        is_deleted=False,
    )
    db_session.add(req)
    await db_session.commit()
    await db_session.refresh(req)
    return req


@pytest_asyncio.fixture
async def refresh_session(db_session, user, token_provider):
    refresh = token_provider.create_refresh_token(user)
    session = UserSession(
        user_id=user.id,
        refresh_token=refresh,
        ip_addr="192.0.2.10",
        browser="TestBrowser/1.0",
    )
    db_session.add(session)
    await db_session.commit()
    await db_session.refresh(session)
    return session
