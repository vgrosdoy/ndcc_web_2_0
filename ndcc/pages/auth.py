from nicegui import app, ui
from starlette.responses import RedirectResponse

from .. import services, audit
from .common import APP_CODE, APP_NAME, current_user
import logging

# ======================= Connexion =======================
@ui.page("/login")
def login_page():
    if current_user():
        return RedirectResponse("/")
    ui.colors(primary="#1e3a5f")
    with ui.column().classes("absolute-center items-center gap-2"):
        ui.label(APP_CODE).classes("text-4xl font-bold text-primary")
        ui.label(APP_NAME).classes("text-gray-600")
        with ui.card().classes("w-80"):
            username = ui.input("Identifiant").classes("w-full").props("autofocus")
            password = ui.input("Mot de passe", password=True, password_toggle_button=True).classes("w-full")

            def try_login():
                user = services.authenticate(username.value, password.value)
                if user is None:
                    audit.record(
                        "LOGIN_FAILED",
                        f"identifiant « {username.value} » depuis {audit.client_ip()}",
                        actor=username.value or "?",
                        level=logging.WARNING,
                    )
                    ui.notify("Identifiant ou mot de passe incorrect.", type="negative")
                    return
                app.storage.user["user_id"] = user.id
                app.storage.user["username"] = user.username
                audit.record("LOGIN", f"depuis {audit.client_ip()}", actor=user.username)
                ui.navigate.to("/")


            password.on("keydown.enter", try_login)
            ui.button("Se connecter", on_click=try_login).classes("w-full")


