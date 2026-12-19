from helpdesk.services.knowledge.normalize import normalize
from helpdesk.services.knowledge.passages import passage_text, search_text


def test_the_search_text_holds_the_normalised_title_heading_and_body() -> None:
    assert search_text("Quy trình VPN", "Cài đặt", "Dùng ứng dụng.") == normalize(
        "Quy trình VPN Cài đặt Dùng ứng dụng."
    )


def test_the_passage_for_models_keeps_case_and_puts_the_title_first() -> None:
    assert passage_text("Quy trình VPN", "Cài đặt", "Dùng ứng dụng.") == (
        "Quy trình VPN > Cài đặt\nDùng ứng dụng."
    )
