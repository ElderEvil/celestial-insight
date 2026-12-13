import hashlib
import hmac
import json
import secrets
import time
from datetime import timedelta
from urllib.parse import parse_qsl

from allauth.socialaccount.models import SocialAccount
from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac

from users.models import TelegramLoginCode

NOT_CONFIGURED_MESSAGE = "Telegram authentication is not configured."
MISSING_HASH_MESSAGE = "Telegram init data has no hash."
INVALID_SIGNATURE_MESSAGE = "Telegram init data signature is invalid."
INCOMPLETE_DATA_MESSAGE = "Telegram init data is incomplete."
EXPIRED_DATA_MESSAGE = "Telegram init data has expired."
MALFORMED_DATA_MESSAGE = "Telegram init data is malformed."


class TelegramAuthenticationError(ValueError):
    pass


def verify_telegram_init_data(
    init_data: str,
    bot_token: str,
    max_age_seconds: int,
    *,
    now: int | None = None,
) -> dict:
    if not bot_token:
        raise TelegramAuthenticationError(NOT_CONFIGURED_MESSAGE)

    try:
        values = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))
    except ValueError as error:
        raise TelegramAuthenticationError(MALFORMED_DATA_MESSAGE) from error
    supplied_hash = values.pop("hash", "")
    if not supplied_hash:
        raise TelegramAuthenticationError(MISSING_HASH_MESSAGE)

    data_check_string = "\n".join(f"{key}={value}" for key, value in sorted(values.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    if not supplied_hash.isascii() or not hmac.compare_digest(expected_hash, supplied_hash):
        raise TelegramAuthenticationError(INVALID_SIGNATURE_MESSAGE)

    try:
        auth_date = int(values["auth_date"])
        user_data = json.loads(values["user"])
        telegram_id = int(user_data["id"])
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
        raise TelegramAuthenticationError(INCOMPLETE_DATA_MESSAGE) from error

    if telegram_id <= 0:
        raise TelegramAuthenticationError(INCOMPLETE_DATA_MESSAGE)

    current_time = int(time.time()) if now is None else now
    if auth_date > current_time + 30 or current_time - auth_date > max_age_seconds:
        raise TelegramAuthenticationError(EXPIRED_DATA_MESSAGE)

    user_data["id"] = telegram_id
    return user_data


@transaction.atomic
def telegram_account(identity: dict) -> User:
    uid = str(identity["id"])
    linked = SocialAccount.objects.select_related("user").filter(provider="telegram", uid=uid).first()
    if linked:
        if not linked.user.is_active:
            raise TelegramAuthenticationError(INVALID_SIGNATURE_MESSAGE)
        return linked.user
    # A matching local username alone is never proof of ownership.
    user, created = User.objects.get_or_create(
        username=f"telegram_{uid}",
        defaults={
            "first_name": str(identity.get("first_name", ""))[:150],
            "last_name": str(identity.get("last_name", ""))[:150],
        },
    )
    if not created:
        raise TelegramAuthenticationError(INVALID_SIGNATURE_MESSAGE)
    user.set_unusable_password()
    user.save(update_fields=["password"])
    SocialAccount.objects.create(provider="telegram", uid=uid, user=user)
    return user


CODE_LENGTH = 12


def code_digest(code: str) -> str:
    return salted_hmac("celestial.telegram.login", code, algorithm="sha256").hexdigest()


@transaction.atomic
def issue_login_code(telegram_id: int) -> str:
    now = timezone.now()
    TelegramLoginCode.objects.filter(expires_at__lte=now).delete()
    code = str(secrets.randbelow(10**CODE_LENGTH)).zfill(CODE_LENGTH)
    TelegramLoginCode.objects.update_or_create(
        telegram_id=telegram_id,
        defaults={"digest": code_digest(code), "expires_at": now + timedelta(minutes=5)},
    )
    return code


@transaction.atomic
def redeem_login_code(code: str) -> User:
    if len(code) != CODE_LENGTH or not code.isascii() or not code.isdecimal():
        raise TelegramAuthenticationError(INVALID_SIGNATURE_MESSAGE)
    valid = TelegramLoginCode.objects.select_for_update().filter(
        digest=code_digest(code), expires_at__gt=timezone.now()
    )
    entry = valid.first()
    if not entry or not valid.delete()[0]:
        raise TelegramAuthenticationError(INVALID_SIGNATURE_MESSAGE)
    return telegram_account({"id": entry.telegram_id})
