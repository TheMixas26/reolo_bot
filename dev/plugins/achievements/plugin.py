from .handlers import register_handlers
from .jobs import on_post_approved
from core.manifest import PluginManifest, register_manifest
from core.events import EventType

MANIFEST = register_manifest(PluginManifest(
        name="achievments",
        persona="Варя",
        summary="Система достижений (WIP)",
        tags=("fun", "stats",),
        touches=(
            "дёргает датабазу",
            "следит за статистикой, чтобы выдавать ачивки",
            "умеет писать в ЛС, если у вас новое достижение"
            # smth else...
        ),
        permission="public",
        monopoly=False,
    ))

class AchievementsPlugin:
    # TODO: засунуть это куда-нибудь, оно не используется сейчас
    manifest = MANIFEST

    @staticmethod
    def register_handlers(context):
        context.include_router("predlojka", register_handlers(context))

    @staticmethod
    def setup(context):
        context.ensure_bot("predlojka", display_name="ПРЕДЛОЖКА")
        logger = context.logger_factory("achievements", persona="Варя")
        logger.say("За ачивками слежу!")
        context.events.subscribe(
            EventType.POST_APPROVED,
            lambda event: on_post_approved(context, event),
        )
        AchievementsPlugin.register_handlers(context)
