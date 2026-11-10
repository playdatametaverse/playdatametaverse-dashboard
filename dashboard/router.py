"""Only unmanaged game mirrors use PostgreSQL; manager data stays on SQLite."""
class GameRouter:
    def db_for_read(self,model,**hints):return 'game' if model._meta.app_label=='dashboard' else 'default'
    db_for_write=db_for_read
    def allow_relation(self,obj1,obj2,**hints):return self.db_for_read(type(obj1))==self.db_for_read(type(obj2))
    def allow_migrate(self,db,app_label,model_name=None,**hints):
        if app_label=='dashboard':return False
        return db=='default'
