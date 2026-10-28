from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, utcnow

# The table holds one row: the installation's settings.
THE_ROW = 1


class SeoSettingsRow(Base):
    """The settings of the page "SEO". Without a row, the defaults: indexed (where the
    environment allows it), no counter, no verification codes."""

    __tablename__ = "seo_settings"
    __table_args__ = (CheckConstraint(f"id = {THE_ROW}", name="one_row"),)

    id: Mapped[int] = mapped_column(primary_key=True, default=THE_ROW)
    indexing_enabled: Mapped[bool] = mapped_column(default=True)
    # The number of the Yandex Metrika counter; None: no counter.
    yandex_metrika_id: Mapped[int | None] = mapped_column(BigInteger, default=None)
    webvisor: Mapped[bool] = mapped_column(default=False)
    # The codes the search engines give to confirm the site is ours (a meta tag each).
    yandex_verification: Mapped[str | None] = mapped_column(String(128), default=None)
    google_verification: Mapped[str | None] = mapped_column(String(128), default=None)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
