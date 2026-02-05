"""
ModaMaker
Main entry point for dual-bot architecture.

This module initializes and runs both the user-facing bot and the admin bot
concurrently using asyncio.

Author: Sajjad Mazaherizaveh
License: Proprietary
"""

import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from app.config import BOT_TOKEN, DB_PATH, ADMIN_BOT_TOKEN
from app.db import ensure_schema
from app.handlers import (
    start,
    story,
    admin,
    profile,
    billing,
    admin_discount,
    discount_user,
    box_style,
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def main():
    """
    Main application entry point.

    Initializes database schema and starts both bots:
    - User Bot: Handles story generation, purchases, profiles
    - Admin Bot: Handles user management, payments, broadcasting
    """
    # Ensure database schema is up to date
    logger.info("Initializing database: %s", DB_PATH)
    ensure_schema()

    # Initialize user-facing bot
    bot = Bot(BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())

    # Register user-facing handlers
    dp.include_router(start.router)
    dp.include_router(profile.router)
    dp.include_router(billing.router)
    dp.include_router(discount_user.router)
    dp.include_router(box_style.router)
    dp.include_router(story.router)  # Must be last (catches photos)

    tasks = [asyncio.create_task(dp.start_polling(bot))]
    logger.info("User bot started")

    # Initialize admin bot (if configured)
    if ADMIN_BOT_TOKEN:
        admin_bot = Bot(ADMIN_BOT_TOKEN)
        admin_dp = Dispatcher(storage=MemoryStorage())
        admin_dp.include_router(admin.router)
        admin_dp.include_router(admin_discount.router)
        tasks.append(asyncio.create_task(admin_dp.start_polling(admin_bot)))
        logger.info("Admin bot started")
    else:
        logger.warning("ADMIN_BOT_TOKEN not configured, admin bot disabled")

    # Run both bots concurrently
    await asyncio.gather(*tasks)


if __name__ == "__main__":
    asyncio.run(main())
