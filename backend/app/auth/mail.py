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


# A new password, asked for by the owner ("forgot it") or by somebody who manages the
# accounts (the old one stopped working then).
_RESET = {
    "en": (
        "Choose a new password for {app}",
        "Hello, {name}!\n\n"
        "To choose a new password for your {app} account, open this link:\n\n"
        "{link}\n\n"
        "The link works for {hours} hours and only once.\n"
        "If you did not ask for it, ignore this message: your password stays as it is.",
    ),
    "ru": (
        "Новый пароль для {app}",
        "Здравствуйте, {name}!\n\n"
        "Чтобы задать новый пароль для учётной записи {app}, перейдите по ссылке:\n\n"
        "{link}\n\n"
        "Ссылка действует {hours} ч и срабатывает один раз.\n"
        "Если вы этого не просили, ничего не делайте: пароль останется прежним.",
    ),
    "zh": (
        "为 {app} 设置新密码",
        "{name}，您好！\n\n"
        "请点击下面的链接，为您的 {app} 账号设置新密码：\n\n"
        "{link}\n\n"
        "链接在 {hours} 小时内有效，且只能使用一次。\n"
        "如果不是您本人申请，请忽略这封邮件，密码不会改变。",
    ),
}
_RESET_BY_MANAGER = {
    "en": (
        "Choose a new password for {app}",
        "Hello, {name}!\n\n"
        "The people who run {app} asked for your password to be chosen anew; the old one\n"
        "no longer works. Open this link and choose one:\n\n"
        "{link}\n\n"
        "The link works for {hours} hours and only once.",
    ),
    "ru": (
        "Задайте новый пароль для {app}",
        "Здравствуйте, {name}!\n\n"
        "Администрация {app} попросила задать пароль заново, прежний больше не действует.\n"
        "Перейдите по ссылке и задайте новый:\n\n"
        "{link}\n\n"
        "Ссылка действует {hours} ч и срабатывает один раз.",
    ),
    "zh": (
        "请为 {app} 设置新密码",
        "{name}，您好！\n\n"
        "{app} 的管理人员要求重新设置您的密码，原密码已失效。请点击下面的链接设置新密码：\n\n"
        "{link}\n\n"
        "链接在 {hours} 小时内有效，且只能使用一次。",
    ),
}
# Something about the account changed: its owner is told, in case it was not them.
_NOTICE = {
    "en": (
        "{app}: {what}",
        "Hello, {name}!\n\n{what} — {when} UTC.\n\n"
        "If it was not you or somebody you asked, choose a new password at once\n"
        "({public_url}/forgot-password) and tell the people who run {app}.",
    ),
    "ru": (
        "{app}: {what}",
        "Здравствуйте, {name}!\n\n{what} — {when} UTC.\n\n"
        "Если это сделали не вы и не по вашей просьбе, сразу задайте новый пароль\n"
        "({public_url}/forgot-password) и сообщите администрации {app}.",
    ),
    "zh": (
        "{app}：{what}",
        "{name}，您好！\n\n{what} — {when} UTC。\n\n"
        "如果这不是您本人或您委托的人所为，请立即设置新密码（{public_url}/forgot-password），"
        "并告知 {app} 的管理人员。",
    ),
}
NOTICES = {
    "password_changed": {
        "en": "the password was changed",
        "ru": "пароль изменён",
        "zh": "密码已更改",
    },
    "role_changed": {"en": "the role was changed", "ru": "роль изменена", "zh": "角色已更改"},
    "permissions_changed": {
        "en": "the permissions were changed",
        "ru": "права изменены",
        "zh": "权限已更改",
    },
    "second_factor_enabled": {
        "en": "the second factor was set up",
        "ru": "включён второй фактор",
        "zh": "已启用双重验证",
    },
    "second_factor_reset": {
        "en": "the second factor was removed",
        "ru": "второй фактор сброшен",
        "zh": "双重验证已重置",
    },
    "signed_in_from_new_address": {
        "en": "a sign-in from an address not seen before",
        "ru": "вход с нового адреса",
        "zh": "从新地址登录",
    },
}


def _lang(locale: str) -> str:
    return locale.split("-")[0].lower()


def reset_link(public_url: str, token: str) -> str:
    return f"{public_url.rstrip('/')}/reset-password?token={quote(token)}"


def reset_mail(
    *,
    to: str,
    name: str,
    locale: str,
    public_url: str,
    token: str,
    ttl_hours: int,
    app_name: str,
    by_manager: bool = False,
) -> Mail:
    texts = _RESET_BY_MANAGER if by_manager else _RESET
    subject, body = texts.get(_lang(locale), texts["en"])
    return Mail(
        to=to,
        subject=subject.format(app=app_name),
        text=body.format(
            app=app_name, name=name, link=reset_link(public_url, token), hours=ttl_hours
        ),
    )


def notice_mail(
    *, to: str, name: str, locale: str, public_url: str, app_name: str, what: str, when: str
) -> Mail:
    lang = _lang(locale)
    subject, body = _NOTICE.get(lang, _NOTICE["en"])
    said = NOTICES[what].get(lang, NOTICES[what]["en"])
    return Mail(
        to=to,
        subject=subject.format(app=app_name, what=said),
        text=body.format(
            app=app_name,
            name=name,
            what=said[:1].upper() + said[1:],
            when=when,
            public_url=public_url.rstrip("/"),
        ),
    )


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
