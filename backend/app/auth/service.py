"""Account use cases: registration, confirmation, signing in, roles and permissions.

The sessions themselves (refresh tokens) are in sessions.py.
"""

from __future__ import annotations

import logging
import secrets
import uuid
from collections.abc import Iterable
from datetime import timedelta
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import guests, handles, passwords, second_factor, throttle
from app.auth.hooks import role_hooks
from app.auth.mail import notice_mail, reset_mail, verification_mail
from app.auth.models import (
    OFFICIAL_USER_ID,
    PURPOSE_RESET,
    PURPOSE_VERIFY,
    UNUSABLE_PASSWORD,
    AdminPermission,
    EmailVerification,
    User,
)
from app.auth.permissions import for_role
from app.auth.schemas import RegisterIn, UserPatch
from app.auth.sessions import Sessions
from app.core import metrics
from app.core.authz import (
    ROLE_ADMIN,
    ROLE_DEVELOPER,
    ROLE_GUEST,
    ROLE_ROOT,
    ROLE_STUDENT,
    ROLE_TEACHER,
    ROLES,
)
from app.core.config import Settings
from app.core.db import utcnow
from app.core.errors import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    UnprocessableError,
)
from app.core.mail import Mailer, MailError
from app.core.security import (
    hash_password,
    hash_password_async,
    hash_refresh_token,
    verify_password_async,
)

logger = logging.getLogger(__name__)

# Verified when the e-mail is unknown, so that response time does not reveal which
# addresses are registered.
_DUMMY_HASH = hash_password("timing-equaliser")
_MAX_SETTINGS_BYTES = 8_192
# How many handles are made from a name before giving up, when others take them first.
_HANDLE_TRIES = 8
# Roles that can be given and taken; `root` is created once, at start-up, and stays.
ASSIGNABLE_ROLES: tuple[str, ...] = (ROLE_STUDENT, ROLE_TEACHER, ROLE_ADMIN, ROLE_DEVELOPER)
# The accounts that manage others: they need a second factor, and their owners hear by
# mail of a sign-in from an address not seen before.
STAFF_ROLES: tuple[str, ...] = passwords.STAFF_ROLES


