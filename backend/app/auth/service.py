"""Account and session use cases."""

from __future__ import annotations

import logging
import secrets
import uuid
from collections.abc import Iterable
from datetime import timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.mail import verification_mail
from app.auth.models import (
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
)
from app.core.mail import Mailer, MailError
from app.core.security import (
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)

logger = logging.getLogger(__name__)

# Verified when the e-mail is unknown, so that response time does not reveal which
# addresses are registered.
_DUMMY_HASH = hash_password("timing-equaliser")
_MAX_SETTINGS_BYTES = 8_192
_REUSE_GRACE = timedelta(seconds=20)
# Roles that can be given and taken; `root` is created once, at start-up, and stays.
ASSIGNABLE_ROLES: tuple[str, ...] = (ROLE_STUDENT, ROLE_TEACHER, ROLE_ADMIN)


class AuthService:
    def __init__(self, session: AsyncSession, settings: Settings, mailer: Mailer) -> None:
        self._session = session
        self._settings = settings
        self._mailer = mailer

    # ------------------------------------------------------------------- accounts

    async def register(self, data: RegisterIn) -> User:
        """Create an account that cannot sign in yet, and mail it a confirmation link."""
        user = User(
            email=data.email.lower(),
            password_hash=hash_password(data.password),
            display_name=data.display_name.strip(),
            locale=data.locale,
            # Written explicitly: the column keeps a database default for the previous
            # release, whose accounts never had to be confirmed.
            email_verified_at=None,
        )
        self.assign_role(user, ROLE_TEACHER if data.role == ROLE_TEACHER else ROLE_STUDENT)
        self._session.add(user)
        try:
            await self._session.flush()
        except IntegrityError:
            await self._session.rollback()
            raise ConflictError("this e-mail is already registered", code="email_taken") from None
        metrics.REGISTRATIONS.labels(user.role).inc()
        await self.send_verification(user)
        return user

    async def authenticate(self, email: str, password: str) -> User:
        user = await self.find_by_email(email)
        if user is None or user.password_hash == UNUSABLE_PASSWORD:
            verify_password(password, _DUMMY_HASH)
            metrics.LOGINS.labels("invalid_credentials").inc()
            raise UnauthorizedError("wrong e-mail or password", code="invalid_credentials")
        if not verify_password(password, user.password_hash):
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
        )
        try:
            await self._mailer.send(mail)
        except MailError:
            logger.exception("confirmation mail to %s was not sent", user.email)

    async def resend_verification(self, email: str) -> None:
        """Mail the link again. Says nothing about whether the address is registered,
        and does nothing if a message went out a moment ago."""
        user = await self.find_by_email(email)
        if user is None or user.email_verified_at is not None:
            return
        if user.password_hash == UNUSABLE_PASSWORD:
            return
        latest = await self._session.scalar(
            select(func.max(EmailVerification.created_at)).where(
                EmailVerification.user_id == user.id
            )
        )
        wait = timedelta(seconds=self._settings.email_resend_seconds)
        if latest is not None and utcnow() - latest < wait:
            return
        await self.send_verification(user)

    async def verify_email(self, token: str) -> User:
        """Confirm the address the token was mailed to. A token works once."""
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
            raise AppError(
                "this confirmation link is invalid, already used or expired",
                code="invalid_verification_token",
            )
        user = await self._session.get(User, user_id)
        assert user is not None  # the token row references it
        user.email_verified_at = now
        # Links from earlier messages stop working too.
        await self._session.execute(
            update(EmailVerification)
            .where(EmailVerification.user_id == user_id, EmailVerification.used_at.is_(None))
            .values(used_at=now)
        )
        await self._session.commit()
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


def require_active(user: User) -> None:
    """Refuse an account that exists but may not act right now, saying why."""
    if user.disabled_at is not None:
        raise ForbiddenError("this account is switched off", code="account_disabled")
    if user.blocked_at is not None:
        raise ForbiddenError("this account is blocked", code="account_blocked")
    if user.email_verified_at is None:
        raise ForbiddenError("confirm your e-mail address first", code="email_not_verified")
