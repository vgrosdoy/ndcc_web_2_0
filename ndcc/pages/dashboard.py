from nicegui import ui

from .. import services
from .common import frame, scope_of, secured

# ======================= Tableau de bord =======================
@ui.page("/")
@secured()
def dashboard_page(user):
    with frame(user, "Tableau de bord"):
        data = services.stats(scope_of(user))
        cards = [("Équipements", data["devices"]), ("Fichiers de configuration", data["configs"])]
        if user.is_admin:
            cards += [("Entreprises", data["companies"]), ("Utilisateurs", data["users"])]
        with ui.row().classes("gap-4"):
            for label, value in cards:
                with ui.card().classes("w-56 items-center"):
                    ui.label(str(value)).classes("text-4xl font-bold text-primary")
                    ui.label(label).classes("text-gray-600")


