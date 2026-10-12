"""Account and session use cases."""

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

from app.auth import handles
from app.auth.mail import verification_mail
from app.auth.models import (
    OFFICIAL_USER_ID,
    UNUSABLE_PASSWORD,
    AdminPermission,
    EmailVerification,
    RefreshToken,
    User,
)
from app.auth.permissions import PERMISSIONS
from app.auth.schemas import RegisterIn, UserPatch
from app.core import metrics
from app.core.authz import ROLE_ADMIN, ROLE_ROOT, ROLE_STUDENT, ROLE_TEACHER, ROLES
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
    new_refresh_token,
    verify_password_async,
)

logger = logging.getLogger(__name__)

# Verified when the e-mail is unknown, so that response time does not reveal which
# addresses are registered.
_DUMMY_HASH = hash_password("timing-equaliser")
_MAX_SETTINGS_BYTES = 8_192
_REUSE_GRACE = timedelta(seconds=20)
# How many handles are made from a name before giving up, when others take them first.
_HANDLE_TRIES = 8
# Roles that can be given and taken; `root` is created once, at start-up, and stays.
ASSIGNABLE_ROLES: tuple[str, ...] = (ROLE_STUDENT, ROLE_TEACHER, ROLE_ADMIN)


class AuthService:
    def __init__(self, session: AsyncSession, settings: Settings, mailer: Mailer) -> None:
        self._session = session
        self._settings = settings
        self._mailer = mailer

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

    async def authenticate(self, email: str, password: str) -> User:
        user = await self.find_by_email(email)
        if user is None or user.password_hash == UNUSABLE_PASSWORD:
            await verify_password_async(password, _DUMMY_HASH)
            metrics.LOGINS.labels("invalid_credentials").inc()
            raise UnauthorizedError("wrong e-mail or password", code="invalid_credentials")
        if not await verify_password_async(password, user.password_hash):
            metrics.LOGINS.labels("invalid_credentials").inc()
            raise UnauthorizedError("wrong e-mail or password", code="invalid_credentials")
        # Only after the password: what state an account is in is told to its owner alone.
        try:
            require_active(user)
        except AppError as refused:
            metrics.LOGINS.labels(refused.code).inc()
            raise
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

    async def send_verification(self, user: User) -> None:
        """Store a fresh confirmation token and mail its link. Commits.

        A mail server that is down must not undo the registration: the failure is
        logged and the person can ask for the message again.
        """
        token = secrets.token_urlsafe(32)
        ttl = self._settings.email_verification_ttl_hours
        self._session.add(
            EmailVerification(
                user_id=user.id,
                token_hash=hash_refresh_token(token),
                expires_at=utcnow() + timedelta(hours=ttl),
            )
        )
        await self._session.commit()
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
                EmailVerification.user_id == user.id
            )
        )
        wait = timedelta(seconds=self._settings.email_resend_seconds)
        if latest is not None and utcnow() - latest < wait:
            return
        await self.send_verification(user)

    async def verification(self, token: str) -> User:
        """The account a link was mailed to, while the link still works. Changes nothing."""
        user: User | None = await self._session.scalar(
            select(User)
            .join(EmailVerification, EmailVerification.user_id == User.id)
            .where(
                EmailVerification.token_hash == hash_refresh_token(token),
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

    async def require_confirmation_again(self, user: User) -> None:
        """Close the account until its address is confirmed anew, and mail the link."""
        user.email_verified_at = None
        await self.delete_sessions(user.id)
        await self.send_verification(user)

    # -------------------------------------------------------------------------- roles

    def assign_role(self, user: User, role: str) -> None:
        """Give the account this role in place of the one it has. Does not commit."""
        if role not in ROLES:
            raise ValueError(f"unknown role: {role!r}")
        user.role = role
        # Permissions are an admin's; root holds them all without rows of its own.
        if role != ROLE_ADMIN:
            user.permission_rows = []

    async def become_teacher(self, user: User) -> User:
        """What choosing "teacher" at registration does, for a student who chose otherwise."""
        if user.role == ROLE_TEACHER:
            return user
        if user.role != ROLE_STUDENT:
            # An admin who became a teacher would stop being an admin: that is root's call.
            raise ConflictError("only a student can become a teacher", code="not_a_student")
        self.assign_role(user, ROLE_TEACHER)
        await self._session.commit()
        return user

    async def set_role_by_email(self, email: str, role: str) -> User:
        """For operators with access to the server (scripts/roles.py)."""
        if role not in ASSIGNABLE_ROLES:
            raise ValueError(f"the role {role!r} cannot be given or taken")
        user = await self.require_by_email(email)
        if user.role == ROLE_ROOT:
            raise ValueError("the root account keeps its role")
        self.assign_role(user, role)
        await self._session.commit()
        return user

    async def set_role(self, user_id: uuid.UUID, role: str) -> User:
        """Root's decision about another account. The root account itself is never changed."""
        if role not in ASSIGNABLE_ROLES:
            raise ForbiddenError("this role cannot be given", code="role_not_assignable")
        user = await self._managed(user_id)
        self.assign_role(user, role)
        await self._session.commit()
        return user

    async def set_permissions(
        self, user_id: uuid.UUID, permissions: Iterable[str], granted_by: uuid.UUID
    ) -> User:
        """Replace the attributes of an admin."""
        user = await self._managed(user_id)
        if user.role != ROLE_ADMIN:
            raise ConflictError("only an admin can hold permissions", code="not_an_admin")
        wanted = set(permissions) & set(PERMISSIONS)
        kept = [row for row in user.permission_rows if row.permission in wanted]
        held = {row.permission for row in kept}
        user.permission_rows = kept + [
            AdminPermission(permission=permission, granted_by=granted_by)
            for permission in PERMISSIONS
            if permission in wanted - held
        ]
        await self._session.commit()
        return user

    async def _managed(self, user_id: uuid.UUID) -> User:
        user = await self._session.get(User, user_id)
        if user is None:
            raise NotFoundError("no such account", code="user_not_found")
        if user.role == ROLE_ROOT:
            raise ForbiddenError("the root account cannot be changed", code="root_immutable")
        return user

    async def list_accounts(
        self, *, query: str | None, role: str | None, cursor: str | None, limit: int
    ) -> tuple[list[User], str | None]:
        """Accounts ordered by e-mail; `cursor` is the last e-mail of the previous page."""
        statement = select(User).order_by(User.email).limit(limit + 1)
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
            await self.delete_sessions(user.id)
        await self._session.commit()

    # ----------------------------------------------------------------- refresh tokens

    async def issue_refresh_token(self, user_id: uuid.UUID) -> str:
        token = new_refresh_token()
        self._session.add(
            RefreshToken(
                user_id=user_id,
                token_hash=hash_refresh_token(token),
                expires_at=utcnow() + timedelta(days=self._settings.refresh_token_ttl_days),
            )
        )
        await self._session.commit()
        return token

    async def rotate_refresh_token(self, token: str) -> tuple[User, str]:
        """Exchange a refresh token for a new one. Each token works exactly once.

        The update is atomic, so two replicas racing on the same token cannot both
        succeed. A token presented again long after it was used means it leaked or
        was replayed: every session of that user is revoked. Within the grace period
        it is just two browser tabs refreshing at once; the loser retries with the
        cookie the winner received.
        """
        token_hash = hash_refresh_token(token)
        now = utcnow()
        user_id = await self._session.scalar(
            update(RefreshToken)
            .where(
                RefreshToken.token_hash == token_hash,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > now,
            )
            .values(revoked_at=now)
            .returning(RefreshToken.user_id)
        )
        if user_id is None:
            used = await self._session.scalar(
                select(RefreshToken).where(
                    RefreshToken.token_hash == token_hash, RefreshToken.revoked_at.is_not(None)
                )
            )
            replayed = (
                used is not None
                and used.revoked_at is not None
                and now - used.revoked_at > _REUSE_GRACE
            )
            if used is not None and replayed:
                await self._revoke_all(used.user_id)
            await self._session.commit()
            raise UnauthorizedError("session expired, sign in again", code="invalid_refresh_token")
        user = await self.get_user(user_id)
        return user, await self.issue_refresh_token(user_id)

    async def revoke_refresh_token(self, token: str) -> None:
        await self._session.execute(
            update(RefreshToken)
            .where(
                RefreshToken.token_hash == hash_refresh_token(token),
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=utcnow())
        )
        await self._session.commit()

    async def delete_sessions(self, user_id: uuid.UUID) -> None:
        """End every session of the account: no refresh token of it survives. Does not commit."""
        await self._session.execute(delete(RefreshToken).where(RefreshToken.user_id == user_id))

    async def _revoke_all(self, user_id: uuid.UUID) -> None:
        await self._session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=utcnow())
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
