"""Search, the "mine" filter and paging of the ticket lists (HO-013)."""

from api_support import add_ticket


def test_the_desk_finds_a_ticket_by_number_or_subject_ignoring_case(api, world, rc):
    wifi = add_ticket(rc, world.alice)
    other = add_ticket(rc, world.bob, subject="Máy in hết mực", service_code="SV-14")
    dave = api.browser_of(world.dave)

    by_number = dave.get(f"/desk/tickets?q={wifi.lower()}").json()
    by_subject = dave.get("/desk/tickets?q=MÁY IN").json()
    nothing = dave.get("/desk/tickets?q=khong-co-ticket-nao").json()

    assert [r["number"] for r in by_number["items"]] == [wifi]
    assert by_number["total"] == 1
    assert [r["number"] for r in by_subject["items"]] == [other]
    assert nothing == {"items": [], "total": 0}


def test_search_text_is_not_a_pattern(api, world, rc):
    add_ticket(rc, world.alice)
    dave = api.browser_of(world.dave)

    for text in ("%", "_", "%%", "W_-Fi", "\\"):
        assert dave.get("/desk/tickets", params={"q": text}).json()["total"] == 0, text


def test_mine_lists_the_tickets_assigned_to_me(api, world, rc):
    mine = add_ticket(rc, world.alice)
    add_ticket(rc, world.bob, service_code="SV-14")
    taken_by_carol = add_ticket(rc, world.owner, service_code="SV-15")
    dave, carol = api.browser_of(world.dave), api.browser_of(world.carol)
    dave.post(f"/desk/tickets/{mine}/claim")
    carol.post(f"/desk/tickets/{taken_by_carol}/claim")

    mine_list = dave.get("/desk/tickets?mine=true").json()
    everyone = dave.get("/desk/tickets").json()

    assert [r["number"] for r in mine_list["items"]] == [mine]
    assert mine_list["total"] == 1
    assert everyone["total"] == 3
    assert [r["number"] for r in carol.get("/desk/tickets?mine=true").json()["items"]] == [
        taken_by_carol
    ]


def test_the_requester_list_is_a_page_with_a_total(api, world, rc):
    numbers = [add_ticket(rc, world.alice, service_code=f"SV-1{n}") for n in (2, 3, 4)]
    add_ticket(rc, world.bob)
    alice = api.browser_of(world.alice)

    everything = alice.get("/tickets").json()
    first = alice.get("/tickets?limit=2").json()
    rest = alice.get("/tickets?limit=2&offset=2").json()

    assert everything["total"] == 3
    assert {r["number"] for r in everything["items"]} == set(numbers)
    assert first["total"] == rest["total"] == 3
    assert len(first["items"]) == 2 and len(rest["items"]) == 1
    assert {r["number"] for r in first["items"] + rest["items"]} == set(numbers)
    assert alice.get("/tickets?status=closed").json() == {"items": [], "total": 0}


def test_search_text_with_control_characters_is_rejected(api, world):
    assert api.browser_of(world.dave).get("/desk/tickets?q=a%00b").status_code == 422
