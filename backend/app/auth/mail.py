"""The messages the auth module sends, in the reader's language."""

from __future__ import annotations

from urllib.parse import quote

from app.core.mail import Mail

_VERIFY = {
    "en": (
        "Confirm your e-mail for FiftyMinutesLearn",
        "Hello, {name}!\n\n"
        "To finish creating your FiftyMinutesLearn account, confirm this e-mail address:\n\n"
        "{link}\n\n"
        "The link works for {hours} hours and only once. Until then you cannot sign in.\n"
        "If you did not create this account, ignore this message.",
    ),
    "ru": (
        "Подтвердите e-mail для FiftyMinutesLearn",
        "Здравствуйте, {name}!\n\n"
        "Чтобы завершить регистрацию в FiftyMinutesLearn, подтвердите этот адрес:\n\n"
        "{link}\n\n"
        "Ссылка действует {hours} ч и срабатывает один раз. До подтверждения войти нельзя.\n"
        "Если вы не создавали учётную запись, просто не отвечайте на это письмо.",
    ),
    "zh": (
        "请确认您在 FiftyMinutesLearn 的邮箱",
        "{name}，您好！\n\n"
        "请点击下面的链接确认邮箱，完成 FiftyMinutesLearn 账号的注册：\n\n"
        "{link}\n\n"
        "链接在 {hours} 小时内有效，且只能使用一次。确认之前无法登录。\n"
        "如果不是您本人注册，请忽略这封邮件。",
    ),
}


def verification_link(public_url: str, token: str) -> str:
    return f"{public_url.rstrip('/')}/verify-email?token={quote(token)}"


def verification_mail(
    *, to: str, name: str, locale: str, public_url: str, token: str, ttl_hours: int
) -> Mail:
    subject, body = _VERIFY.get(locale.split("-")[0].lower(), _VERIFY["en"])
    return Mail(
        to=to,
        subject=subject,
        text=body.format(name=name, link=verification_link(public_url, token), hours=ttl_hours),
    )
