from nicegui import ui

from .. import services
from .common import confirm_dialog, frame, scope_of, secured

ACTIONS_SLOT = (
    '<q-td :props="props">'
    "<q-btn flat dense icon=\"edit\" @click=\"$parent.$emit('rename', props.row)\" />"
    "<q-btn flat dense color=\"negative\" icon=\"delete\" "
    "@click=\"$parent.$emit('remove', props.row)\" />"
    "</q-td>"
)


@ui.page("/vendors")
@secured()
def vendors_page(user):
    scope = scope_of(user)
    with frame(user, "Constructeurs"):

        @ui.refreshable
        def table():
            rows = services.list_vendors(scope)
            if not rows:
                ui.label("Aucun constructeur. Ajoutez-en un pour le proposer dans les équipements.").classes(
                    "text-gray-500"
                )
                return
            columns = []
            if user.is_admin:
                columns.append({"name": "company", "label": "Entreprise", "field": "company", "align": "left"})
            columns += [
                {"name": "name", "label": "Constructeur", "field": "name", "align": "left"},
                {"name": "devices", "label": "Équipements", "field": "devices", "align": "right"},
                {"name": "actions", "label": "", "field": "actions"},
            ]
            t = ui.table(columns=columns, rows=rows, row_key="id").classes("w-full")
            t.add_slot("body-cell-actions", ACTIONS_SLOT)
            t.on("rename", lambda e: open_dialog(e.args))
            t.on("remove", lambda e: remove(e.args))

        def remove(row: dict):
            def do():
                try:
                    services.delete_vendor(row["id"], scope)
                except ValueError as exc:
                    ui.notify(str(exc), type="negative")
                    return
                table.refresh()
                ui.notify("Constructeur supprimé.")

            confirm_dialog(f"Supprimer le constructeur « {row['name']} » ?", do)

        def open_dialog(row: dict | None = None):
            with ui.dialog() as dialog, ui.card().classes("w-96"):
                ui.label("Renommer le constructeur" if row else "Nouveau constructeur").classes(
                    "text-lg font-semibold"
                )
                company_sel = None
                if user.is_admin and not row:
                    companies = {c["id"]: c["name"] for c in services.list_companies()}
                    company_sel = ui.select(companies, label="Entreprise *").classes("w-full")
                name = ui.input("Nom *", value=row["name"] if row else "").classes("w-full")

                def save():
                    try:
                        if row:
                            services.rename_vendor(row["id"], scope, name.value)
                        else:
                            company_id = company_sel.value if user.is_admin else user.company_id
                            services.add_vendor(company_id, name.value)
                    except ValueError as exc:
                        ui.notify(str(exc), type="negative")
                        return
                    dialog.close()
                    table.refresh()

                with ui.row().classes("justify-end w-full"):
                    ui.button("Annuler", on_click=dialog.close).props("flat")
                    ui.button("Enregistrer", on_click=save)
            dialog.open()

        ui.button("Ajouter un constructeur", icon="add", on_click=lambda: open_dialog())
        table()