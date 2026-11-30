import asyncio
import smtplib
import ssl
from email.message import EmailMessage

from sfi_api.config import get_settings


def _send_smtp_message(message: EmailMessage) -> None:
    settings = get_settings()
    if not all(
        (
            settings.smtp_host,
            settings.smtp_username,
            settings.smtp_password,
            settings.smtp_from_email,
        )
    ):
        raise RuntimeError("O provedor SMTP de recuperação de senha não está configurado.")

    context = ssl.create_default_context()
    if settings.smtp_use_ssl:
        with smtplib.SMTP_SSL(
            settings.smtp_host,
            settings.smtp_port,
            context=context,
            timeout=20,
        ) as client:
            client.login(settings.smtp_username, settings.smtp_password)
            client.send_message(message)
        return

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as client:
        client.ehlo()
        if settings.smtp_starttls:
            client.starttls(context=context)
            client.ehlo()
        client.login(settings.smtp_username, settings.smtp_password)
        client.send_message(message)


async def send_password_reset_email(to_email: str, reset_url: str) -> None:
    settings = get_settings()
    if not settings.smtp_from_email:
        raise RuntimeError("O remetente SMTP de recuperação de senha não está configurado.")

    message = EmailMessage()
    message["Subject"] = "Redefinição de senha — SFI"
    message["From"] = settings.smtp_from_email
    message["To"] = to_email
    message.set_content(
        "Recebemos uma solicitação para redefinir a senha da sua conta SFI.\n\n"
        f"Use este link para criar uma nova senha: {reset_url}\n\n"
        "O link expira em 30 minutos e só pode ser usado uma vez. "
        "Se você não solicitou a redefinição, ignore esta mensagem."
    )
    await asyncio.to_thread(_send_smtp_message, message)
