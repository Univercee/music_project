"""Managing other accounts: what root, and whoever holds `accounts.manage`, may do.

They create accounts (the owner chooses the password through a mailed link), change
their role and permissions, switch them off and on, make their owner choose a new
password, and remove the accounts of admins and developers. Each of these:

- is confirmed by the one asking with their password, and the code of their second
  factor if they have one (`AuthService.confirm_actor`): a stolen session alone does
  not do it;
- is written to the journal in the same transaction (auth/audit.py), copied to the
  team's chat, and told to the owner of the account by mail;
- never touches root, the one asking, or (unless root asks) another manager; only root
  gives `accounts.manage`.

The same can be done from the server (`scripts.roles`), which is what to use when
nobody can sign in. Why this is allowed through the application at all, and what
protects it: docs/access-control.md, "Управление учётными записями".
"""

from __future__ import annotations

import logging
import uuid
from types import SimpleNamespace

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import audit, guests
from app.auth.models import UNUSABLE_PASSWORD, User
from app.auth.permissions import MANAGE_ACCOUNTS, ROOT_GIVES
from app.auth.service import ASSIGNABLE_ROLES, AuthService
from app.core import metrics
from app.core.authz import ROLE_ADMIN, ROLE_DEVELOPER, ROLE_ROOT
from app.core.db import utcnow
from app.core.errors import ConflictError, ForbiddenError, NotFoundError, UnprocessableError
from app.core.notify import Notifier, NotifyError

logger = logging.getLogger(__name__)

# Whose accounts may be removed: those that own nothing of the product. A teacher's
# courses and a student's history are not thrown away with a click: switch them off.
REMOVABLE_ROLES = (ROLE_ADMIN, ROLE_DEVELOPER)


class AccountManager:
    def __init__(
        self,
        session: AsyncSession,
        auth: AuthService,
        notifier: Notifier,
        actor: User,
        ip: str | None = None,
    ) -> None:
        self._session = session
        self._auth = auth
        self._notifier = notifier
        self._actor = actor
        self._ip = ip

    # ------------------------------------------------------------------ the rules

    async def confirm(self, password: str | None, code: str | None) -> None:
        await self._auth.confirm_actor(self._actor, password, code)

    async def _target(self, user_id: uuid.UUID) -> User:
        user = await self._session.get(User, user_id)
        if user is None or guests.is_guest(user):
            raise NotFoundError("no such account", code="user_not_found")
        if user.role == ROLE_ROOT:
            raise ForbiddenError("the root account cannot be changed", code="root_immutable")
        if user.id == self._actor.id:
            raise ForbiddenError(
                "an account is not managed by itself: ask root", code="not_yourself"
            )
        if self._actor.role != ROLE_ROOT and MANAGE_ACCOUNTS in user.permission_set:
            raise ForbiddenError(
                "only root manages the accounts of other managers", code="root_required"
            )
        return user

    async def _done(self, action: str, target: object, **details: object) -> None:
        """Write the entry with the change, then copy it to the chat."""
        event = audit.record(
            self._session,
            action,
            actor=self._actor,
            target=target,
            details=dict(details),
            ip=self._ip,
        )
        await self._session.commit()
        metrics.ACCOUNT_CHANGES.labels(action).inc()
        try:
            await self._notifier.send(f"Учётные записи — {audit.describe(event)}")
        except NotifyError:
            logger.warning("the journal entry %s did not reach the chat", event.id)

    # ----------------------------------------------------------------- the actions

    async def create(self, email: str, display_name: str, role: str, locale: str) -> User:
        if role not in ASSIGNABLE_ROLES:
            raise UnprocessableError(
                f"the role {role!r} cannot be given", code="role_not_assignable"
            )
        email = email.lower()
        if await self._auth.find_by_email(email) is not None:
            raise ConflictError("an account with this e-mail exists", code="email_taken")
        user = User(
            email=email,
            password_hash=UNUSABLE_PASSWORD,
            display_name=display_name.strip(),
            locale=locale,
            email_verified_at=None,
        )
        self._auth.assign_role(user, role)
        self._session.add(user)
        try:
            await self._session.flush()
        except IntegrityError:
            await self._session.rollback()
            raise ConflictError("an account with this e-mail exists", code="email_taken") from None
        await self._done(audit.ACCOUNT_CREATED, user, role=role)
        # The link of a registration: the owner chooses the password and the handle.
        await self._auth.send_verification(user)
        return user

    async def set_role(self, user_id: uuid.UUID, role: str) -> User:
        if role not in ASSIGNABLE_ROLES:
            raise UnprocessableError(
                f"the role {role!r} cannot be given", code="role_not_assignable"
            )
        user = await self._target(user_id)
        previous = user.role
        if previous == role:
            return user
        await self._auth.change_role(user, role)
        await self._done(audit.ROLE_CHANGED, user, before=previous, after=role)
        await self._auth.tell_owner(user, "role_changed")
        return user

    async def set_permissions(self, user_id: uuid.UUID, permissions: list[str]) -> User:
        user = await self._target(user_id)
        if self._actor.role != ROLE_ROOT and set(permissions) & ROOT_GIVES:
            raise ForbiddenError(
                f"only root gives {', '.join(sorted(ROOT_GIVES))}", code="root_required"
            )
        given, taken = self._auth.set_permissions_of(user, permissions, self._actor.id)
        if not given and not taken:
            return user
        await self._done(audit.PERMISSIONS_CHANGED, user, given=sorted(given), taken=sorted(taken))
        await self._auth.tell_owner(user, "permissions_changed")
        return user

    async def set_disabled(self, user_id: uuid.UUID, disabled: bool) -> User:
        user = await self._target(user_id)
        if (user.disabled_at is not None) == disabled:
            return user
        user.disabled_at = utcnow() if disabled else None
        if disabled:
            await self._auth.sessions.delete_all(user.id)
        await self._done(audit.ACCOUNT_DISABLED if disabled else audit.ACCOUNT_ENABLED, user)
        return user

    async def force_new_password(self, user_id: uuid.UUID) -> User:
        user = await self._target(user_id)
        if user.email_verified_at is None:
            raise ConflictError(
                "the account has not chosen a password yet: its link is still in its mailbox",
                code="not_confirmed",
            )
        user.password_hash = UNUSABLE_PASSWORD
        await self._auth.sessions.delete_all(user.id)
        await self._done(audit.PASSWORD_RESET, user)
        await self._auth.send_reset(user, by_manager=True)
        return user

    async def delete(self, user_id: uuid.UUID) -> None:
        user = await self._target(user_id)
        if user.role not in REMOVABLE_ROLES:
            raise ConflictError(
                "only the accounts of admins and developers are removed; switch this one off",
                code="not_removable",
            )
        # The row goes: the entry keeps the address, and the id among the details.
        gone = SimpleNamespace(id=None, email=user.email)
        removed = str(user.id)
        await self._session.delete(user)
        try:
            await self._session.flush()
        except IntegrityError:
            await self._session.rollback()
            raise ConflictError(
                "the account still owns content: switch it off instead", code="owns_content"
            ) from None
        await self._done(audit.ACCOUNT_DELETED, gone, id=removed)
