from abc import ABC, abstractmethod

import httpx

from backend.app.core.config import settings


class MessagingProvider(ABC):
    @abstractmethod
    def send(self, recipient: str, message: str) -> str:
        """Send a message and return the provider message identifier."""


class TwilioSMSProvider(MessagingProvider):
    def send(self, recipient: str, message: str) -> str:
        if not all(
            (settings.twilio_account_sid, settings.twilio_auth_token, settings.twilio_from_number)
        ):
            raise RuntimeError("Twilio SMS is not configured")
        response = httpx.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{settings.twilio_account_sid}/Messages.json",
            data={"To": recipient, "From": settings.twilio_from_number, "Body": message},
            auth=(settings.twilio_account_sid, settings.twilio_auth_token),
            timeout=15,
        )
        response.raise_for_status()
        return response.json()["sid"]


class MetaWhatsAppProvider(MessagingProvider):
    def send(self, recipient: str, message: str) -> str:
        if not settings.whatsapp_phone_number_id or not settings.whatsapp_access_token:
            raise RuntimeError("WhatsApp Cloud API is not configured")
        response = httpx.post(
            f"https://graph.facebook.com/v20.0/{settings.whatsapp_phone_number_id}/messages",
            headers={"Authorization": f"Bearer {settings.whatsapp_access_token}"},
            json={
                "messaging_product": "whatsapp",
                "to": recipient,
                "type": "text",
                "text": {"body": message},
            },
            timeout=15,
        )
        response.raise_for_status()
        return response.json()["messages"][0]["id"]
