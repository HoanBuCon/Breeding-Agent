"""Turn the fixtures into the full list of people: handwritten personas, then Faker-generated."""

import unicodedata

from faker import Faker

from helpdesk.contract.enums import EmployeeRole
from helpdesk.seed.spec import Fixtures, PersonSpec

GENERATED_PURPOSE = "Nhân viên sinh tự động (Faker), không có trạng thái đặc biệt."
_PERSONAL_EMAIL_SHARE = 0.2
_MALE_SHARE = 0.5
_MIN_HIRED_DAYS = 60
_MAX_HIRED_DAYS = 2500
_MALE_MIDDLE = ("Văn", "Đức", "Minh", "Quốc", "Hữu", "Quang")
_FEMALE_MIDDLE = ("Thị", "Ngọc", "Thu", "Mai", "Hồng", "Thanh")


def ascii_fold(text: str) -> str:
    folded = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in folded if unicodedata.category(c) != "Mn")


def _base_username(full_name: str) -> str:
    """Given name plus the initials of the rest ('Trần Quốc Bảo' gives baotq)."""
    parts = ascii_fold(full_name).lower().split()
    return parts[-1] + "".join(part[0] for part in parts[:-1])


def assign_usernames(people: list[PersonSpec]) -> dict[str, str]:
    """Unique username per employee code; list order decides who gets a numeric suffix."""
    used: set[str] = set()
    result: dict[str, str] = {}
    for person in people:
        base = _base_username(person.name)
        username, suffix = base, 1
        while username in used:
            suffix += 1
            username = f"{base}{suffix}"
        used.add(username)
        result[person.code] = username
    return result


def _full_name(fake: Faker) -> str:
    # vi_VN name() mixes titles and foreign names; compose family + middle + given name instead.
    if fake.random.random() < _MALE_SHARE:
        middle, given = fake.random.choice(_MALE_MIDDLE), fake.first_name_male()
    else:
        middle, given = fake.random.choice(_FEMALE_MIDDLE), fake.first_name_female()
    return f"{fake.last_name()} {middle} {given}"


def generate_people(fixtures: Fixtures, seed: int) -> list[PersonSpec]:
    """Faker people after the last persona code; same seed gives the same people."""
    fake = Faker("vi_VN")  # own instance: never touches the global ``random``
    fake.seed_instance(seed)
    heads = {d.code: d.head for d in fixtures.departments}
    number = fixtures.last_persona_number
    people: list[PersonSpec] = []
    for dept in fixtures.departments:
        for _ in range(dept.generated):
            number += 1
            people.append(
                PersonSpec(
                    code=f"NV{number:04d}",
                    name=_full_name(fake),
                    department=dept.code,
                    title=fake.random.choice(dept.titles),
                    role=EmployeeRole.HR if dept.code == "NS" else EmployeeRole.EMPLOYEE,
                    manager=heads[dept.code],
                    hired_days_ago=fake.random.randint(_MIN_HIRED_DAYS, _MAX_HIRED_DAYS),
                    device=(
                        "personal_email"
                        if fake.random.random() < _PERSONAL_EMAIL_SHARE
                        else "phone"
                    ),
                    purpose=GENERATED_PURPOSE,
                )
            )
    return people