class AuthService:
    def __init__(self, session: AsyncSession, settings: Settings, mailer: Mailer) -> None:
        self._session = session
        self._settings = settings
        self._mailer = mailer
        self.sessions = Sessions(session, settings)

    # ------------------------------------------------------------------- accounts

    async def register(self, data: RegisterIn) -> None:
        """Mail the address a link through which its account gets a password.

        The account is created without a password and without a handle: nobody can
        sign in as it, and it holds no name, until the link is opened. Whoever reads
        the mailbox chooses both, not whoever typed the address. Nothing is returned
        and nothing is raised for an address that is already known, so the answer
        does not tell which addresses are.
        """
        email = data.email.lower()
        name = data.display_name.strip()
        role = ROLE_TEACHER if data.role == ROLE_TEACHER else ROLE_STUDENT
        user = await self.find_by_email(email)
        if user is None:
            user = User(
                email=email,
                password_hash=UNUSABLE_PASSWORD,
                display_name=name,
                locale=data.locale,
                # Written explicitly: the column keeps a database default for the previous
                # release, whose accounts never had to be confirmed.
                email_verified_at=None,
            )
            self.assign_role(user, role)
            self._session.add(user)
            try:
                await self._session.flush()
            except IntegrityError:
                # A request racing this one registered the address and mails the link.
                await self._session.rollback()
                return
            metrics.REGISTRATIONS.labels(user.role).inc()
            await self.send_verification(user)
            return
        if not _awaits_password(user):
            # The address has an account that somebody can sign in to (or could, before
            # this release): it is neither changed nor written to.
            return
        # Nobody has opened a link yet. The newest request is the one to believe: the
        # earlier one may have been a typo, or somebody else's.
        user.display_name = name
        user.locale = data.locale
        self.assign_role(user, role)
        await self._session.commit()
        await self._send_again(user)

    async def handle_status(self, handle: str) -> tuple[bool, str | None]:
        """Whether an account choosing a handle now could take this one, and why not."""
        if handles.problem_with(handle) is not None:
            return False, "reserved"
        if not await handles.is_free(self._session, handle):
            return False, "taken"
        return True, None

    async def suggest_handle(self, name: str) -> str:
        return await handles.suggest(self._session, name)

    async def purge_expired_registrations(self) -> int:
        """Remove the accounts whose address nobody confirmed while the link worked.

        An address typed into the registration form is not an account until its
        owner opens the link. Left alone, such rows would hold the address (somebody
        mistyped it, or typed somebody else's) for ever. Once the last link mailed
        to it has expired the registration is forgotten, and the address can be
        registered again as if it never had been.

        Only what never had a password goes: the root and the official account wait
        for their confirmation with one, however long it takes. Returns how many
        were removed. Safe to run from every replica at once.
        """
        alive = (
            select(EmailVerification.id)
            .where(
                EmailVerification.user_id == User.id,
                EmailVerification.used_at.is_(None),
                EmailVerification.expires_at > utcnow(),
            )
            .exists()
        )
        # Older than a link lives: a row a moment old whose link is still being
        # written is not taken for one without any.
        ttl = timedelta(hours=self._settings.email_verification_ttl_hours)
        removed = await self._session.execute(
            delete(User)
            .where(
                User.password_hash == UNUSABLE_PASSWORD,
                User.email_verified_at.is_(None),
                User.id != OFFICIAL_USER_ID,
                User.role != ROLE_ROOT,
                User.created_at < utcnow() - ttl,
                ~alive,
            )
            .returning(User.id)
        )
        count = len(removed.all())
        await self._session.commit()
        if count:
            metrics.REGISTRATIONS_EXPIRED.inc(count)
            logger.info("removed %d registrations whose link was never opened", count)
        return count

    async def authenticate(
        self, email: str, password: str, code: str | None = None, ip: str | None = None
    ) -> User:
        """The account these are the password (and, if it has one, the second factor)
        of. Wrong passwords in a row make the account wait (auth/throttle.py)."""
        user = await self.find_by_email(email)
        if user is None or user.password_hash == UNUSABLE_PASSWORD:
            await verify_password_async(password, _DUMMY_HASH)
            metrics.LOGINS.labels("invalid_credentials").inc()
            raise UnauthorizedError("wrong e-mail or password", code="invalid_credentials")
        try:
            throttle.require_not_waiting(user)
        except AppError as refused:
            metrics.LOGINS.labels(refused.code).inc()
            raise
        if not await verify_password_async(password, user.password_hash):
            throttle.failed(user)
            await self._session.commit()
            metrics.LOGINS.labels("invalid_credentials").inc()
            raise UnauthorizedError("wrong e-mail or password", code="invalid_credentials")
        # Only after the password: what state an account is in is told to its owner alone.
        # The count of failures stays until the second factor is passed too: a known
        # password must not make guessing codes free.
        try:
            require_active(user)
            if user.totp_enabled_at is not None:
                if not code:
                    raise UnauthorizedError(
                        "enter the code of your authenticator", code="second_factor_required"
                    )
                self.check_second_factor(user, code)
        except AppError as refused:
            await self._session.commit()
            metrics.LOGINS.labels(refused.code).inc()
            raise
        throttle.succeeded(user)
        new_address = (
            user.role in STAFF_ROLES
            and ip is not None
            and user.last_sign_in_ip is not None
            and user.last_sign_in_ip != ip
        )
        if user.role in STAFF_ROLES and ip is not None:
            user.last_sign_in_ip = ip
        await self._session.commit()
        if new_address:
            await self.tell_owner(user, "signed_in_from_new_address")
        metrics.LOGINS.labels("ok").inc()
        return user

    async def get_user(self, user_id: uuid.UUID) -> User:
        """The account behind a token. Its state is read on every request, so being
        disabled, blocked or made to confirm again takes effect at once."""
        user = await self._session.get(User, user_id)
        if user is None:
            raise UnauthorizedError("account no longer exists", code="invalid_token")
        require_active(user)
        return user

    async def find_by_email(self, email: str) -> User | None:
        user: User | None = await self._session.scalar(
            select(User).where(User.email == email.lower())
        )
        return user

    async def require_by_email(self, email: str) -> User:
        user = await self.find_by_email(email)
        if user is None:
            raise NotFoundError(f"no account with e-mail {email!r}", code="user_not_found")
        return user

    async def update_user(self, user: User, patch: UserPatch) -> User:
        if patch.display_name is not None and guests.is_guest(user):
            raise ForbiddenError("a guest has no name to change", code="account_required")
        if patch.display_name is not None:
            user.display_name = patch.display_name.strip()
        if patch.locale is not None:
            user.locale = patch.locale
        if patch.settings is not None:
            if len(str(patch.settings)) > _MAX_SETTINGS_BYTES:
                raise ConflictError("settings are too large", code="settings_too_large")
            user.settings = patch.settings
        await self._session.commit()
        return user

    # ------------------------------------------------------------ e-mail confirmation

    async def _new_link(self, user: User, purpose: str) -> str:
        """Store a fresh token for a mailed link and return it. Commits."""
        token = secrets.token_urlsafe(32)
        self._session.add(
            EmailVerification(
                user_id=user.id,
                token_hash=hash_refresh_token(token),
                expires_at=utcnow() + timedelta(hours=self._settings.email_verification_ttl_hours),
                purpose=purpose,
            )
        )
        await self._session.commit()
        return token

    async def send_verification(self, user: User) -> None:
        """Store a fresh confirmation token and mail its link. Commits.

        A mail server that is down must not undo the registration: the failure is
        logged and the person can ask for the message again.
        """
        token = await self._new_link(user, PURPOSE_VERIFY)
        ttl = self._settings.email_verification_ttl_hours
        mail = verification_mail(
            to=user.email,
            name=user.display_name,
            locale=user.locale,
            public_url=self._settings.public_url,
            token=token,
            ttl_hours=ttl,
            app_name=self._settings.app_name,
            password_required=user.password_hash == UNUSABLE_PASSWORD,
        )
        try:
            await self._mailer.send(mail)
        except MailError:
            # The id, not the address: logs are kept longer and read by more people.
            logger.exception("confirmation mail to account %s was not sent", user.id)

    async def resend_verification(self, email: str) -> None:
        """Mail the link again. Says nothing about whether the address is registered,
        and does nothing if a message went out a moment ago."""
        user = await self.find_by_email(email)
        if user is None or user.email_verified_at is not None:
            return
        if user.id == OFFICIAL_USER_ID and user.password_hash == UNUSABLE_PASSWORD:
            # The stand-in owner of the official course: nobody is behind its address.
            return
        await self._send_again(user)

    async def _send_again(self, user: User) -> None:
        latest = await self._session.scalar(
            select(func.max(EmailVerification.created_at)).where(
                EmailVerification.user_id == user.id,
                EmailVerification.purpose == PURPOSE_VERIFY,
            )
        )
        wait = timedelta(seconds=self._settings.email_resend_seconds)
        if latest is not None and utcnow() - latest < wait:
            return
        await self.send_verification(user)

    async def verification(self, token: str, purpose: str = PURPOSE_VERIFY) -> User:
        """The account a link was mailed to, while the link still works. Changes nothing."""
        user: User | None = await self._session.scalar(
            select(User)
            .join(EmailVerification, EmailVerification.user_id == User.id)
            .where(
                EmailVerification.token_hash == hash_refresh_token(token),
                EmailVerification.purpose == purpose,
                EmailVerification.used_at.is_(None),
                EmailVerification.expires_at > utcnow(),
            )
        )
        if user is None:
            raise _invalid_link()
        return user

    async def verify_email(
        self, token: str, password: str | None = None, handle: str | None = None
    ) -> tuple[User, bool]:
        """Confirm the address the token was mailed to. A token works once.

        An account registered without a password gets it here, and only here, and
        its handle with it: the one asked for if nobody has it, else one made from
        its name. An account that has a password keeps it, and its handle, whatever
        is sent. Returns the account and whether its password was set by this call.
        """
        user = await self.verification(token)
        needs_password = user.password_hash == UNUSABLE_PASSWORD
        if needs_password and password is None:
            raise UnprocessableError("choose a password", code="password_required")
        if not needs_password and password is not None:
            raise UnprocessableError(
                "this account already has a password", code="password_not_expected"
            )
        if not needs_password and handle is not None:
            raise UnprocessableError(
                "this account already has a handle", code="handle_not_expected"
            )
        if password is not None:
            passwords.require_good(password, role=user.role, email=user.email)
        if handle is not None:
            if handles.problem_with(handle) is not None:
                raise UnprocessableError("this handle cannot be used", code="handle_reserved")
            if not await handles.is_free(self._session, handle):
                raise _handle_taken()
        # Before the token is spent: hashing is slow, and nothing is held meanwhile.
        password_hash = await hash_password_async(password) if password is not None else None
        if password_hash is None:
            return await self._confirm(user, token, None, None), False
        # Read now: a failed attempt below rolls back, and the row is then stale.
        name = user.display_name
        for _ in range(_HANDLE_TRIES):
            wanted = handle or await handles.suggest(self._session, name)
            try:
                return await self._confirm(user, token, password_hash, wanted), True
            except IntegrityError:
                # Somebody took the handle between the look and the write. Nothing of
                # this attempt was kept: the link is as good as it was.
                await self._session.rollback()
                if handle is not None:
                    raise _handle_taken() from None
        raise ConflictError("could not find a free handle; try again", code="try_again")

    async def _confirm(
        self, user: User, token: str, password_hash: str | None, handle: str | None
    ) -> User:
        """Spend the link and write what it confirms, in one transaction."""
        now = utcnow()
        user_id = await self._session.scalar(
            update(EmailVerification)
            .where(
                EmailVerification.token_hash == hash_refresh_token(token),
                EmailVerification.purpose == PURPOSE_VERIFY,
                EmailVerification.used_at.is_(None),
                EmailVerification.expires_at > now,
            )
            .values(used_at=now)
            .returning(EmailVerification.user_id)
        )
        if user_id is None:
            await self._session.rollback()
            raise _invalid_link()
        values: dict[str, Any] = {"email_verified_at": now}
        owner = [User.id == user_id]
        if password_hash is not None:
            values["password_hash"] = password_hash
            values["handle"] = handle
            # Two links of one account opened at once: the password is set by one of them.
            owner.append(User.password_hash == UNUSABLE_PASSWORD)
        changed = await self._session.scalar(
            update(User).where(*owner).values(**values).returning(User.id)
        )
        if changed is None:
            await self._session.rollback()
            raise _invalid_link()
        # Links from earlier messages stop working too.
        await self._session.execute(
            update(EmailVerification)
            .where(EmailVerification.user_id == user_id, EmailVerification.used_at.is_(None))
            .values(used_at=now)
        )
        await self._session.commit()
        await self._session.refresh(user)
        return user

    async def end_every_session(self, user: User) -> None:
        """Sign the account out everywhere: every refresh token stops working."""
        await self.sessions.delete_all(user.id)
        await self._session.commit()

    # ---------------------------------------------------------------------- passwords

    async def change_password(self, user: User, current: str, new: str) -> None:
        """The owner, knowing the password, chooses another. Every session of the account
        ends: the caller opens a new one for the browser that asked."""
        if user.password_hash == UNUSABLE_PASSWORD or not await verify_password_async(
            current, user.password_hash
        ):
            raise ForbiddenError("the current password is wrong", code="wrong_password")
        passwords.require_good(new, role=user.role, email=user.email)
        user.password_hash = await hash_password_async(new)
        throttle.succeeded(user)
        await self.sessions.delete_all(user.id)
        await self._session.commit()
        await self.tell_owner(user, "password_changed")

    async def request_password_reset(self, email: str) -> None:
        """Mail a link through which a new password is chosen. Says nothing about whether
        the address is known, and does nothing if a link went out a moment ago."""
        user = await self.find_by_email(email)
        if user is None or guests.is_guest(user) or user.email_verified_at is None:
            # Unknown, or a registration nobody finished: its own link sets the password.
            return
        latest = await self._session.scalar(
            select(func.max(EmailVerification.created_at)).where(
                EmailVerification.user_id == user.id,
                EmailVerification.purpose == PURPOSE_RESET,
            )
        )
        if latest is not None and utcnow() - latest < timedelta(
            seconds=self._settings.email_resend_seconds
        ):
            return
        await self.send_reset(user)

    async def send_reset(self, user: User, *, by_manager: bool = False) -> None:
        """Mail a link to choose a new password. Commits."""
        token = await self._new_link(user, PURPOSE_RESET)
        mail = reset_mail(
            to=user.email,
            name=user.display_name,
            locale=user.locale,
            public_url=self._settings.public_url,
            token=token,
            ttl_hours=self._settings.email_verification_ttl_hours,
            app_name=self._settings.app_name,
            by_manager=by_manager,
        )
        try:
            await self._mailer.send(mail)
        except MailError:
            logger.exception("password mail to account %s was not sent", user.id)

    async def reset_password(self, token: str, password: str) -> User:
        """Choose a new password through a mailed link. The link works once; the links
        mailed before it stop working, every session ends, and the address counts as
        confirmed: whoever opened the link reads its mailbox."""
        user = await self.verification(token, PURPOSE_RESET)
        passwords.require_good(password, role=user.role, email=user.email)
        password_hash = await hash_password_async(password)
        now = utcnow()
        spent = await self._session.scalar(
            update(EmailVerification)
            .where(
                EmailVerification.token_hash == hash_refresh_token(token),
                EmailVerification.purpose == PURPOSE_RESET,
                EmailVerification.used_at.is_(None),
                EmailVerification.expires_at > now,
            )
            .values(used_at=now)
            .returning(EmailVerification.user_id)
        )
        if spent is None:
            await self._session.rollback()
            raise _invalid_link()
        await self._session.execute(
            update(EmailVerification)
            .where(
                EmailVerification.user_id == user.id,
                EmailVerification.purpose == PURPOSE_RESET,
                EmailVerification.used_at.is_(None),
            )
            .values(used_at=now)
        )
        user.password_hash = password_hash
        if user.email_verified_at is None:
            user.email_verified_at = now
        throttle.succeeded(user)
        await self.sessions.delete_all(user.id)
        await self._session.commit()
        await self.tell_owner(user, "password_changed")
        return user

    async def tell_owner(self, user: User, what: str) -> None:
        """Mail the owner that something about the account changed (auth/mail.py,
        NOTICES), in case it was not them. A mail that fails changes nothing."""
        mail = notice_mail(
            to=user.email,
            name=user.display_name,
            locale=user.locale,
            public_url=self._settings.public_url,
            app_name=self._settings.app_name,
            what=what,
            when=utcnow().strftime("%Y-%m-%d %H:%M"),
        )
        try:
            await self._mailer.send(mail)
        except MailError:
            logger.exception("notice %s to account %s was not sent", what, user.id)

    # ------------------------------------------------------------------ second factor

    def needs_second_factor(self, user: User) -> bool:
        return needs_second_factor(user, self._settings)

    async def begin_second_factor(self, user: User) -> tuple[str, str]:
        """A new secret for the authenticator, kept until a code of it is shown. Returns
        the secret, to type in, and the address an authenticator reads."""
        if user.totp_enabled_at is not None:
            raise ConflictError("the second factor is already set up", code="second_factor_on")
        secret = second_factor.new_secret()
        user.totp_secret = second_factor.seal(secret, self._settings.second_factor_key)
        await self._session.commit()
        uri = second_factor.provisioning_uri(secret, user.email, self._settings.app_name)
        return secret, uri

    async def enable_second_factor(self, user: User, code: str) -> list[str]:
        """Switch the factor on, given a code of the new secret. Returns the recovery
        codes, shown this once."""
        if user.totp_enabled_at is not None:
            raise ConflictError("the second factor is already set up", code="second_factor_on")
        if user.totp_secret is None:
            raise ConflictError("start setting up the second factor first", code="no_secret")
        secret = second_factor.unseal(user.totp_secret, self._settings.second_factor_key)
        step = second_factor.matching_step(secret, code)
        if step is None:
            raise UnprocessableError("this is not the code of the authenticator", code="wrong_code")
        codes = second_factor.new_recovery_codes()
        user.totp_recovery = [second_factor.hash_recovery_code(c) for c in codes]
        user.totp_enabled_at = utcnow()
        user.totp_last_step = step
        await self._session.commit()
        await self.tell_owner(user, "second_factor_enabled")
        return codes

    def check_second_factor(self, user: User, code: str) -> None:
        """Take a code of the authenticator, or one of the recovery codes (which is then
        used up). A code is taken once. Does not commit."""
        if user.totp_secret is None or user.totp_enabled_at is None:
            return
        secret = second_factor.unseal(user.totp_secret, self._settings.second_factor_key)
        step = second_factor.matching_step(secret, code)
        if step is not None and (user.totp_last_step is None or step > user.totp_last_step):
            user.totp_last_step = step
            return
        hashed = second_factor.hash_recovery_code(code)
        if step is None and hashed in user.totp_recovery:
            user.totp_recovery = [h for h in user.totp_recovery if h != hashed]
            return
        throttle.failed(user)
        raise UnauthorizedError("the code is wrong or was used already", code="wrong_code")

    def reset_second_factor(self, user: User) -> None:
        """Remove the factor (from the server, when the phone and the codes are lost).
        Every session ends; it is set up anew at the next sign-in. Does not commit."""
        user.totp_secret = None
        user.totp_enabled_at = None
        user.totp_last_step = None
        user.totp_recovery = []

    async def confirm_actor(self, user: User, password: str | None, code: str | None) -> None:
        """Before a change to somebody else's account: the one asking types their
        password again, and the code of their second factor if they have one. A stolen
        session alone does not do it."""
        if not password:
            raise ForbiddenError("confirm with your password", code="password_required")
        throttle.require_not_waiting(user)
        if not await verify_password_async(password, user.password_hash):
            throttle.failed(user)
            await self._session.commit()
            raise ForbiddenError("the password is wrong", code="wrong_password")
        if user.totp_enabled_at is not None:
            if not code:
                await self._session.commit()
                raise ForbiddenError(
                    "confirm with the code of your authenticator", code="second_factor_required"
                )
            try:
                self.check_second_factor(user, code)
            except AppError:
                await self._session.commit()
                raise
        throttle.succeeded(user)

    async def require_confirmation_again(self, user: User) -> None:
        """Close the account until its address is confirmed anew, and mail the link."""
        user.email_verified_at = None
        await self.sessions.delete_all(user.id)
        await self.send_verification(user)

    # -------------------------------------------------------------------------- roles

    def assign_role(self, user: User, role: str) -> None:
        """Give the account this role in place of the one it has. Does not commit."""
        if role not in ROLES:
            raise ValueError(f"unknown role: {role!r}")
        user.role = role
        # A role keeps only the permissions made for it; root holds them all without rows.
        allowed = set(for_role(role))
        user.permission_rows = [row for row in user.permission_rows if row.permission in allowed]

    async def set_role_by_email(self, email: str, role: str) -> User:
        """From the server (scripts/roles.py), where nobody signs in to do it. Through
        the application roles are changed by the managers of the accounts
        (auth/management.py), never root's."""
        if role not in ASSIGNABLE_ROLES:
            raise ValueError(f"the role {role!r} cannot be given or taken")
        user = await self.require_by_email(email)
        if user.role == ROLE_ROOT:
            raise ValueError("the root account keeps its role")
        if user.role == ROLE_GUEST:
            raise ValueError("a guest is not an account: it has no role to change")
        await self.change_role(user, role)
        await self._session.commit()
        return user

    async def change_role(self, user: User, role: str) -> None:
        """Give an existing account another role, and let what it held because of the
        one it had go with it (see `auth.hooks`). Does not commit."""
        previous = user.role
        self.assign_role(user, role)
        if previous == role:
            return
        await self._session.flush()
        for hook in role_hooks():
            await hook(self._session, user.id, previous, role)

    def set_permissions_of(
        self, user: User, permissions: Iterable[str], granted_by: uuid.UUID
    ) -> tuple[set[str], set[str]]:
        """Replace what the account may do beyond its role. Returns what was given and
        what was taken. Does not commit."""
        possible = for_role(user.role)
        if not possible:
            raise ConflictError(
                f"an account of the role {user.role} holds no permissions", code="no_permissions"
            )
        wanted = set(permissions)
        wrong = wanted - set(possible)
        if wrong:
            raise UnprocessableError(
                f"not for the role {user.role}: {', '.join(sorted(wrong))}",
                code="permission_not_for_role",
            )
        before = set(user.permission_set)
        kept = [row for row in user.permission_rows if row.permission in wanted]
        held = {row.permission for row in kept}
        user.permission_rows = kept + [
            AdminPermission(permission=permission, granted_by=granted_by)
            for permission in possible
            if permission in wanted - held
        ]
        return wanted - before, before - wanted

    async def _managed(self, user_id: uuid.UUID) -> User:
        user = await self._session.get(User, user_id)
        if user is None:
            raise NotFoundError("no such account", code="user_not_found")
        if user.role == ROLE_ROOT:
            raise ForbiddenError("the root account cannot be changed", code="root_immutable")
        if user.role == ROLE_GUEST:
            raise NotFoundError("no such account", code="user_not_found")
        return user

    async def list_accounts(
        self, *, query: str | None, role: str | None, cursor: str | None, limit: int
    ) -> tuple[list[User], str | None]:
        """Accounts ordered by e-mail; `cursor` is the last e-mail of the previous page.
        Guests are not accounts anybody manages, and are not listed."""
        statement = (
            select(User).where(User.role != ROLE_GUEST).order_by(User.email).limit(limit + 1)
        )
        if query:
            pattern = f"%{query.lower()}%"
            statement = statement.where(
                User.email.like(pattern) | func.lower(User.display_name).like(pattern)
            )
        if role:
            statement = statement.where(User.role == role)
        if cursor:
            statement = statement.where(User.email > cursor)
        users = list(await self._session.scalars(statement))
        more = len(users) > limit
        users = users[:limit]
        return users, users[-1].email if more and users else None

    # --------------------------------------------------------------------- the root

    async def root(self) -> User | None:
        user: User | None = await self._session.scalar(select(User).where(User.role == ROLE_ROOT))
        return user

    async def set_disabled(self, user: User, disabled: bool) -> None:
        """Switch an account off (and end every session of it) or back on."""
        user.disabled_at = utcnow() if disabled else None
        if disabled:
            await self.sessions.delete_all(user.id)
        await self._session.commit()

    # ----------------------------------------------------------------------- sessions

    async def refresh(self, token: str) -> tuple[User, str]:
        """Exchange a refresh token for a new one, for an account that may still sign in."""
        user = await self.get_user(await self.sessions.spend(token))
        return user, await self.sessions.issue(user.id)

    # ------------------------------------------------------------------------ guests

    async def guest_session(self, token: str | None, locale: str) -> tuple[User, str]:
        """A session for somebody about to do something in a public lesson.

        The session the browser already has, if it has one that works (of a guest or of
        an account: this is never a way out of one); otherwise a new guest's.
        """
        if token and await self.sessions.owner(token) is not None:
            return await self.refresh(token)
        guest = await guests.create(self._session, locale)
        return guest, await self.sessions.issue(guest.id)

    async def adopt_guest(self, token: str | None, user: User) -> None:
        """Move into `user` what was done as the guest whose session `token` is, if it
        is one: the browser that signs in, or finishes a registration, was the guest's.

        Signing in comes first: if the merge fails, the account is entered all the same,
        and the guest is left as it was (it goes when unused, see `purge_idle_guests`).
        The failure is logged and counted (`easymusic_auth_guests_total{event="merge_failed"}`).
        """
        if not token or guests.is_guest(user):
            return
        owner = await self.sessions.owner(token)
        if owner is None or owner == user.id:
            return
        try:
            await guests.merge_into(self._session, owner, user.id)
        except Exception:
            logger.exception("what guest %s did was not moved into account %s", owner, user.id)
            metrics.GUESTS.labels("merge_failed").inc()
            await self._session.rollback()
            # The rollback expired the account as loaded; the sign-in goes on with it.
            await self._session.refresh(user)

    async def purge_idle_guests(self) -> int:
        return await guests.purge_idle(self._session, self._settings.guest_ttl_days)


