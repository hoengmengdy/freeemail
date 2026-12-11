import pytest

from app.services.otp_detector import detect_otp
from app.services.settings_service import DEFAULT_OTP_KEYWORDS


def run(subject, body, sender="noreply@service.io", **kw):
    return detect_otp(subject, body, sender, keywords=DEFAULT_OTP_KEYWORDS, **kw)


@pytest.mark.parametrize("subject,body,expected", [
    ("Your verification code", "Your verification code is 482913.", "482913"),
    ("Sign in to Acme", "Use this one-time code to sign in:\n\n739201\n\nIt expires in 10 minutes.",
     "739201"),
    ("Security alert", "Your OTP: 5521", "5521"),
    ("", "Your login code is 123-456", "123456"),
    ("Confirm your email", "Enter the following PIN to confirm: 90817263", "90817263"),
    ("123456 is your Acme code", "Thanks for signing up.", "123456"),
    ("Mã xác nhận", "Mã xác nhận của bạn là 662145", "662145"),
    ("Two-factor authentication", "Code\n\n 404 112 \n", "404112"),
])
def test_detects_common_otp_formats(subject, body, expected):
    result = run(subject, body)
    assert result is not None, (subject, body)
    assert result.code == expected
    assert 50 <= result.confidence <= 100


@pytest.mark.parametrize("subject,body", [
    ("Your order has shipped", "Order #482913 will arrive on Dec 12, 2026. Total $1299."),
    ("Newsletter", "Join 25000 readers. Call us at +1 555 0100 or visit 1600 Main St."),
    ("Invoice", "Invoice number 77889900 amount 4500 USD due 2026-12-31."),
    ("Meeting", "See you at 1530 in room 2041."),
    ("Hello", "No numbers here at all."),
    ("Your verification code", "Promo code 2026 gives 20% off. Zip code 90210."),
])
def test_ignores_non_otp_numbers(subject, body):
    assert run(subject, body) is None, (subject, body)


def test_length_rules_respected():
    assert run("Your code", "Your code is 1234", min_length=6) is None
    assert run("Your code", "Your code is 123456789") is None  # 9 digits: out of range


def test_ignored_sender_skipped_and_trusted_boosted():
    assert run("Your code", "Your code is 482913", sender="spam@ads.io",
               ignored_senders=["ads.io"]) is None
    base = run("Hello", "code 482913")
    boosted = run("Hello", "code 482913", trusted_senders=["service.io"])
    assert boosted.confidence > base.confidence


def test_picks_best_candidate():
    result = run("Your verification code",
                 "Order 99887766 placed.\n\nYour verification code is:\n\n314159\n\nRef 2026")
    assert result.code == "314159"
