from .handlers import register_handlers

from core.permissions import init_permission_tables
from database.sqlite_db import init_db

class CorePlugin:
    @staticmethod
    def register_handlers(context):
        context.include_router("predlojka", register_handlers(context))

    @staticmethod
    def setup(context):
        context.ensure_bot("predlojka", display_name="ПРЕДЛОЖКА")
        CorePlugin.register_handlers(context)

    @staticmethod
    async def initialize(context):
        await init_db()
        await init_permission_tables()
