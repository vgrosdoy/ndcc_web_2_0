from nicegui import ui

from .. import services
from ..config import MIN_PASSWORD_LENGTH
from .common import confirm_dialog, frame, secured

# ======================= Administration : entreprises =======================
@ui.page("/admin/companies")
@secured(admin_only=True)
def companies_page(user):
    with frame(user, "Entreprises"):

        @ui.refreshable
        def table():
            rows = services.list_companies()
            if not rows:
                ui.label("Aucune entreprise. Créez-en une pour pouvoir ajouter des utilisateurs.").classes(
                    "text-gray-500"
                )
                return
            columns = [
                {"name": "name", "label": "Nom", "field": "name", "align": "left"},
                {"name": "users", "label": "Utilisateurs", "field": "users", "align": "right"},
                {"name": "devices", "label": "Équipements", "field": "devices", "align": "right"},
                {"name": "created_at", "label": "Créée le", "field": "created_at", "align": "left"},
                {"name": "actions", "label": "", "field": "actions"},
            ]
            t = ui.table(columns=columns, rows=rows, row_key="id").classes("w-full")
            t.add_slot(
                "body-cell-actions",
                '<q-td :props="props">'
                "<q-btn flat dense icon=\"edit\" @click=\"$parent.$emit('rename', props.row)\" />"
                "<q-btn flat dense color=\"negative\" icon=\"delete\" "
                "@click=\"$parent.$emit('remove', props.row)\" />"
                "</q-td>",
            )
            t.on("rename", lambda e: open_dialog(e.args))
            t.on("remove", lambda e: remove(e.args))

        def remove(row: dict):
            def do():
                try:
                    services.delete_company(row["id"])
                except ValueError as exc:
                    ui.notify(str(exc), type="negative")
                    return
                table.refresh()
                ui.notify("Entreprise supprimée.")

            confirm_dialog(f"Supprimer l'entreprise « {row['name']} » ?", do)

        def open_dialog(row: dict | None = None):
            with ui.dialog() as dialog, ui.card().classes("w-96"):
                ui.label("Renommer l'entreprise" if row else "Nouvelle entreprise").classes(
                    "text-lg font-semibold"
                )
                name = ui.input("Nom *", value=row["name"] if row else "").classes("w-full")

                def save():
                    try:
                        if row:
                            services.rename_company(row["id"], name.value)
                        else:
                            for message in services.add_company(name.value):
                                ui.notify(message, type="warning")
                    except ValueError as exc:
                        ui.notify(str(exc), type="negative")
                        return
                    dialog.close()
                    table.refresh()

                with ui.row().classes("justify-end w-full"):
                    ui.button("Annuler", on_click=dialog.close).props("flat")
                    ui.button("Enregistrer", on_click=save)
            dialog.open()

        ui.button("Ajouter une entreprise", icon="add", on_click=lambda: open_dialog())
        table()


# ======================= Administration : utilisateurs =======================
@ui.page("/admin/users")
@secured(admin_only=True)
def users_page(user):
    with frame(user, "Utilisateurs"):

        @ui.refreshable
        def table():
            rows = services.list_users()
            columns = [
                {"name": "username", "label": "Identifiant", "field": "username", "align": "left"},
                {"name": "full_name", "label": "Nom", "field": "full_name", "align": "left"},
                {"name": "company", "label": "Entreprise", "field": "company", "align": "left"},
                {"name": "role", "label": "Rôle", "field": "role", "align": "left"},
                {"name": "active", "label": "Actif", "field": "active", "align": "left"},
                {"name": "actions", "label": "", "field": "actions"},
            ]
            t = ui.table(columns=columns, rows=rows, row_key="id").classes("w-full")
            t.add_slot(
                "body-cell-actions",
                '<q-td :props="props">'
                "<q-btn flat dense icon=\"toggle_on\" @click=\"$parent.$emit('toggle', props.row)\" />"
                "<q-btn flat dense icon=\"key\" @click=\"$parent.$emit('reset', props.row)\" />"
                "<q-btn flat dense color=\"negative\" icon=\"delete\" "
                "@click=\"$parent.$emit('remove', props.row)\" />"
                "</q-td>",
            )
            t.on("toggle", lambda e: toggle(e.args))
            t.on("reset", lambda e: reset_password(e.args))
            t.on("remove", lambda e: remove(e.args))

        def toggle(row: dict):
            try:
                services.set_user_active(row["id"], not row["is_active"], user.id)
            except ValueError as exc:
                ui.notify(str(exc), type="negative")
                return
            table.refresh()

        def remove(row: dict):
            def do():
                try:
                    services.delete_user(row["id"], user.id)
                except ValueError as exc:
                    ui.notify(str(exc), type="negative")
                    return
                table.refresh()
                ui.notify("Utilisateur supprimé.")

            confirm_dialog(f"Supprimer l'utilisateur « {row['username']} » ?", do)

        def reset_password(row: dict):
            with ui.dialog() as dialog, ui.card().classes("w-96"):
                ui.label(f"Nouveau mot de passe pour « {row['username']} »").classes("font-semibold")
                pwd = ui.input(
                    f"Mot de passe (min. {MIN_PASSWORD_LENGTH} caractères)",
                    password=True,
                    password_toggle_button=True,
                ).classes("w-full")

                def save():
                    try:
                        services.reset_user_password(row["id"], pwd.value)
                    except ValueError as exc:
                        ui.notify(str(exc), type="negative")
                        return
                    dialog.close()
                    ui.notify("Mot de passe réinitialisé.", type="positive")

                with ui.row().classes("justify-end w-full"):
                    ui.button("Annuler", on_click=dialog.close).props("flat")
                    ui.button("Enregistrer", on_click=save)
            dialog.open()

        def open_add_dialog():
            companies = {c["id"]: c["name"] for c in services.list_companies()}
            with ui.dialog() as dialog, ui.card().classes("w-96"):
                ui.label("Nouvel utilisateur").classes("text-lg font-semibold")
                username = ui.input("Identifiant *").classes("w-full")
                full_name = ui.input("Nom complet").classes("w-full")
                pwd = ui.input(
                    f"Mot de passe * (min. {MIN_PASSWORD_LENGTH} caractères)",
                    password=True,
                    password_toggle_button=True,
                ).classes("w-full")
                role = ui.select(
                    {"user": "Utilisateur", "admin": "Administrateur"}, label="Rôle", value="user"
                ).classes("w-full")
                company = ui.select(companies, label="Entreprise (obligatoire pour un utilisateur)").classes(
                    "w-full"
                )

                def save():
                    try:
                        services.add_user(
                            username.value, full_name.value, pwd.value, role.value, company.value
                        )
                    except ValueError as exc:
                        ui.notify(str(exc), type="negative")
                        return
                    dialog.close()
                    table.refresh()
                    ui.notify("Utilisateur créé.", type="positive")

                with ui.row().classes("justify-end w-full"):
                    ui.button("Annuler", on_click=dialog.close).props("flat")
                    ui.button("Enregistrer", on_click=save)
            dialog.open()

        ui.button("Ajouter un utilisateur", icon="person_add", on_click=open_add_dialog)
        table()


