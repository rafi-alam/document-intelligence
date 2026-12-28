from app.processing.text import Word, clean_json, clean_text, words_to_text


def test_label_and_amount_on_one_row_stay_together():
    words = [
        Word(400, 11, 460, 21, "1,500.00"),
        Word(10, 10, 40, 20, "Total"),
        Word(43, 10, 60, 20, "due"),
        Word(10, 30, 40, 40, "Thanks"),
    ]
    assert words_to_text(words) == "Total due\t1,500.00\nThanks"


def test_a_vertical_gap_becomes_a_blank_line():
    words = [Word(0, 0, 10, 10, "a"), Word(0, 60, 10, 70, "b")]
    assert words_to_text(words) == "a\n\nb"


def test_no_words_give_empty_text():
    assert words_to_text([]) == ""


def test_characters_the_database_rejects_are_removed():
    assert clean_text("A\x00B\x07\tC\ud800") == "AB\tC\ufffd"
    assert clean_text("\x922,940.00 \u00a35") == "2,940.00 \u00a35"
    assert clean_json({"k\x00": ["v\x00", 1, None]}) == {"k": ["v", 1, None]}


def test_invisible_characters_are_removed_but_joiners_stay():
    assert clean_text("INV\u200b-20\u00ad417\ufeff") == "INV-20417"
    assert clean_text("\u09b0\u200d\u09af") == "\u09b0\u200d\u09af"
