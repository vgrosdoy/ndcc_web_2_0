from contextlib import contextmanager

from nicegui import app, ui
from starlette.responses import RedirectResponse

from .. import services, audit
from ..config import MIN_PASSWORD_LENGTH

APP_CODE = "NDCC"
APP_NAME = "Network Devices Configuration Check"


# ---------- Session / sécurité ----------
def current_user():
    user_id = app.storage.user.get("user_id")
    if not user_id:
        return None
    user = services.get_user(user_id)
    if user is None or not user.is_active:
        app.storage.user.pop("user_id", None)
        return None
    return user


def secured(admin_only: bool = False):
    def decorator(fn):
        def wrapper():
            user = current_user()
            if user is None:
                return RedirectResponse("/login")
            if admin_only and not user.is_admin:
                return RedirectResponse("/")
            return fn(user)

        return wrapper

    return decorator


def scope_of(user) -> int | None:
    return None if user.is_admin else user.company_id


def logout():
    audit.record("LOGOUT")
    app.storage.user.clear()
    ui.navigate.to("/login")


# ---------- Gabarit et dialogues ----------
# Copiez ici, sans modification, de l'ancien fichier :
#   - password_dialog(user)
#   - frame(user, title)   (avec son décorateur @contextmanager)
#   - confirm_dialog(message, on_confirm)

# ======================= Gabarit =======================
def password_dialog(user):
    with ui.dialog() as dialog, ui.card().classes("w-96"):
        ui.label("Changer mon mot de passe").classes("text-lg font-semibold")
        old = ui.input("Mot de passe actuel", password=True, password_toggle_button=True).classes("w-full")
        new = ui.input(
            f"Nouveau mot de passe (min. {MIN_PASSWORD_LENGTH} caractères)",
            password=True,
            password_toggle_button=True,
        ).classes("w-full")
        confirm = ui.input("Confirmation", password=True, password_toggle_button=True).classes("w-full")

        def save():
            if new.value != confirm.value:
                ui.notify("Les mots de passe ne correspondent pas.", type="warning")
                return
            try:
                services.change_password(user.id, old.value, new.value)
            except ValueError as exc:
                ui.notify(str(exc), type="negative")
                return
            dialog.close()
            ui.notify("Mot de passe modifié.", type="positive")

        with ui.row().classes("justify-end w-full"):
            ui.button("Annuler", on_click=dialog.close).props("flat")
            ui.button("Enregistrer", on_click=save)
    dialog.open()


@contextmanager
def frame(user, title: str):
    ui.colors(primary="#1e3a5f")
    with ui.header().classes("items-center justify-between"):
        with ui.row().classes("items-baseline gap-3"):
            ui.label(APP_CODE).classes("text-2xl font-bold")
            ui.label(APP_NAME).classes("text-sm opacity-80")
        with ui.row().classes("items-center gap-4"):
            ui.link("Tableau de bord", "/").classes("text-white")
            ui.link("Équipements", "/devices").classes("text-white")
            ui.link("Sites", "/sites").classes("text-white")
            ui.link("Fonctions", "/functions").classes("text-white")
            ui.link("Constructeurs", "/vendors").classes("text-white")
            ui.link("Configurations", "/configs").classes("text-white")
            ui.link("Templates", "/templates").classes("text-white")
            if user.is_admin:
                ui.link("Entreprises", "/admin/companies").classes("text-white")
                ui.link("Utilisateurs", "/admin/users").classes("text-white")
                ui.link("Template Types", "/template-types").classes("text-white")
            company = user.company.name if user.company else "Administration"
            ui.label(f"{user.full_name or user.username} · {company}").classes("text-sm opacity-80")
            ui.button(icon="key", on_click=lambda: password_dialog(user)).props(
                "flat round dense color=white"
            ).tooltip("Changer mon mot de passe")
            ui.button(icon="logout", on_click=logout).props("flat round dense color=white").tooltip(
                "Déconnexion"
            )
    with ui.column().classes("w-full max-w-5xl mx-auto p-4 gap-4"):
        ui.label(title).classes("text-xl font-semibold")
        yield


def confirm_dialog(message: str, on_confirm):
    with ui.dialog() as dialog, ui.card():
        ui.label(message)
        with ui.row().classes("justify-end w-full"):
            ui.button("Annuler", on_click=dialog.close).props("flat")

            def go():
                dialog.close()
                on_confirm()

            ui.button("Confirmer", color="negative", on_click=go)
    dialog.open()

