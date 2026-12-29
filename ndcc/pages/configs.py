from nicegui import ui

from .. import services
from ..config import MAX_CONFIG_SIZE
from .common import confirm_dialog, frame, scope_of, secured

# ======================= Configurations =======================
@ui.page("/configs")
@secured()
def configs_page(user):
    scope = scope_of(user)
    with frame(user, "Fichiers de configuration"):
        devices = services.list_devices(scope)
        options = {
            d["id"]: (f"{d['company']} / {d['hostname']}" if user.is_admin else d["hostname"])
            for d in devices
        }

        @ui.refreshable
        def table():
            rows = services.list_configs(scope)
            if not rows:
                ui.label("Aucune configuration importée.").classes("text-gray-500")
                return
            columns = []
            if user.is_admin:
                columns.append({"name": "company", "label": "Entreprise", "field": "company", "align": "left"})
            columns += [
                {"name": "hostname", "label": "Équipement", "field": "hostname", "align": "left"},
                {"name": "filename", "label": "Fichier", "field": "filename", "align": "left"},
                {"name": "size", "label": "Taille (octets)", "field": "size", "align": "right"},
                {"name": "uploaded_at", "label": "Importé le", "field": "uploaded_at", "align": "left"},
                {"name": "actions", "label": "", "field": "actions"},
            ]
            t = ui.table(columns=columns, rows=rows, row_key="id").classes("w-full")
            t.add_slot(
                "body-cell-actions",
                '<q-td :props="props">'
                "<q-btn flat dense icon=\"visibility\" @click=\"$parent.$emit('view', props.row)\" />"
                "<q-btn flat dense color=\"negative\" icon=\"delete\" "
                "@click=\"$parent.$emit('remove', props.row)\" />"
                "</q-td>",
            )
            t.on("view", lambda e: view_config(e.args["id"]))
            t.on("remove", lambda e: remove_config(e.args))

        def view_config(config_id: int):
            cfg = services.get_config(config_id, scope)
            if not cfg:
                ui.notify("Configuration introuvable.", type="warning")
                return
            with ui.dialog().props("maximized") as dialog, ui.card().classes("w-full"):
                ui.label(cfg["filename"]).classes("text-lg font-semibold")
                ui.code(cfg["content"]).classes("w-full")
                ui.button("Fermer", on_click=dialog.close)
            dialog.open()

        def remove_config(row: dict):
            def do():
                services.delete_config(row["id"], scope)
                table.refresh()
                ui.notify("Configuration supprimée.")

            confirm_dialog(f"Supprimer le fichier « {row['filename']} » ?", do)

        if not options:
            ui.label("Ajoutez d'abord un équipement dans l'onglet « Équipements ».").classes("text-orange-700")
        else:
            device_select = ui.select(options, label="Équipement concerné").classes("w-96")

            def handle_upload(e):
                if device_select.value is None:
                    ui.notify("Sélectionnez d'abord un équipement.", type="warning")
                    return
                try:
                    services.add_config(device_select.value, e.name, e.content.read(), scope)
                except ValueError as exc:
                    ui.notify(str(exc), type="warning")
                    return
                table.refresh()
                ui.notify(f"« {e.name} » importé.", type="positive")

            ui.upload(
                label="Déposer des fichiers de configuration",
                on_upload=handle_upload,
                on_rejected=lambda: ui.notify("Fichier refusé (taille max. 5 Mo).", type="negative"),
                auto_upload=True,
                multiple=True,
                max_file_size=MAX_CONFIG_SIZE,
            ).classes("w-full")

        table()


