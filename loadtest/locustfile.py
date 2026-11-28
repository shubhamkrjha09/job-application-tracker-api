"""Load test for the Job Tracker API.

Each simulated user registers, logs in, creates 20 applications, then behaves like someone
using the app: mostly listing and filtering, sometimes opening, adding or updating one.

Run (headless, 60 s, 50 users):
    locust -f loadtest/locustfile.py --host http://127.0.0.1:8000 \
        --headless -u 50 -r 10 -t 60s --only-summary
"""

import random
import uuid

from locust import HttpUser, between, task

STATUSES = ["Applied", "Interview", "Offer", "Rejected"]


class JobSeeker(HttpUser):
    wait_time = between(0.5, 2)  # think time between clicks

    def on_start(self):
        email = f"load-{uuid.uuid4().hex[:12]}@example.com"
        password = "load-test-password"
        self.client.post("/auth/register", json={"email": email, "password": password}, name="/auth/register")
        token = self.client.post(
            "/auth/login", data={"username": email, "password": password}, name="/auth/login"
        ).json()["access_token"]
        self.client.headers["Authorization"] = f"Bearer {token}"
        self.ids = []
        for i in range(20):
            self._create(f"Seed Co {i}")

    def _create(self, company):
        response = self.client.post(
            "/applications", json={"company": company, "role": "Backend Engineer"}, name="POST /applications"
        )
        if response.status_code == 201:
            self.ids.append(response.json()["id"])

    @task(6)
    def list_first_page(self):
        self.client.get("/applications", name="GET /applications")

    @task(2)
    def filter_by_status(self):
        self.client.get(
            "/applications", params={"status": random.choice(STATUSES)}, name="GET /applications?status"
        )

    @task(2)
    def open_one(self):
        if self.ids:
            self.client.get(f"/applications/{random.choice(self.ids)}", name="GET /applications/{id}")

    @task(1)
    def add_one(self):
        self._create(f"Company {random.randint(1, 10_000)}")

    @task(1)
    def update_status(self):
        if self.ids:
            self.client.patch(
                f"/applications/{random.choice(self.ids)}",
                json={"status": random.choice(STATUSES)},
                name="PATCH /applications/{id}",
            )
