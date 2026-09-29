from app.security import hash_password, hash_session_token, verify_password


def test_password_hash_verifies_password_without_storing_it_in_plain_text():
    password = "correct-horse-battery-staple"
    stored_hash = hash_password(password)

    assert stored_hash != password
    assert verify_password(password, stored_hash)
    assert not verify_password("incorrect-password", stored_hash)


def test_session_token_hash_is_stable_and_not_the_original_token():
    token = "example-session-token"

    assert hash_session_token(token) == hash_session_token(token)
    assert hash_session_token(token) != token
