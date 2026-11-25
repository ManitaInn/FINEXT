from app.password_policy import password_problems


def test_strong_password_passes():
    assert password_problems("Test-password-1234", "owner@example.com") == []


def test_each_rule_is_reported():
    assert any("12 characters" in p for p in password_problems("Ab1!", None))
    assert any("uppercase" in p for p in password_problems("test-password-1234", None))
    assert any("lowercase" in p for p in password_problems("TEST-PASSWORD-1234", None))
    assert any("number" in p for p in password_problems("Test-password-abcd", None))
    assert any("symbol" in p for p in password_problems("Testpassword1234", None))
    assert any("space" in p for p in password_problems(" Test-password-1234", None))
    assert any("email" in p for p in password_problems("Maria-Santos-2026", "maria@example.com"))
    assert any("common" in p for p in password_problems("Password123!", None))
