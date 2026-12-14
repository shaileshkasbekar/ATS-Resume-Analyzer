"""
Password rules for new passwords (registration and "change password").

The server always checks these rules; the live checklist on the page
(static/js/script.js, [data-password-rules]) only helps the user while typing.
Existing passwords are not affected: the rules apply when a password is set.
"""

import re

MIN_LENGTH = 8
MAX_LENGTH = 128

# Passwords people choose most often, including "strong-looking" ones that meet the
# character rules but are the first ones an attacker tries.
COMMON = {
    "password", "password1", "password12", "password123", "password@123", "password#123", "p@ssw0rd", "p@ssword",
    "passw0rd", "pass@123", "pass@1234", "welcome", "welcome1", "welcome123", "welcome@123", "welcome@1234",
    "admin", "admin123", "admin@123", "admin@1234", "administrator", "root", "root@123", "test", "test@123",
    "test@1234", "user@123", "login@123", "qwerty", "qwerty123", "qwerty@123", "qwerty@1234", "qwertyuiop",
    "asdfghjkl", "zxcvbnm", "iloveyou", "iloveyou@123", "india", "india@123", "india@1234", "bharat@123",
    "hello@123", "hello@1234", "abc@123", "abc@1234", "abcd@123", "abcd@1234", "abcdef@123", "letmein",
    "letmein@123", "monkey", "dragon", "football", "cricket", "cricket@123", "sunshine", "princess",
    "changeme", "changeme@123", "secret", "secret@123", "master", "master@123", "default", "student",
    "student@123", "college@123", "resume@123", "ats@123", "ats@1234", "google@123", "facebook@123",
    "12345678", "123456789", "1234567890", "11111111", "00000000", "987654321",
}

RULES = [
    ("length", f"At least {MIN_LENGTH} characters"),
    ("lower", "A lowercase letter (a-z)"),
    ("upper", "An uppercase letter (A-Z)"),
    ("digit", "A number (0-9)"),
    ("special", "A special character, such as @ # $ ! _ -"),
]


def _has_run(text, size=4):
    """'1234', '4321', 'abcd', 'dcba' or 'aaaa' (4 in a row)."""

    text = text.lower()

    for i in range(len(text) - size + 1):
        part = text[i:i + size]
        if len(set(part)) == 1:
            return True
        if part.isalnum() and (part.isdigit() or part.isalpha()):
            steps = {ord(b) - ord(a) for a, b in zip(part, part[1:])}
            if steps in ({1}, {-1}):
                return True

    return False


def password_problems(password, email="", name=""):
    """
    Everything wrong with a new password, as short sentences (empty list = OK).
    email and name are used to refuse passwords that contain them.
    """

    password = password or ""
    problems = []

    if len(password) < MIN_LENGTH:
        problems.append(f"Use at least {MIN_LENGTH} characters.")
    if len(password) > MAX_LENGTH:
        problems.append(f"Use at most {MAX_LENGTH} characters.")
    if not re.search(r"[a-z]", password):
        problems.append("Add a lowercase letter (a-z).")
    if not re.search(r"[A-Z]", password):
        problems.append("Add an uppercase letter (A-Z).")
    if not re.search(r"\d", password):
        problems.append("Add a number (0-9).")
    if not re.search(r"[^A-Za-z0-9]", password):
        problems.append("Add a special character, such as @ # $ ! _ -.")
    if password != password.strip():
        problems.append("Do not start or end the password with a space.")

    lower = password.lower()

    if lower in COMMON or re.sub(r"[^a-z]", "", lower) in {"password", "qwerty", "welcome", "admin", "letmein"} and len(password) < 14:
        problems.append("This password is too common. Choose one that is harder to guess.")

    if _has_run(password):
        problems.append("Avoid easy runs like 1234, abcd or aaaa.")

    personal = []
    local_part = (email or "").split("@")[0].lower()
    if len(local_part) >= 3:
        personal.append(local_part)
    personal += [part.lower() for part in re.split(r"\W+", name or "") if len(part) >= 3]

    if any(word in lower for word in personal):
        problems.append("Do not use your name or email in the password.")

    return problems
