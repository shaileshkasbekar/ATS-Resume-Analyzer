"""Password rules for new passwords (password_rules.py)."""

from password_rules import RULES, password_problems


def test_strong_passwords_pass():
    for good in ("Tr7#vLqp2z", "Blue-River_42!", "kM9@xT2#wQ", "Fresh#Key72"):
        assert password_problems(good, email="student@college.edu", name="Riya Patil") == [], good


def test_each_rule_is_explained():
    assert "Use at least 8 characters." in password_problems("Ab1@x")
    assert "Add an uppercase letter (A-Z)." in password_problems("abcdef1@x")
    assert "Add a lowercase letter (a-z)." in password_problems("ABCDEF1@X")
    assert "Add a number (0-9)." in password_problems("Abcdefg@x")
    assert any("special character" in p for p in password_problems("Abcdefg1x"))
    assert any("space" in p for p in password_problems(" Tr7#vLqp2z"))
    assert any("at most" in p for p in password_problems("Aa1@" * 40))


def test_common_runs_and_personal_words_are_refused():
    for common in ("Password@123", "Welcome@123", "Qwerty@123", "India@123", "P@ssw0rd"):
        assert any("too common" in p for p in password_problems(common)), common
    for run in ("Xy@91234", "Zz#4321q", "Qq#abcd9", "Tt@aaaa7"):
        assert any("1234" in p for p in password_problems(run)), run
    assert any("name or email" in p for p in password_problems("Riya@2026x", name="Riya Patil"))
    assert any("name or email" in p for p in password_problems("Xstudent9#", email="student@college.edu"))
    assert password_problems("Xstu9#vLqp", email="st@college.edu") == []          # very short names are ignored


def test_rules_listed_on_the_page_match_the_server(client):
    page = client.get("/register").get_data(as_text=True)
    for key, text in RULES:
        assert f'data-rule="{key}"' in page and text in page
    assert 'name="confirm_password"' in page and "data-toggle-password" in page
