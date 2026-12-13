import hashlib
import hmac
import json
import time
from http import HTTPStatus
from urllib.parse import urlencode

import pytest
from django.test import override_settings

from users.services.telegram_auth import TelegramAuthenticationError, verify_telegram_init_data

BOT_TOKEN = "123456:test-token"  # noqa: S105
AUTH_DATE = 1_700_000_000
TELEGRAM_USER_ID = 42


def signed_init_data(*, auth_date=AUTH_DATE, user=None):
    values = {
        "auth_date": str(auth_date),
        "query_id": "AAExample",
        "user": json.dumps(
            user or {"id": TELEGRAM_USER_ID, "first_name": "Ada", "username": "ada"},
            separators=(",", ":"),
        ),
    }
    data_check_string = "\n".join(f"{key}={value}" for key, value in sorted(values.items()))
    secret_key = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    values["hash"] = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    return urlencode(values)


def test_valid_telegram_init_data_returns_verified_identity():
    result = verify_telegram_init_data(signed_init_data(), BOT_TOKEN, 300, now=AUTH_DATE + 10)

    assert result["id"] == TELEGRAM_USER_ID
    assert result["username"] == "ada"


def test_invalid_hash_is_rejected():
    with pytest.raises(TelegramAuthenticationError, match="signature"):
        verify_telegram_init_data(f"{signed_init_data()}tampered", BOT_TOKEN, 300, now=AUTH_DATE + 10)


def test_expired_init_data_is_rejected():
    with pytest.raises(TelegramAuthenticationError, match="expired"):
        verify_telegram_init_data(signed_init_data(), BOT_TOKEN, 300, now=AUTH_DATE + 301)


def test_malformed_init_data_is_rejected():
    with pytest.raises(TelegramAuthenticationError, match="malformed"):
        verify_telegram_init_data("garbage", BOT_TOKEN, 300, now=AUTH_DATE + 10)


@pytest.mark.django_db
@override_settings(TELEGRAM_BOT_TOKEN=BOT_TOKEN, TELEGRAM_INIT_DATA_MAX_AGE_SECONDS=300)
def test_username_only_auth_request_is_rejected(client):
    response = client.post(
        "/api/tg/users/auth",
        data={"telegram_id": 42, "username": "ada"},
        content_type="application/json",
    )

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


@pytest.mark.django_db
@override_settings(TELEGRAM_BOT_TOKEN=BOT_TOKEN, TELEGRAM_INIT_DATA_MAX_AGE_SECONDS=300)
def test_verified_init_data_issues_backend_tokens(client):
    response = client.post(
        "/api/tg/users/auth",
        data={"init_data": signed_init_data(auth_date=int(time.time()))},
        content_type="application/json",
    )

    assert response.status_code == HTTPStatus.OK
    assert response.json()["access"]
    assert response.json()["refresh"]
    assert response.json()["username"] == f"telegram_{TELEGRAM_USER_ID}"


@pytest.mark.django_db
@override_settings(TELEGRAM_BOT_TOKEN=BOT_TOKEN, TELEGRAM_INIT_DATA_MAX_AGE_SECONDS=300)
def test_invalid_init_data_endpoint_is_unauthorized(client):
    response = client.post(
        "/api/tg/users/auth",
        data={"init_data": f"{signed_init_data(auth_date=int(time.time()))}tampered"},
        content_type="application/json",
    )

    assert response.status_code == HTTPStatus.UNAUTHORIZED


@pytest.mark.django_db
@override_settings(TELEGRAM_BOT_TOKEN=BOT_TOKEN, TELEGRAM_INIT_DATA_MAX_AGE_SECONDS=300)
def test_malformed_init_data_endpoint_is_unauthorized(client):
    response = client.post(
        "/api/tg/users/auth",
        data={"init_data": "garbage"},
        content_type="application/json",
    )

    assert response.status_code == HTTPStatus.UNAUTHORIZED


@pytest.mark.django_db
@override_settings(TELEGRAM_CHANNEL_ENABLED=True, TELEGRAM_BOT_TOKEN=BOT_TOKEN)
def test_telegram_launch_session(client, django_user_model):
    assert client.get("/")["X-Frame-Options"] == "DENY"
    assert "web.telegram.org" in client.get("/telegram/")["Content-Security-Policy"]
    assert client.post("/telegram/", {"init_data": "invalid"}).status_code == HTTPStatus.UNAUTHORIZED
    identity = {"id": TELEGRAM_USER_ID, "language_code": "uk"}
    data = {"init_data": signed_init_data(auth_date=int(time.time()), user=identity)}
    assert client.post("/telegram/?view=history", data).json()["url"] == "/readings/"
    assert client.session["locale"] == "uk"
    user = django_user_model.objects.get()
    assert not user.has_usable_password()
    assert client.get("/readings/").wsgi_request.user == user
    assert client.post("/telegram/", data).json()["url"] == "/"
    assert "web.telegram.org" in client.get("/")["Content-Security-Policy"]
    assert client.get("/admin/login/")["X-Frame-Options"] == "DENY"
    user.is_active = False
    user.save()
    assert client.post("/telegram/", data).status_code == HTTPStatus.UNAUTHORIZED


