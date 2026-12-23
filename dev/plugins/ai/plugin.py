from .handlers import register_handlers
from core.manifest import PluginManifest, register_manifest
from .handlers import process_ai_request

MANIFEST = register_manifest(PluginManifest(
        name="AI Plugin",
        persona="Борман",
        summary="Генерация ИИ ответов",
        tags=("moderation", "admin",),
        touches=(
            "дополнительный хендлер предложки",
            "свои теги (#ai)",
            # smth else...
        ),
        permission="public",
        monopoly=False,
    ))

class AIPlugin:
    # TODO: засунуть это куда-нибудь, оно не используется сейчас
    manifest=MANIFEST
    @staticmethod
    def register_handlers(context):
        register_handlers(context)

    @staticmethod
    def register_jobs(context):
        pass

    @staticmethod
    def setup(context):
        context.events.register_event(
            "ai.requested",
            owner="ai",
            description="Пользователь запросил ответ AI.",
        )
        context.ensure_bot("predlojka", display_name="ПРЕДЛОЖКА")
        logger = context.logger_factory("ai", persona="Борман")
        logger.say("Доброе, выступаю на смену!")
        context.events.subscribe(
            "ai.requested",
            lambda event: process_ai_request(context, event),
        )
        AIPlugin.register_jobs(context)
        AIPlugin.register_handlers(context)
