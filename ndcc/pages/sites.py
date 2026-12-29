from nicegui import ui

from .. import services
from .common import confirm_dialog, frame, scope_of, secured

ACTIONS_SLOT = (
    '<q-td :props="props">'
    "<q-btn flat dense icon=\"edit\" @click=\"$parent.$emit('edit', props.row)\" />"
    "<q-btn flat dense color=\"negative\" icon=\"delete\" "
    "@click=\"$parent.$emit('remove', props.row)\" />"
    "</q-td>"
)


@ui.page("/sites")
@secured()
def sites_page(user):
    scope = scope_of(user)
    with frame(user, "Sites"):

        @ui.refreshable
        def table():
            rows = services.list_sites(scope)
            if not rows:
                ui.label("Aucun site. Ajoutez-en un pour commencer.").classes("text-gray-500")
                return
            columns = []
            if user.is_admin:
                columns.append({"name": "company", "label": "Entreprise", "field": "company", "align": "left"})
            columns += [
                {"name": "code", "label": "Code", "field": "code", "align": "left"},
                {"name": "name", "label": "Site", "field": "name", "align": "left"},
                {"name": "address", "label": "Adresse", "field": "address", "align": "left"},
                {"name": "postal_code", "label": "Code postal", "field": "postal_code", "align": "left"},
                {"name": "city", "label": "Ville", "field": "city", "align": "left"},
                {"name": "actions", "label": "", "field": "actions"},
            ]
            t = ui.table(columns=columns, rows=rows, row_key="id").classes("w-full")
            t.add_slot("body-cell-actions", ACTIONS_SLOT)
            t.on("edit", lambda e: open_dialog(e.args))
            t.on("remove", lambda e: remove(e.args))

        def remove(row: dict):
            def do():
                services.delete_site(row["id"], scope)
                table.refresh()
                ui.notify("Site supprimé.")

            confirm_dialog(f"Supprimer le site « {row['name']} » ?", do)

        def open_dialog(row: dict | None = None):
            editing = row is not None

            def val(key):
                return row[key] if editing else ""

            with ui.dialog() as dialog, ui.card().classes("w-96"):
                ui.label("Modifier le site" if editing else "Nouveau site").classes("text-lg font-semibold")
                company_sel = None
                if editing:
                    if user.is_admin:
                        ui.label(f"Entreprise : {row['company']}").classes("text-gray-600")
                elif user.is_admin:
                    companies = {c["id"]: c["name"] for c in services.list_companies()}
                    company_sel = ui.select(companies, label="Entreprise *").classes("w-full")
                code = ui.input("Code *", value=val("code")).classes("w-full").props("maxlength=10")
                name = ui.input("Nom *", value=val("name")).classes("w-full").props("maxlength=100")
                address = ui.input("Adresse *", value=val("address")).classes("w-full").props("maxlength=255")
                postal_code = ui.input("Code postal *", value=val("postal_code")).classes("w-full").props(
                    "maxlength=10"
                )
                city = ui.input("Ville *", value=val("city")).classes("w-full").props("maxlength=100")

                def save():
                    try:
                        if editing:
                            services.update_site(
                                row["id"], scope, code.value, name.value,
                                address.value, postal_code.value, city.value,
                            )
                        else:
                            company_id = company_sel.value if user.is_admin else user.company_id
                            services.add_site(
                                company_id, code.value, name.value,
                                address.value, postal_code.value, city.value,
                            )
                    except ValueError as exc:
                        ui.notify(str(exc), type="negative")
                        return
                    dialog.close()
                    table.refresh()
                    ui.notify("Site enregistré.", type="positive")

                with ui.row().classes("justify-end w-full"):
                    ui.button("Annuler", on_click=dialog.close).props("flat")
                    ui.button("Enregistrer", on_click=save)
            dialog.open()

        ui.button("Ajouter un site", icon="add", on_click=lambda: open_dialog())
        table()