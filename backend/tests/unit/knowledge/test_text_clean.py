from helpdesk.services.knowledge.text_clean import clean_line


def test_control_characters_are_replaced_and_spaces_collapsed() -> None:
    assert clean_line("a\x00b\x07c\x1fd  e\n f") == "a b c d e f"
