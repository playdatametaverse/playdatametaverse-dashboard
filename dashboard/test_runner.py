from django.test.runner import DiscoverRunner
from django.db import connections

class SharedContractRunner(DiscoverRunner):
    def setup_databases(self,**kwargs):
        result=super().setup_databases(**kwargs)
        from .models import GameUser,ClassGroup,GameProfile,GameEvent,GameProgress
        connection=connections['game']
        with connection.schema_editor() as editor:
            for model in [GameUser,ClassGroup,GameProfile,GameEvent,GameProgress]:
                if model._meta.db_table not in connection.introspection.table_names():editor.create_model(model)
        return result
