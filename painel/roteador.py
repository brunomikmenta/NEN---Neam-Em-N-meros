class RoteadorNen:
    """Garante que migrações só rodem no esquema `nen` (apelido "default").

    O apelido "neam" é usado apenas por consultas SQL de leitura (painel/consultas.py).
    """

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        return db == "default"
