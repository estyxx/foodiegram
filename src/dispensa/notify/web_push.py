import json
import logging
from http import HTTPStatus
from typing import TYPE_CHECKING

import requests
from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid
from py_vapid.utils import b64urlencode
from pywebpush import WebPushException, webpush

from dispensa.domain.errors import PushSendError, PushTargetGoneError

if TYPE_CHECKING:
    from dispensa.domain.timer_alerts import PushTarget

logger = logging.getLogger(__name__)

# A push the phone cannot take within this many seconds is dropped by the push
# service: a timer alert an hour late is noise.
_TTL_SECONDS = 600
_TIMEOUT_SECONDS = 10.0
# The push service says the subscription is gone for good.
_GONE = frozenset({HTTPStatus.NOT_FOUND, HTTPStatus.GONE})


def generate_vapid_key() -> str:
    """Return a new VAPID private key, base64url raw, for the VAPID_PRIVATE_KEY env."""
    vapid = Vapid()
    vapid.generate_keys()
    number = vapid.private_key.private_numbers().private_value
    return str(b64urlencode(number.to_bytes(32, "big")))


def public_key_for(private_key: str) -> str:
    """Return the browser's applicationServerKey for a VAPID private key."""
    vapid = Vapid.from_string(private_key=private_key)
    raw = vapid.public_key.public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.UncompressedPoint,
    )
    return str(b64urlencode(raw))


class WebPushSender:
    """Send encrypted Web Push messages signed with the app's VAPID key."""

    def __init__(self, *, private_key: str, subject: str) -> None:
        """Hold the VAPID key and the contact (mailto: or https:) push services see."""
        self._vapid = Vapid.from_string(private_key=private_key)
        self._subject = subject
        self.public_key = public_key_for(private_key)

    def send(
        self,
        target: PushTarget,
        *,
        title: str,
        body: str,
        tag: str,
        url: str | None = None,
    ) -> None:
        """Deliver one notification; tapping it opens url, or just the app.

        Raises PushTargetGoneError when the subscription is gone for good and
        PushSendError for anything that may work on a later try.
        """
        payload = json.dumps({"title": title, "body": body, "tag": tag, "url": url})
        try:
            webpush(
                subscription_info={
                    "endpoint": target.endpoint,
                    "keys": {"p256dh": target.p256dh, "auth": target.auth},
                },
                data=payload,
                vapid_private_key=self._vapid,
                vapid_claims={"sub": self._subject},
                ttl=_TTL_SECONDS,
                timeout=_TIMEOUT_SECONDS,
            )
        except WebPushException as exc:
            status = exc.response.status_code if exc.response is not None else None
            if status in _GONE:
                raise PushTargetGoneError(str(status)) from exc
            logger.exception("Web Push failed: status %s", status)
            raise PushSendError(str(status)) from exc
        except ValueError as exc:
            # Keys that are not valid base64 or not a curve point can never work.
            logger.warning("Web Push: unusable subscription keys (%s)", exc)
            raise PushTargetGoneError(str(exc)) from exc
        except requests.RequestException as exc:
            logger.exception("Web Push failed: %s", type(exc).__name__)
            raise PushSendError(type(exc).__name__) from exc
