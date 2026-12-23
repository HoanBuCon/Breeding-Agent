"""A Keycloak that answers the admin requests of the recovery account the way 26.8.4 does: a
loose user list, 404 for an unknown id (403 for its lock counter), 403 outside what the account
may manage."""

import json
import logging
from collections.abc import Callable
from typing import Any

import httpx

from helpdesk.core.config import IdentityProvider, Settings

BASE = "http://keycloak.test"
ADMIN = "/admin/realms/lab"
TOKEN_PATH = "/realms/lab/protocol/openid-connect/token"
SECRET = "canary-client-secret"
MINIMUM_PASSWORD = 12
MANAGED = "agent67-managed"
PRIVILEGED = "privileged"


def keycloak_settings(**changes: Any) -> Settings:
    values: dict[str, Any] = {
        "db_admin_password": "x",
        "db_owner_password": "x",
        "db_app_password": "x",
        "app_secret_key": "k" * 32,
        "identity_provider": IdentityProvider.KEYCLOAK,
        "keycloak_base_url": BASE + "/",
        "keycloak_realm": "lab",
        "keycloak_recovery_client_id": "svc-recovery",
        "keycloak_recovery_client_secret": SECRET,
        "keycloak_lifecycle_client_id": "svc-lifecycle",
        "keycloak_lifecycle_client_secret": "canary-lifecycle",
    }
    return Settings(_env_file=None, **{**values, **changes})  # pyright: ignore[reportCallIssue]


class Person:
    def __init__(self, username: str, *, privileged: bool = False, groups: tuple[str, ...] = ()):
        self.id = f"id-{username}"
        self.username = username
        self.privileged = privileged
        self.enabled = True
        self.locked = False
        self.actions: list[str] = []
        self.groups = set(groups)


Override = Callable[[httpx.Request], httpx.Response | None]


class FakeKeycloak:
    """``override`` may answer a request itself. ``lets`` holds the things the service account
    must not do that this one is wrongly allowed to."""

    def __init__(self) -> None:
        self.people: dict[str, Person] = {}
        self.group_names = ["GRP-A", "GRP-B", MANAGED, PRIVILEGED]
        self.hidden_groups = {MANAGED, PRIVILEGED}
        self.requests: list[httpx.Request] = []
        self.override: Override = lambda _request: None
        self.tokens = 0
        self.lets: set[str] = set()

    def add(self, username: str, **kw: Any) -> Person:
        person = Person(username, **kw)
        self.people[person.id] = person
        return person

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)

    @property
    def writes(self) -> list[tuple[str, str]]:
        return [
            (request.method, request.url.path.removeprefix(ADMIN))
            for request in self.requests
            if request.method != "GET" and request.url.path != TOKEN_PATH
        ]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        response = self.override(request)
        if response is not None:
            return response
        if request.url.path == TOKEN_PATH:
            self.tokens += 1
            return httpx.Response(
                200, json={"access_token": f"token-{self.tokens}", "expires_in": 300}
            )
        path = request.url.path.removeprefix(ADMIN)
        logging.getLogger(__name__).debug("%s %s", request.method, path)
        return self._admin(request, path.split("/")[1:])

    def _admin(self, request: httpx.Request, parts: list[str]) -> httpx.Response:
        match request.method, parts:
            case "GET", ["users"]:
                return self._search(request.url.params)
            case "GET", ["groups"]:
                return self._groups(request.url.params)
            case method, ["users", user_id, *rest]:
                return self._user(request, method, user_id, rest)
            case method, ["attack-detection", "brute-force", "users", user_id]:
                return self._lock(method, user_id)
            case _:
                return self._forbidden("administration")

    def _forbidden(self, what: str) -> httpx.Response:
        if what in self.lets:
            return httpx.Response(204)
        return httpx.Response(403, json={"error": "HTTP 403 Forbidden"})

    def _visible(self) -> list[Person]:
        return [p for p in self.people.values() if not p.privileged]

    def _search(self, params: httpx.QueryParams) -> httpx.Response:
        wanted = params.get("username", "")
        rows = [
            {"id": p.id, "username": p.username}
            for p in self._visible()
            if wanted.lower() in p.username.lower()
        ]
        first = int(params.get("first", "0"))
        return httpx.Response(200, json=rows[first : first + int(params.get("max", "100"))])

    def _group(self, name: str) -> dict[str, str]:
        return {"id": f"gid-{name}", "name": name, "path": f"/{name}"}

    def _groups(self, params: httpx.QueryParams) -> httpx.Response:
        wanted = params.get("search", "")
        rows = [
            self._group(name)
            for name in self.group_names
            if wanted in name and name not in self.hidden_groups
        ]
        return httpx.Response(200, json=rows[: int(params.get("max", "100"))])

    def _user(
        self, request: httpx.Request, method: str, user_id: str, rest: list[str]
    ) -> httpx.Response:
        person = self.people.get(user_id)
        if person is None:
            return httpx.Response(404, json={"error": "User not found"})
        if person.privileged:
            return self._forbidden("privileged users")
        match method, rest:
            case "GET", []:
                return httpx.Response(
                    200, json={"enabled": person.enabled, "requiredActions": person.actions}
                )
            case "GET", ["groups"]:
                return self._memberships(person, request.url.params)
            case "PUT" | "DELETE", ["groups", group_id]:
                return self._membership(person, method, group_id.removeprefix("gid-"))
            case "PUT", ["reset-password"]:
                if len(json.loads(request.content)["value"]) < MINIMUM_PASSWORD:
                    return httpx.Response(400, json={"error": "invalidPasswordMinLengthMessage"})
                person.actions = ["UPDATE_PASSWORD"]
                return httpx.Response(204)
            case "POST", ["logout"]:
                return httpx.Response(204)
            case _:
                return self._forbidden("administration")

    def _memberships(self, person: Person, params: httpx.QueryParams) -> httpx.Response:
        rows = [
            self._group(name) for name in sorted(person.groups) if name not in self.hidden_groups
        ]
        first = int(params.get("first", "0"))
        return httpx.Response(200, json=rows[first : first + int(params.get("max", "100"))])

    def _membership(self, person: Person, method: str, name: str) -> httpx.Response:
        if name in (MANAGED, PRIVILEGED):
            return self._forbidden(name)
        if method == "PUT":
            person.groups.add(name)
        else:
            person.groups.discard(name)
        return httpx.Response(204)

    def _lock(self, method: str, user_id: str) -> httpx.Response:
        person = self.people.get(user_id)
        if person is None or person.privileged:
            return self._forbidden("privileged users")
        if method == "DELETE":
            person.locked = False
            return httpx.Response(204)
        return httpx.Response(200, json={"disabled": person.locked})
