import base64
import time
import hmac
import hashlib
import secrets
from email.message import EmailMessage
from urllib.parse import urlencode

import requests

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_API = "https://gmail.googleapis.com/gmail/v1/users/me"




def create_oauth_state(client_secret):
    timestamp = str(int(time.time()))
    nonce = secrets.token_urlsafe(32)
    message = f"{timestamp}.{nonce}"
    signature = hmac.new(
        client_secret.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256
    ).hexdigest()
    return f"{message}.{signature}"


def verify_oauth_state(state, client_secret):
    try:
        timestamp, nonce, signature = state.split(".", 2)
        issued_at = int(timestamp)

        # State expires after 10 minutes
        age = time.time() - issued_at
        if age < -60 or age > 600:
            return False

        message = f"{timestamp}.{nonce}"
        expected = hmac.new(
            client_secret.encode("utf-8"),
            message.encode("utf-8"),
            hashlib.sha256
        ).hexdigest()

        return hmac.compare_digest(signature, expected)
    except (ValueError, TypeError, AttributeError):
        return False


def build_auth_url(client_id, redirect_uri, state):
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": (
            "https://www.googleapis.com/auth/gmail.readonly "
            "https://www.googleapis.com/auth/gmail.compose"
        ),
        "access_type": "offline",
        "prompt": "consent",
        "state": state
    }
    return GOOGLE_AUTH_URL + "?" + urlencode(params)


def exchange_code(code, client_id, client_secret, redirect_uri):
    response = requests.post(
        GOOGLE_TOKEN_URL,
        data={
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code"
        },
        timeout=30
    )
    response.raise_for_status()
    return response.json()


def refresh_access_token(refresh_token, client_id, client_secret):
    response = requests.post(
        GOOGLE_TOKEN_URL,
        data={
            "refresh_token": refresh_token,
            "client_id": client_id,
            "client_secret": client_secret,
            "grant_type": "refresh_token"
        },
        timeout=30
    )
    response.raise_for_status()
    return response.json()


def gmail_request(method, endpoint, access_token, **kwargs):
    response = requests.request(
        method,
        GMAIL_API + endpoint,
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=30,
        **kwargs
    )
    response.raise_for_status()
    return response.json() if response.content else {}


def _decode_body(data):
    if not data:
        return ""
    padding = "=" * (-len(data) % 4)
    decoded = base64.urlsafe_b64decode(data + padding)
    return decoded.decode("utf-8", errors="replace")


def _extract_text(payload):
    mime_type = payload.get("mimeType", "")
    body = payload.get("body", {}).get("data")

    if mime_type == "text/plain" and body:
        return _decode_body(body)

    for part in payload.get("parts", []):
        result = _extract_text(part)
        if result:
            return result

    if body:
        return _decode_body(body)

    return ""


def _email_summary(access_token, message_id):
    message = gmail_request(
        "GET",
        f"/messages/{message_id}",
        access_token,
        params={"format": "metadata", "metadataHeaders": ["From", "Subject", "Date"]}
    )

    headers = {
        item["name"].lower(): item["value"]
        for item in message.get("payload", {}).get("headers", [])
    }

    return {
        "id": message_id,
        "thread_id": message.get("threadId", ""),
        "from": headers.get("from", "Unknown"),
        "subject": headers.get("subject", "(No subject)"),
        "date": headers.get("date", "")
    }


# Function 1: Recent emails
def list_recent_emails(access_token, limit=10):
    data = gmail_request(
        "GET",
        "/messages",
        access_token,
        params={"maxResults": min(max(int(limit), 1), 20)}
    )

    return [
        _email_summary(access_token, item["id"])
        for item in data.get("messages", [])
    ]


# Function 2: Search emails
def search_emails(access_token, query, limit=10):
    data = gmail_request(
        "GET",
        "/messages",
        access_token,
        params={
            "q": query,
            "maxResults": min(max(int(limit), 1), 20)
        }
    )

    return [
        _email_summary(access_token, item["id"])
        for item in data.get("messages", [])
    ]


# Function 3: Read an email
def read_email(access_token, message_id):
    message = gmail_request(
        "GET",
        f"/messages/{message_id}",
        access_token,
        params={"format": "full"}
    )

    headers = {
        item["name"].lower(): item["value"]
        for item in message.get("payload", {}).get("headers", [])
    }

    return {
        "from": headers.get("from", ""),
        "to": headers.get("to", ""),
        "subject": headers.get("subject", ""),
        "date": headers.get("date", ""),
        "body": _extract_text(message.get("payload", {})) or
                "(No readable plain-text body found.)"
    }


# Function 4: Create a Gmail draft
def create_email_draft(access_token, recipient, subject, body):
    email_message = EmailMessage()
    email_message["To"] = recipient
    email_message["Subject"] = subject
    email_message.set_content(body)

    raw = base64.urlsafe_b64encode(
        email_message.as_bytes()
    ).decode("utf-8")

    return gmail_request(
        "POST",
        "/drafts",
        access_token,
        json={"message": {"raw": raw}}
    )


# Function 5: Send an existing draft only
def send_email(access_token, draft_id):
    return gmail_request(
        "POST",
        "/drafts/send",
        access_token,
        json={"id": draft_id}
    )
