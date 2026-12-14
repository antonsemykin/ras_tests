import json
import os
import uuid

import pytest
from playwright.sync_api import expect

BASE_URL = os.getenv("RAS_BASE_URL", "http://localhost:3000")
API_URL = os.getenv("RAS_API_URL", "http://localhost:8000/api")


def new_user(prefix="acceptance"):
    u = uuid.uuid4().hex[:10]
    return {
        "name": f"{prefix} user",
        "email": f"{prefix}-{u}@example.test",
        "login": f"{prefix}_{u}",
        "password": "Aa12345!",
    }


def api_register(request, user):
    response = request.post(f"{API_URL}/users/register", data=json.dumps(user), headers={"Content-Type": "application/json"})
    assert response.ok, response.text()
    return response.json()


def api_login(request, user):
    response = request.post(f"{API_URL}/users/login", form={"username": user["login"], "password": user["password"]})
    assert response.ok, response.text()
    return response.json()


def api_project(request, access_token, suffix="acceptance"):
    response = request.post(
        f"{API_URL}/projects",
        headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"},
        data=json.dumps({"name": f"{suffix}-{uuid.uuid4().hex[:6]}", "customer": "Acceptance Customer", "abstract": "Paragraph one\nParagraph two"}),
    )
    assert response.ok, response.text()
    return response.json()


@pytest.fixture
def page(browser):
    context = browser.new_context()
    page = context.new_page()
    yield page
    context.close()


@pytest.fixture
def registered(page):
    user = new_user()
    api_register(page.context.request, user)
    return user


@pytest.fixture
def authenticated(page):
    user = new_user("auth")
    api_register(page.context.request, user)
    page.goto(f"{BASE_URL}/login")
    page.get_by_label("Логин").fill(user["login"])
    page.get_by_label("Пароль").fill(user["password"])
    page.get_by_role("button", name="Вход").click()
    expect(page).to_have_url("**/projects")
    return user


@pytest.fixture
def project_context(page):
    user = new_user("project")
    tokens = api_register(page.context.request, user)
    project = api_project(page.context.request, tokens["access_token"], "A")
    page.goto(f"{BASE_URL}/login")
    page.get_by_label("Логин").fill(user["login"])
    page.get_by_label("Пароль").fill(user["password"])
    page.get_by_role("button", name="Вход").click()
    expect(page).to_have_url("**/projects")
    return user, project


@pytest.mark.acceptance
def test_A01_register(page):
    user = new_user("a1")
    page.goto(f"{BASE_URL}/signup")
    page.get_by_label("Имя пользователя").fill(user["name"])
    page.get_by_label("Email").fill(user["email"])
    page.get_by_label("Логин").fill(user["login"])
    page.get_by_label("Пароль").fill(user["password"])
    page.get_by_label("Повтор пароля").fill(user["password"])
    page.get_by_role("button", name="Регистрация").click()
    expect(page).to_have_url("**/projects")


@pytest.mark.acceptance
def test_A02_invalid_registration(page):
    user = new_user("a2")
    page.goto(f"{BASE_URL}/signup")
    page.get_by_label("Имя пользователя").fill(user["name"])
    page.get_by_label("Email").fill(user["email"])
    page.get_by_label("Логин").fill(user["login"])
    page.get_by_label("Пароль").fill(user["password"])
    page.get_by_label("Повтор пароля").fill("Bb12345!")
    page.get_by_role("button", name="Регистрация").click()
    # The plan requires password/password2 equality; current implementation does not validate it.
    expect(page).to_have_url(f"{BASE_URL}/signup")


@pytest.mark.acceptance
def test_A03_login_by_login(page, registered):
    page.goto(f"{BASE_URL}/login")
    page.get_by_label("Логин").fill(registered["login"])
    page.get_by_label("Пароль").fill(registered["password"])
    page.get_by_role("button", name="Вход").click()
    expect(page).to_have_url("**/projects")
    assert page.evaluate("localStorage.getItem('accessToken')")
    assert page.evaluate("localStorage.getItem('refreshToken')")


@pytest.mark.acceptance
def test_A04_login_by_email(page, registered):
    page.goto(f"{BASE_URL}/login")
    page.get_by_label("Логин").fill(registered["email"])
    page.get_by_label("Пароль").fill(registered["password"])
    page.get_by_role("button", name="Вход").click()
    expect(page).to_have_url("**/projects")


@pytest.mark.acceptance
def test_A05_invalid_login(page, registered):
    page.goto(f"{BASE_URL}/login")
    page.get_by_label("Логин").fill(registered["login"])
    page.get_by_label("Пароль").fill("WrongAa1!")
    page.get_by_role("button", name="Вход").click()
    expect(page).to_have_url("**/login")
    expect(page.locator("text=/ошиб|невер|Invalid/i").first).to_be_visible()


@pytest.mark.acceptance
def test_A06_projects_list_and_filter_sort_presence(page, authenticated):
    page.goto(f"{BASE_URL}/projects")
    expect(page.get_by_text("Проекты", exact=True).first).to_be_visible()
    # The detailed plan requires list sorting/filtering controls; current page does not expose them.
    assert page.get_by_role("combobox").count() > 0 or page.get_by_text("Фильтр", exact=False).count() > 0, "A6: sorting/filtering controls are absent"