def needs_second_factor(user: User, settings: Settings) -> bool:
    """An account that manages others, without the second factor it must have."""
    return (
        settings.require_second_factor and user.role in STAFF_ROLES and user.totp_enabled_at is None
    )


def _awaits_password(user: User) -> bool:
    """Registered, and the link that sets the password has not been opened yet."""
    return (
        user.password_hash == UNUSABLE_PASSWORD
        and user.email_verified_at is None
        and user.id != OFFICIAL_USER_ID
    )


def _handle_taken() -> ConflictError:
    return ConflictError("this handle is taken", code="handle_taken")


def _invalid_link() -> AppError:
    return AppError(
        "this confirmation link is invalid, already used or expired",
        code="invalid_verification_token",
    )


def require_active(user: User) -> None:
    """Refuse an account that exists but may not act right now, saying why."""
    if user.disabled_at is not None:
        raise ForbiddenError("this account is switched off", code="account_disabled")
    if user.blocked_at is not None:
        raise ForbiddenError("this account is blocked", code="account_blocked")
    if user.email_verified_at is None:
        raise ForbiddenError("confirm your e-mail address first", code="email_not_verified")
    if user.password_hash == UNUSABLE_PASSWORD and user.role != ROLE_GUEST:
        # A manager asked for a new password: an access token given before is no
        # longer good either, whatever time it has left.
        raise ForbiddenError("choose a new password first", code="password_reset_required")
