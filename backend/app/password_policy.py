"""Password rules for new accounts. Keep in sync with frontend/src/lib/passwordPolicy.ts."""

MIN_LENGTH = 12
MAX_LENGTH = 128

# Common passwords that would otherwise satisfy the character rules.
COMMON_PASSWORDS = {
    "password123!",
    "password1234!",
    "p@ssword1234",
    "p@ssw0rd1234",
    "passw0rd123!",
    "qwerty123456!",
    "qwerty@123456",
    "welcome@1234",
    "welcome1234!",
    "admin@123456",
    "letmein12345!",
    "iloveyou123!",
    "abc@12345678",
    "abcd@1234567",
    "changeme123!",
    "finext@12345",
    "finext123456!",
}


def password_problems(password: str, email: str | None = None) -> list[str]:
    """Return a list of human-readable reasons the password is not acceptable."""
    problems: list[str] = []
    if len(password) < MIN_LENGTH:
        problems.append(f"Password must be at least {MIN_LENGTH} characters.")
    if len(password) > MAX_LENGTH:
        problems.append(f"Password must be at most {MAX_LENGTH} characters.")
    if not any(ch.isupper() for ch in password):
        problems.append("Password must include an uppercase letter.")
    if not any(ch.islower() for ch in password):
        problems.append("Password must include a lowercase letter.")
    if not any(ch.isdigit() for ch in password):
        problems.append("Password must include a number.")
    if not any(not ch.isalnum() and not ch.isspace() for ch in password):
        problems.append("Password must include a symbol, such as ! @ # or -.")
    if password != password.strip():
        problems.append("Password can't start or end with a space.")
    if email:
        local_part = email.split("@", 1)[0].strip().lower()
        if len(local_part) >= 3 and local_part in password.lower():
            problems.append("Password can't contain your email address.")
    if password.lower() in COMMON_PASSWORDS:
        problems.append("That password is too common. Choose something harder to guess.")
    return problems
