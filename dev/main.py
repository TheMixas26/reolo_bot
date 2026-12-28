"""Точка входа в бота, запускайте именно этот файл."""

from __future__ import annotations

import argparse
import asyncio
import logging
import signal
import subprocess
import sys

import config as cfg
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from core.context import AppContext, TEXT
from plugins.core_plugin import CorePlugin
from plugins.core_plugin.dialogue_loader import load_texts
from plugins.core_plugin.stats import log_event

from plugins import *

from plugins.ai import AIService

# from plugins.vk import VKPlugin


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler("bot_errors.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)

logger = logging.getLogger(__name__)

enabled_plugins = [
    PredlojkaPlugin,
    BirthdaysPlugin,
    WeatherPlugin,
    AIPlugin,
    VKPlugin,
    AdminUtilsPlugin,
    BankPlugin,
    AchievementsPlugin,
    CalendarPlugin,
    CardGamePlugin,
    # SponsorshipPlugin,
    MafiaPlugin,
    # PassportPlugin,
]
active_plugins = list(enabled_plugins)

DEBUG_MODE = False
HIBERNATION = False
scheduler = None
context = None
kochegar = None
varya = None


def _initialize_application() -> None:
    global DEBUG_MODE, HIBERNATION, scheduler, context, kochegar, varya, active_plugins

    config = cfg.load_config()
    DEBUG_MODE = config.app.debug_mode
    HIBERNATION = config.app.hibernation
    logger.setLevel(logging.DEBUG if DEBUG_MODE else logging.INFO)

    ai_service = AIService(
        catalog_id=config.ai.catalog_id,
        secret_key=config.ai.secret_key,
        logger=logger.getChild("ai"),
    )
    scheduler = AsyncIOScheduler()
    context = AppContext(
        scheduler=scheduler,
        logger=logger,
        config=config,
        admin_id=config.ids.admin,
        chat_mishas_den=config.ids.chat_mishas_den,
        channel=config.ids.channel,
        debug_status=DEBUG_MODE,
        hybernation_status=HIBERNATION,
        ai_service=ai_service,
        telegram_admin_target=config.ids.admin,
    )

    active_plugins = list(enabled_plugins)

    kochegar = context.logger_factory("core", persona="Кочегар")
    varya = context.logger_factory("predlojka", persona="Варя")
    load_texts(active_plugins)
    CorePlugin.setup(context)
    for plugin in active_plugins:
        plugin.setup(context)


async def run_pre_launch_tests():
    kochegar.say("Проверяю систему перед запуском.")

    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "pytest",
        "-q",
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )

    try:
        stdout, _ = await proc.communicate()
    except asyncio.CancelledError:
        try:
            proc.terminate()
        except Exception:
            pass
        raise

    exit_code = proc.returncode
    if stdout:
        try:
            kochegar.say(stdout.decode(errors="ignore"))
        except Exception:
            pass

    if exit_code == 0:
        kochegar.say("Тесты прошли, запускаю polling.")
        return True

    kochegar.say("Тесты не прошли, боты не будут запущены.", "error")
    return False


async def initialize_plugins() -> None:
    """Инициализирует схемы БД и сиды плагинов после старта event loop."""
    for plugin in (CorePlugin, *active_plugins):
        initializer = getattr(plugin, "initialize", None)
        if initializer is None:
            continue
        await initializer(context)


async def run(
    skip_tests: bool = False,
    notify_admin: bool = False,
    all_texts: bool = False,
) -> None:
    _initialize_application()

    with open("bot_errors.log", "w", encoding="utf-8") as file:
        file.write("=== Новая сессия ===\n")
        file.write("КОЧЕГАР ЗАСТУПИЛ НА СМЕНУ\n\n")

    kochegar.say("Система стартует.")
    log_event("system_bootstrap", bot="system", metadata={"debug_mode": DEBUG_MODE})

    if skip_tests:
        kochegar.say("Сверху приказ деплоить без тестов.")
        kochegar.say("Стартуем без проверки безопасности!")
        logger.info("⚠️ Запуск с пропуском тестов")
    else:
        if not await run_pre_launch_tests():
            raise SystemExit(1)

    if all_texts:
        kochegar.say("Хочу увидеть пьесу целиком!")
        logger.info("📋 Создание all_texts.json...")
        from plugins.core_plugin.dialogue_loader import see_drama_script
        see_drama_script()

    try:
        await initialize_plugins()
    except Exception as error:
        kochegar.say(f"Не удалось инициализировать базу данных: {error}", "error")
        raise

    scheduler.start()
    varya.say("Я на месте. (•̀ᴗ•́)و")

    try:
        await context.start()
        if notify_admin:
            await context.predlojka_bot.send_message(context.admin, TEXT("successfully_started"))
    finally:
        scheduler.shutdown(wait=False)
        await context.close()


async def _run_until_stopped(
    args: argparse.Namespace,
    stop_event: asyncio.Event,
) -> None:
    run_task = asyncio.create_task(
        run(
            skip_tests=args.skip_tests,
            notify_admin=args.notify_admin,
            all_texts=args.all_texts,
        )
    )
    stop_task = asyncio.create_task(stop_event.wait())

    done, _ = await asyncio.wait(
        (run_task, stop_task),
        return_when=asyncio.FIRST_COMPLETED,
    )

    if stop_task in done:
        run_task.cancel()
        try:
            await run_task
        except asyncio.CancelledError:
            pass
    else:
        stop_task.cancel()
        await asyncio.gather(stop_task, return_exceptions=True)
        await run_task


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Запуск бота")
    parser.add_argument("--skip-tests", action="store_true", help="Пропустить предварительные тесты")
    parser.add_argument("--all-texts", action="store_true", help="Создать единный файл со всеми текстами")
    parser.add_argument("--notify-admin", action="store_true", help="Оповестить админа об успешном запуске")
    args = parser.parse_args()
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    stop_event = asyncio.Event()

    def _on_signal() -> None:
        if kochegar is not None:
            kochegar.say("Остановка по сигналу.")
        logger.info("Остановка всех ботов.")
        stop_event.set()

    for _sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(_sig, _on_signal)
        except NotImplementedError:
            pass

    try:
        loop.run_until_complete(_run_until_stopped(args, stop_event))
    finally:
        for _sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.remove_signal_handler(_sig)
            except (NotImplementedError, RuntimeError):
                pass
        asyncio.set_event_loop(None)
        loop.close()
