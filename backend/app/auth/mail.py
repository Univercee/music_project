"""The messages the auth module sends, in the reader's language."""

from __future__ import annotations

from urllib.parse import quote

from app.core.mail import Mail

_VERIFY = {
    "en": (
        "Confirm your e-mail for {app}",
        "Hello, {name}!\n\n"
        "To finish creating your {app} account, confirm this e-mail address:\n\n"
        "{link}\n\n"
        "The link works for {hours} hours and only once. Until then you cannot sign in.\n"
        "If you did not create this account, ignore this message.",
    ),
    "ru": (
        "Подтвердите e-mail для {app}",
        "Здравствуйте, {name}!\n\n"
        "Чтобы завершить регистрацию в {app}, подтвердите этот адрес:\n\n"
        "{link}\n\n"
        "Ссылка действует {hours} ч и срабатывает один раз. До подтверждения войти нельзя.\n"
        "Если вы не создавали учётную запись, просто не отвечайте на это письмо.",
    ),
    "zh": (
        "请确认您在 {app} 的邮箱",
        "{name}，您好！\n\n"
        "请点击下面的链接确认邮箱，完成 {app} 账号的注册：\n\n"
        "{link}\n\n"
        "链接在 {hours} 小时内有效，且只能使用一次。确认之前无法登录。\n"
        "如果不是您本人注册，请忽略这封邮件。",
    ),
}

# For an account that has no password yet: the link is where it is chosen.
_SET_PASSWORD = {
    "en": (
        "Finish creating your {app} account",
        "Hello, {name}!\n\n"
        "To finish creating your {app} account, open this link and choose a password:\n\n"
        "{link}\n\n"
        "The link works for {hours} hours and only once. Until then you cannot sign in.\n"
        "If you did not create this account, ignore this message.",
    ),
    "ru": (
        "Завершите регистрацию в {app}",
        "Здравствуйте, {name}!\n\n"
        "Чтобы завершить регистрацию в {app}, перейдите по ссылке и задайте пароль:\n\n"
        "{link}\n\n"
        "Ссылка действует {hours} ч и срабатывает один раз. До этого войти нельзя.\n"
        "Если вы не создавали учётную запись, просто не отвечайте на это письмо.",
    ),
    "zh": (
        "完成 {app} 账号的注册",
        "{name}，您好！\n\n"
        "请点击下面的链接并设置密码，完成 {app} 账号的注册：\n\n"
        "{link}\n\n"
        "链接在 {hours} 小时内有效，且只能使用一次。在此之前无法登录。\n"
        "如果不是您本人注册，请忽略这封邮件。",
    ),
}


def verification_link(public_url: str, token: str) -> str:
    return f"{public_url.rstrip('/')}/verify-email?token={quote(token)}"


def verification_mail(
    *,
    to: str,
    name: str,
    locale: str,
    public_url: str,
    token: str,
    ttl_hours: int,
    app_name: str,
    password_required: bool = False,
) -> Mail:
    texts = _SET_PASSWORD if password_required else _VERIFY
    subject, body = texts.get(locale.split("-")[0].lower(), texts["en"])
    return Mail(
        to=to,
        subject=subject.format(app=app_name),
        text=body.format(
            app=app_name, name=name, link=verification_link(public_url, token), hours=ttl_hours
        ),
    )
