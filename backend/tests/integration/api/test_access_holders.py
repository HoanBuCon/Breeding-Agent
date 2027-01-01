"""FR-ACCESS-06: the owner of a resource sees who holds access to it."""

from api_support import decide, file_access_request
from people_rows import join

LIST = "/access/holders"


def test_the_owner_sees_someone_as_soon_as_the_request_is_approved(api, rc, world, owner_session):
    filed = file_access_request(rc, owner_session, world)
    owner = api.browser_of(world.owner)
    assert owner.get("/auth/me").json()["owns_resources"] is True
    assert owner.get(LIST).json() == {"items": [], "total": 0}

    decide(api, world, filed.approval_number)

    page = owner.get(LIST).json()
    assert page["total"] == 1
    (item,) = page["items"]
    assert item.pop("granted_at")
    assert item.pop("expires_at")  # a sensitive resource is granted for a limited time
    assert item == {
        "resource_code": "KD-HOPDONG",
        "resource_name": "Tài nguyên KD-HOPDONG",
        "employee_code": "NV0001",
        "employee_name": world.alice.full_name,
        "department_name": world.access.world.kt.name,
        "granted_via": "approval",
    }


def test_each_owner_sees_only_their_own_resources(api, world, owner_session):
    join(owner_session, world.alice, ["GRP-RES-KD-BAOGIA", "GRP-RES-KT-CHUNGTU"])
    join(owner_session, world.carol, ["GRP-RES-KD-BAOGIA", "GRP-RES-KD-HOPDONG"])
    owner_session.commit()
    owner = api.browser_of(world.owner)

    def held(query=""):
        page = owner.get(LIST + query).json()
        return [(row["resource_code"], row["employee_code"]) for row in page["items"]]

    alice, carol = world.alice.code, world.carol.code
    everyone = [("KD-BAOGIA", code) for code in sorted([alice, carol])] + [("KD-HOPDONG", carol)]
    assert held() == everyone
    assert held("?limit=1&offset=2") == everyone[2:]
    assert held("?resource=kd-hopdong") == [("KD-HOPDONG", carol)]
    assert held("?resource=KT-CHUNGTU") == []  # Bob's
    assert {
        row["resource_code"]: row["holder_count"] for row in owner.get("/access/owned").json()
    } == {"KD-BAOGIA": 2, "KD-HOPDONG": 1, "KD-REPO": 0}


def test_someone_who_owns_nothing_sees_nothing(api, world, owner_session):
    join(owner_session, world.alice, ["GRP-RES-KD-BAOGIA"])
    owner_session.commit()
    alice = api.browser_of(world.alice)

    assert alice.get(LIST).json() == {"items": [], "total": 0}
    assert alice.get("/access/owned").json() == []
    assert alice.get("/auth/me").json()["owns_resources"] is False
    assert api.browser().get(LIST).status_code == 401
