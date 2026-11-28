from .handlers import register_handlers
from core.manifest import PluginManifest, register_manifest

MANIFEST = register_manifest(PluginManifest(
        name="PassportPlugin",
        persona="Контролёр",
        summary="Плагин, создающий вам имперский пасспорт",
        tags=("fun", "stats",),
        touches=(
            "Работает с pillow",
            # smth else...
        ),
        permission="public",
        monopoly=False,
    ))

class PassportPlugin:
    # TODO: засунуть это куда-нибудь, оно не используется сейчас
    manifest=MANIFEST
    
    @staticmethod
    def register_handlers(context):
        context.include_router("predlojka", register_handlers(context))

    @staticmethod
    def setup(context):
        context.ensure_bot("predlojka", display_name="ПРЕДЛОЖКА")
        logger = context.logger_factory("passport", persona="Контролёрша")
        logger.say("Шаблон плагина активирован")
        PassportPlugin.register_handlers(context)
