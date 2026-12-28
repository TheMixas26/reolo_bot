from .adapter import VKAdapter, VKPostAdapter
from .service import register_services
from core.posting import Platform, PostTarget
from core.manifest import PluginManifest, register_manifest

MANIFEST = register_manifest(PluginManifest(
        name="VK",
        persona="Варя",
        summary="Работа с ВК",
        tags=("moderation",),
        touches=(
            "основной хендлер предложки",
            "пересылка постов",
            # smth else...
        ),
        permission="public",
        monopoly=False,
    ))

class VKPlugin:

    @staticmethod
    def setup(context):
        config = context.config.vk
        if not config.enabled:
            return

        client = VKAdapter(
            token=config.token,
            group_id=config.group_id,
            api_version=config.api_version,
        )
        context.post_publisher.register_adapter(
            Platform.VK,
            VKPostAdapter(client),
            default_target=PostTarget(
                platform=Platform.VK,
                destination_id=-abs(config.group_id),
                name="VK community wall",
            ),
        )
        register_services(context, client)
        logger = context.logger_factory("VK", persona="Варя")
        logger.say("Присоединяю ВКонтакте...")
        logger.say("VK-адаптер зарегистрирован.")
