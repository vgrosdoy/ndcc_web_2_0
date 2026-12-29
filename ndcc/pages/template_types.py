from nicegui import ui

from .. import services
from .common import confirm_dialog, frame, scope_of, secured


@ui.page("/template-types")
@secured(admin_only=True)
def template_types_page(user):
    scope = scope_of(user)
    with frame(user, "Types de templates"):
        @ui.refreshable
        def table():
            rows = services.list_templates(scope)
            if not rows:
                ui.label("Aucun type de template. Créez-en un pour commencer.").classes("text-gray-500")
                return
            columns = []
            if user.is_admin:
                columns.append({"name": "company", "label": "Entreprise", "field": "company", "align": "left"})
            columns += [
                {"name": "name", "label": "Type", "field": "name", "align": "left"},
                {"name": "templates", "label": "Templates", "field": "templates", "align": "left"},
                {"name": "actions", "label": "", "field": "actions"},
            ]
            t = ui.table(columns=columns, rows=services.list_types(scope), row_key="id").classes("w-full")
            t.add_slot("body-cell-actions",
                '<q-td :props="props">'
                "<q-btn flat dense icon=\"edit\" @click=\"$parent.$emit('edit', props.row)\" />"
                "<q-btn flat dense icon=\"delete\" @click=\"$parent.$emit('remove', props.row)\" />"
                "</q-td>")
            t.on("edit", lambda e: open_dialog(e.args))
            t.on("remove", lambda e: remove(e.args))

        def remove(row):
            def do():
                try:
                    services.delete_type(row["id"], scope)
                except ValueError as exc:
                    ui.notify(str(exc), type="negative")
                    return
                table.refresh()

            confirm_dialog(f"Supprimer le type « {row['name']} » ?", do)

        def open_dialog(row=None):
            with ui.dialog() as dialog, ui.card().classes("w-96"):
                company = None
                if user.is_admin and not row:
                    companies = {c["id"]: c["name"] for c in services.list_companies()}
                    company = ui.select(companies, label="Entreprise *").classes("w-full")
                name = ui.input("Nom *", value=row["name"] if row else "").classes("w-full")

                def save():
                    company_id = company.value if company else scope
                    try:
                        services.save_type(row["id"] if row else None, company_id, name.value)
                    except ValueError as exc:
                        ui.notify(str(exc), type="negative")
                        return
                    dialog.close()
                    table.refresh()

                ui.button("Enregistrer", on_click=save)
                ui.button("Annuler", on_click=dialog.close).props("flat")
            dialog.open()

        ui.button("Ajouter un type", icon="add", on_click=lambda: open_dialog())
        table()