import os
from locust import HttpUser, between, task


class RASUser(HttpUser):
    wait_time = between(1, 3)

    def on_start(self):
        login = os.environ.get("RAS_LOAD_LOGIN", "load_user")
        password = os.environ.get("RAS_LOAD_PASSWORD", "Aa12345!")
        response = self.client.post("/api/users/login", data={"username": login, "password": password}, name="POST /api/users/login")
        response.raise_for_status()
        self.token = response.json()["access_token"]
        self.headers = {"Authorization": f"Bearer {self.token}"}

    @task(3)
    def projects(self):
        response = self.client.get("/api/projects", headers=self.headers, name="GET /api/projects")
        if response.ok:
            items = response.json()
            if items:
                guid = items[0]["guid"]
                self.client.get(f"/api/projects/{guid}", headers=self.headers, name="GET /api/projects/{guid}")
                self.client.get(f"/api/projects/{guid}/stats", headers=self.headers, name="GET /api/projects/{guid}/stats")
                self.client.get(f"/api/projects/{guid}/requirements", headers=self.headers, name="GET /api/projects/{guid}/requirements")

    @task(2)
    def profile(self):
        self.client.get("/api/users/me", headers=self.headers, name="GET /api/users/me")


class RASReadUser(RASUser):
    wait_time = between(1, 3)

    @task(5)
    def requirements(self):
        response = self.client.get("/api/projects", headers=self.headers, name="GET /api/projects")
        if response.ok and response.json():
            guid = response.json()[0]["guid"]
            self.client.get(f"/api/projects/{guid}/requirements", headers=self.headers, name="GET /api/projects/{guid}/requirements")