@pytest.mark.acceptance
def test_A07_create_project(page, authenticated):
    page.goto(f"{BASE_URL}/projects/create")
    page.get_by_label("Имя проекта").fill("Acceptance Project A7")
    page.get_by_label("Заказчик").fill("Acceptance Customer")
    page.get_by_label("Аннотация проекта").fill("Acceptance project description")
    page.get_by_role("button", name="Создать проект").click()
    expect(page).to_have_url("**/projects")


@pytest.mark.acceptance
def test_A08_edit_project(page, project_context):
    _, project = project_context
    page.goto(f"{BASE_URL}/project/{project['guid']}/about")
    expect(page.get_by_text("Описание проекта")).to_be_visible()
    customer_card = page.get_by_text("Заказчик", exact=True).locator("..")
    customer_card.locator("button").click()
    editor = page.get_by_label("Редактировать")
    editor.fill("Updated customer A8")
    page.get_by_role("button", name="Сохранить").click()
    page.wait_for_timeout(300)
    page.reload()
    expect(page).to_contain_text("Updated customer A8")


@pytest.mark.acceptance
def test_A09_dashboard_stats(page, project_context):
    _, project = project_context
    page.goto(f"{BASE_URL}/project/{project['guid']}")
    expect(page).to_contain_text("Готовность ТЗ")
    expect(page).to_contain_text("ФТ")
    expect(page).to_contain_text("ФО")


@pytest.mark.acceptance
def test_A10_create_functional_requirement(page, project_context):
    _, project = project_context
    page.goto(f"{BASE_URL}/project/{project['guid']}/requirements")
    page.get_by_role("button", name="Добавить функцию (ФТ)").click()
    page.get_by_label("Краткое название*").fill("Acceptance FT")
    page.get_by_label("Описание").fill("Functional requirement")
    page.get_by_label("Приоритет*").click()
    page.get_by_text("Средний", exact=True).click()
    page.get_by_role("button", name="Сохранить").click()
    expect(page).to_contain_text("ФТ")


@pytest.mark.acceptance
def test_A11_create_functional_constraint(page, project_context):
    _, project = project_context
    page.goto(f"{BASE_URL}/project/{project['guid']}/requirements")
    page.get_by_role("button", name="Добавить ограничение (ФО)").click()
    page.get_by_label("Краткое название*").fill("Acceptance FO")
    page.get_by_label("Описание").fill("Functional constraint")
    page.get_by_role("button", name="Сохранить").click()
    expect(page).to_contain_text("ФО")


@pytest.mark.acceptance
def test_A12_expand_requirement(page, project_context):
    _, project = project_context
    page.goto(f"{BASE_URL}/project/{project['guid']}/requirements")
    cards = page.locator(".v-card")
    assert cards.count() > 0
    cards.first.locator(".v-card-title").click()
    expect(cards.first).to_contain_text("Тип:")
    cards.first.locator(".v-card-title").click()


@pytest.mark.acceptance
def test_A13_edit_requirement(page, project_context):
    _, project = project_context
    page.goto(f"{BASE_URL}/project/{project['guid']}/requirements")
    card = page.locator(".v-card").first
    card.locator(".v-card-title").click()
    card.get_by_role("button", name="Редактировать").click()
    page.get_by_label("Краткое название*").fill("Acceptance updated requirement")
    page.get_by_role("button", name="Сохранить").click()
    page.wait_for_timeout(300)
    expect(page).to_contain_text("Acceptance updated requirement")


@pytest.mark.acceptance
def test_A14_delete_requirement(page, project_context):
    _, project = project_context
    page.goto(f"{BASE_URL}/project/{project['guid']}/requirements")
    card = page.locator(".v-card").first
    card.locator(".v-card-title").click()
    card.get_by_role("button", name="Удалить").click()
    page.wait_for_timeout(300)
    assert page.locator(".v-card").count() == 0 or not page.locator(".v-card").first.is_visible()


@pytest.mark.acceptance
def test_A15_navigation(page, project_context):
    _, project = project_context
    for path in [f"/project/{project['guid']}", f"/project/{project['guid']}/about", f"/project/{project['guid']}/requirements"]:
        page.goto(BASE_URL + path)
        expect(page).to_have_url(BASE_URL + path)


@pytest.mark.acceptance
def test_A16_protected_routes_and_404(page):
    page.goto(f"{BASE_URL}/projects")
    expect(page).to_have_url("**/login")
    page.goto(f"{BASE_URL}/not-found-a16")
    expect(page).to_contain_text("Page not found.")


@pytest.mark.acceptance
def test_A17_profile_and_logout(page, authenticated):
    page.goto(f"{BASE_URL}/profile")
    expect(page).to_contain_text("Профиль пользователя")
    page.locator("header button:has(.text-headline-small)").click()
    page.get_by_role("button", name="Выход").click()
    expect(page).to_have_url("**/login")
    page.goto(f"{BASE_URL}/projects")
    expect(page).to_have_url("**/login")