@pytest.mark.django_db
@override_settings(TELEGRAM_CHANNEL_ENABLED=True, TELEGRAM_BOT_TOKEN=BOT_TOKEN)
def test_telegram_cannot_claim_matching_local_username(client, django_user_model):
    django_user_model.objects.create_user(username=f"telegram_{TELEGRAM_USER_ID}")
    data = {"init_data": signed_init_data(auth_date=int(time.time()))}
    assert client.post("/telegram/", data).status_code == HTTPStatus.UNAUTHORIZED
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
@override_settings(TELEGRAM_CHANNEL_ENABLED=True, TELEGRAM_WEBHOOK_SECRET=BOT_TOKEN)
def test_telegram_webhook_private_commands(client):
    from django.core.management import call_command

    call_command("seed_demo", verbosity=0)
    message = {"chat": {"type": "private", "id": TELEGRAM_USER_ID}, "text": "/start", "from": {"language_code": "uk"}}

    def send(secret=BOT_TOKEN):
        return client.post(
            "/telegram/webhook/",
            {"message": message},
            content_type="application/json",
            HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN=secret,
        )

    assert send("wrong").status_code == HTTPStatus.FORBIDDEN
    reply = send().json()
    assert reply["method"] == "sendMessage"
    assert reply["reply_markup"]["inline_keyboard"][0][0]["web_app"]["url"].endswith("/telegram/")
    message["text"] = "/history"
    assert send().json()["reply_markup"]["inline_keyboard"][0][0]["web_app"]["url"].endswith("?view=history")
    message["text"] = "/daily"
    daily = send().json()["text"]
    assert "Ваша карта дня" in daily
    assert daily == send().json()["text"]
    message["chat"]["type"] = "group"
    assert send().content == b""


@pytest.mark.django_db
@override_settings(TELEGRAM_CHANNEL_ENABLED=True, TELEGRAM_BOT_TOKEN=BOT_TOKEN, TELEGRAM_WEBHOOK_SECRET=BOT_TOKEN)
def test_website_code_signs_in_to_same_mini_app_account(client, django_user_model):
    from users.models import TelegramLoginCode

    identity = {"init_data": signed_init_data(auth_date=int(time.time()))}
    client.post("/telegram/", identity)
    account_id = client.session["_auth_user_id"]
    client.post("/account/sign-out/")
    message = {
        "chat": {"type": "private", "id": TELEGRAM_USER_ID},
        "text": "/start login",
        "from": {"id": TELEGRAM_USER_ID},
    }
    reply = client.post(
        "/telegram/webhook/",
        {"message": message},
        content_type="application/json",
        HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN=BOT_TOKEN,
    ).json()
    assert reply["protect_content"]
    code = reply["text"].partition("<code>")[2].partition("</code>")[0]
    assert code.isdigit()
    assert reply["reply_markup"]["inline_keyboard"][0][0]["copy_text"]["text"] == code
    assert TelegramLoginCode.objects.get().digest != code
    payload = {"method": "telegram", "code": code}
    assert client.post("/account/sign-in/", payload).url == "/readings/"
    assert client.session["_auth_user_id"] == account_id
    assert django_user_model.objects.count() == 1
    assert not TelegramLoginCode.objects.exists()
    client.post("/account/sign-out/")
    assert client.post("/account/sign-in/", payload).status_code == HTTPStatus.BAD_REQUEST
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_replaced_and_expired_codes_cannot_be_redeemed():
    from django.utils import timezone

    from users.models import TelegramLoginCode
    from users.services.telegram_auth import issue_login_code, redeem_login_code

    first = issue_login_code(TELEGRAM_USER_ID)
    second = issue_login_code(TELEGRAM_USER_ID)
    with pytest.raises(TelegramAuthenticationError):
        redeem_login_code(first)
    TelegramLoginCode.objects.update(expires_at=timezone.now())
    with pytest.raises(TelegramAuthenticationError):
        redeem_login_code(second)
