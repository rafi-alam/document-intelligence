from app.core.passwords import hash_password, verify_password


def test_right_and_wrong_password():
    stored = hash_password("correct horse battery")
    assert verify_password("correct horse battery", stored)
    assert not verify_password("correct horse batterY", stored)


def test_hash_hides_the_password_and_is_salted():
    first, second = hash_password("same password"), hash_password("same password")
    assert "same password" not in first
    assert first != second
