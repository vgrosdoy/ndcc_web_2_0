from nicegui import ui

from .common import confirm_dialog, frame, scope_of, secured
from .. import services, template_export

ACTIONS_SLOT = (
    '<q-td :props="props">'
    '<q-btn flat dense icon="visibility">'
    '<q-tooltip max-width="600px">'
    '<div style="white-space: pre-wrap; font-family: monospace; font-size: 13px">'
    r'{{ (props.row.content || "(vide)").replace(/\\n/g, "\n") }}'
    '</div></q-tooltip></q-btn>'
    "<q-btn flat dense icon=\"description\" title=\"Générer le fichier\" "
    "@click=\"$parent.$emit('generate', props.row)\" />"
    "<q-btn flat dense icon=\"edit\" @click=\"$parent.$emit('edit', props.row)\" />"
    "<q-btn flat dense color=\"negative\" icon=\"delete\" "
    "@click=\"$parent.$emit('remove', props.row)\" />"
    "</q-td>"
)

@ui.page("/templates")
@secured()
def templates_page(user):
    scope = scope_of(user)
    with frame(user, "Templates"):

        @ui.refreshable
        def table():
            rows = services.list_templates(scope)
            if not rows:
                ui.label("Aucun template.").classes("text-gray-500")
                return
            fields = [("name", "Nom"), ("function", "Fonction"), ("type_name", "Type"),
                      ("cotation", "Cotation"), ("description", "Description"), ("actions", "")]
            if user.is_admin:
                fields.insert(0, ("company", "Entreprise"))
            columns = [{"name": k, "label": v, "field": k, "align": "left"} for k, v in fields]
            t = ui.table(columns=columns, rows=rows, row_key="id").classes("w-full")
            t.add_slot("body-cell-actions", ACTIONS_SLOT)
            t.on("generate", lambda e: generate(e.args["id"]))
            t.on("edit", lambda e: open_dialog(e.args))
            t.on("remove", lambda e: remove(e.args))

        def remove(row: dict):
            def do():
                services.delete_template(row["id"], scope)
                table.refresh()

            confirm_dialog(f"Supprimer le template « {row['name']} » ?", do)

        def generate(template_id: int | None = None):
            written, errors = template_export.export_templates(scope, template_id)
            for message in errors:
                ui.notify(message, type="negative")
            if written:
                ui.notify(f"{len(written)} fichier(s) généré(s).", type="positive")
            elif not errors:
                ui.notify("Aucun template à générer.", type="warning")


        def open_dialog(row: dict | None = None):
            editing = row is not None

            def val(key, default=""):
                return row[key] if editing else default

            with ui.dialog() as dialog, ui.card().classes("w-96"):
                ui.label("Modifier le template" if editing else "Nouveau template").classes("text-lg")
                company_sel = None
                if user.is_admin and not editing:
                    companies = {c["id"]: c["name"] for c in services.list_companies()}
                    company_sel = ui.select(companies, label="Entreprise *").classes("w-full")

                name = ui.input("Nom *", value=val("name")).classes("w-full")
                function_sel = ui.select(
                    services.function_choices(row["company_id"]) if editing else {},
                    label="Fonction *", value=val("function_id", None),
                ).classes("w-full")
                type_sel = ui.select(
                    services.type_choices(row["company_id"]) if editing else {},
                    label="Type *", value=val("type_id", None),
                ).classes("w-full")
                cotation = ui.number("Cotation", value=val("cotation", 0), precision=0).classes("w-full")
                inputs = {
                    key: ui.input(label, value=val(key)).classes("w-full")
                    for key, label in (
                        ("first_line", "Première ligne"), ("last_line", "Dernière ligne"),
                        ("content", "Contenu"), ("criterion_1", "Critère 1"),
                        ("criterion_2", "Critère 2"), ("criterion_3", "Critère 3"),
                    )
                }
                desc = ui.textarea("Description", value=val("description")).classes("w-full")

                def refresh_lists(e=None):
                    cid = company_sel.value if user.is_admin else user.company_id
                    function_sel.set_options(services.function_choices(cid) if cid else {}, value=None)
                    type_sel.set_options(services.type_choices(cid) if cid else {}, value=None)

                if not editing:
                    if company_sel is not None:
                        company_sel.on_value_change(refresh_lists)
                    refresh_lists()

                def save():
                    fields = {key: field.value for key, field in inputs.items()}
                    fields["type"] = type_sel.value
                    fields["cotation"] = cotation.value
                    try:
                        if editing:
                            services.update_template(
                                row["id"], scope, function_sel.value, name.value, desc.value, fields)
                        else:
                            company_id = company_sel.value if user.is_admin else user.company_id
                            services.add_template(
                                company_id, function_sel.value, name.value, desc.value, fields)
                    except ValueError as exc:
                        ui.notify(str(exc), type="negative")
                        return
                    dialog.close()
                    table.refresh()

                ui.button("Enregistrer", on_click=save)
                ui.button("Annuler", on_click=dialog.close).props("flat")
            dialog.open()

        with ui.row():
            ui.button("Ajouter un template", icon="add", on_click=lambda: open_dialog())
            ui.button("Générer tous les templates", icon="description", on_click=lambda: generate())
        table()