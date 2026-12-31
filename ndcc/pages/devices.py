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


def vendor_options(company_id: int | None) -> dict[int, str]:
    return services.vendor_choices(company_id) if company_id else {}

def function_options(company_id: int | None) -> dict[int, str]:
    return services.function_choices(company_id) if company_id else {}

def site_options(company_id: int | None) -> dict[int, str]:
    return services.site_choices(company_id) if company_id else {}


@ui.page("/devices")
@secured()
def devices_page(user):
    scope = scope_of(user)
    print(f"Utilisateur : {user.username}, scope : {scope}")
    with frame(user, "Équipements Réseau"):

        @ui.refreshable
        def table():
            rows = services.list_devices(scope)
            if not rows:
                ui.label("Aucun équipement. Ajoutez-en un pour commencer.").classes("text-gray-500")
                return
            columns = []
            if user.is_admin:
                columns.append({"name": "company", "label": "Entreprise", "field": "company", "align": "left"})
            columns += [
                {"name": "hostname", "label": "Nom d'hôte", "field": "hostname", "align": "left"},
                {"name": "site_code", "label": "Site", "field": "site_code", "align": "center"},
                {"name": "vendor", "label": "Constructeur", "field": "vendor", "align": "left"},
                {"name": "function", "label": "Fonction", "field": "function", "align": "left"},
                {"name": "ip", "label": "Adresse IP", "field": "ip", "align": "left"},
                {"name": "description", "label": "Description", "field": "description", "align": "left"},
                {"name": "actions", "label": "", "field": "actions"},
            ]
            t = ui.table(columns=columns, rows=rows, row_key="id").classes("w-full")
            t.add_slot("body-cell-actions", ACTIONS_SLOT)
            t.on("edit", lambda e: open_dialog(e.args))
            t.on("remove", lambda e: remove(e.args))

        def remove(row: dict):
            def do():
                services.delete_device(row["id"], scope)
                table.refresh()

            confirm_dialog(f"Supprimer « {row['hostname']} » et toutes ses configurations ?", do)

        def open_dialog(row: dict | None = None):
            editing = row is not None
            with ui.dialog() as dialog, ui.card().classes("w-96"):
                ui.label("Modifier l'équipement" if editing else "Nouvel équipement").classes(
                    "text-lg font-semibold"
                )

                company_sel = None
                if editing:
                    if user.is_admin:
                        ui.label(f"Entreprise : {row['company']}").classes("text-gray-600")
                elif user.is_admin:
                    companies = {c["id"]: c["name"] for c in services.list_companies()}
                    company_sel = ui.select(companies, label="Entreprise *").classes("w-full")

                print("Contenu de row :", row)
                hostname = ui.input("Nom d'hôte *", value=row["hostname"] if editing else "").classes("w-full")
                ip = ui.input("Adresse IP", value=row["ip"] if editing else "").classes("w-full")
                site = ui.select(
                    site_options(row["company_id"]) if editing else {},
                    label="Site",
                    value=row["site_id"] if editing else None,
                ).classes("w-full").props("clearable")
                vendor = ui.select(
                    vendor_options(row["company_id"]) if editing else {},
                    label="Constructeur",
                    value=row["vendor_id"] if editing else None,
                ).classes("w-full").props("clearable")
                function = ui.select(
                    function_options(row["company_id"]) if editing else {},
                    label="Fonction",
                    value=row["function_id"] if editing else None,
                ).classes("w-full").props("clearable")
                desc = ui.input("Description", value=row["description"] if editing else "").classes("w-full")

                def refresh_options(e=None):
                    cid = company_sel.value if user.is_admin else user.company_id
                    site.set_options(site_options(cid), value=None)
                    vendor.set_options(vendor_options(cid), value=None)
                    function.set_options(function_options(cid), value=None)

                if not editing:
                    if company_sel is not None:
                        company_sel.on_value_change(refresh_options)
                    refresh_options()

                def save():
                    try:
                        if editing:
                            services.update_device(
                                row["id"], scope, hostname.value, ip.value,
                                vendor.value, function.value, desc.value, site.value
                            )
                        else:
                            company_id = company_sel.value if user.is_admin else user.company_id
                            services.add_device(
                                company_id, hostname.value, ip.value,
                                vendor.value, function.value, desc.value, site.value
                            )
                    except ValueError as exc:
                        ui.notify(str(exc), type="negative")
                        return
                    dialog.close()
                    table.refresh()
                    ui.notify("Équipement enregistré.", type="positive")

                with ui.row().classes("justify-end w-full"):
                    ui.button("Annuler", on_click=dialog.close).props("flat")
                    ui.button("Enregistrer", on_click=save)
            dialog.open()

        ui.button("Ajouter un équipement", icon="add", on_click=lambda: open_dialog())
        table()