"""События взаимодействия пользователей с ботом (логирование для лидогенерации и аналитики)."""
from typing import Any, Dict, Optional

from db.pool import get_pool


async def log_interaction(
    user_id: int,
    interaction_type: str,
    content_id: Optional[int] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    """Записывает событие взаимодействия в таблицу interactions."""
    pool = get_pool()
    await pool.execute(
        """
        INSERT INTO interactions (user_id, interaction_type, content_id, metadata)
        VALUES ($1, $2, $3, $4)
        """,
        user_id,
        interaction_type,
        content_id,
        metadata,
    )
