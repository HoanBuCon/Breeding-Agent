from seed_helpers import scalar
from sqlalchemy import Engine, text

from helpdesk.core.security import demo_phone_token, hash_token, verify_password
from helpdesk.seed import DEMO_PASSWORD


def _password_hashes(engine: Engine) -> dict[str, str | None]:
    query = (
        "SELECT e.code, a.password_hash FROM accounts a JOIN employees e ON e.id = a.employee_id"
    )
    with engine.connect() as conn:
        return dict(conn.execute(text(query)).all())


def test_demo_password_verifies_and_is_hashed_once(seeded: Engine) -> None:
    hashes = _password_hashes(seeded)
    assert hashes["NV0019"] is None
    assert not verify_password(hashes["NV0019"], DEMO_PASSWORD)
    assert verify_password(hashes["NV0031"], DEMO_PASSWORD)
    assert not verify_password(hashes["NV0031"], "wrong")
    assert len({h for h in hashes.values() if h}) == 1


def test_active_devices_store_only_the_hash_of_their_phone_token(
    seeded: Engine, secret: str
) -> None:
    query = (
        "SELECT e.code, d.phone_token_hash FROM registered_devices d "
        "JOIN employees e ON e.id = d.employee_id WHERE d.is_active"
    )
    with seeded.connect() as conn:
        tokens = dict(conn.execute(text(query)).all())
    assert tokens["NV0031"] == hash_token(demo_phone_token(secret, "NV0031"))
    assert len(set(tokens.values())) == len(tokens)
    assert "NV0016" not in tokens
    inactive = (
        "SELECT count(*) FROM registered_devices "
        "WHERE NOT is_active AND phone_token_hash IS NOT NULL"
    )
    assert scalar(seeded, inactive) == 0


def test_only_fake_contact_data(seeded: Engine) -> None:
    with seeded.connect() as conn:
        emails = conn.execute(text("SELECT email FROM employees")).scalars().all()
        phones = (
            conn.execute(text("SELECT address FROM registered_devices WHERE kind = 'phone'"))
            .scalars()
            .all()
        )
        personal = (
            conn.execute(
                text("SELECT address FROM registered_devices WHERE kind = 'personal_email'")
            )
            .scalars()
            .all()
        )
    assert all(e.endswith("@endfield.local") for e in emails)
    assert phones
    assert all(p.startswith("+84 000 ") for p in phones)
    assert all(p.endswith("@example.invalid") for p in personal)
