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


def nav_item(label: str, icon: str, path: str):
    """Entrée du menu de gauche, surlignée sur la page courante."""
    with ui.item(on_click=lambda: ui.navigate.to(path)).classes("w-full") as item:
        with ui.item_section().props("avatar"):
            ui.icon(icon)
        with ui.item_section():
            ui.label(label)
    if ui.context.client.page.path == path:
        item.classes("bg-blue-100 text-primary font-bold")


@contextmanager
def frame(user, title: str):
    ui.colors(primary="#1e3a5f")

    # Menu de gauche (créé avant l'en-tête pour que le bouton puisse l'ouvrir et le fermer)
    app.storage.user.setdefault("menu_open", True)   # ouvert par défaut
    with ui.left_drawer(top_corner=False, bordered=True).props("width=240 behavior=desktop").classes("p-2").bind_value(app.storage.user, "menu_open") as drawer:
        with ui.list().classes("w-full"):
            nav_item("Tableau de bord", "dashboard", "/")
            nav_item("Équipements", "router", "/devices")
            nav_item("Sites", "place", "/sites")
            nav_item("Constructeurs", "factory", "/vendors")
            nav_item("Fonctions", "category", "/functions")
            nav_item("Configurations", "article", "/configs")
            nav_item("Templates", "description", "/templates")
            if user.is_admin:
                ui.separator()
                ui.item_label("Administration").props("header")
                nav_item("Entreprises", "business", "/admin/companies")
                nav_item("Utilisateurs", "group", "/admin/users")
                nav_item("Types", "label", "/template-types")

    # Barre du haut : titre, utilisateur connecté, mot de passe, déconnexion
    with ui.header().classes("items-center justify-between"):
        with ui.row().classes("items-center gap-3"):
            ui.button(icon="menu", on_click=drawer.toggle).props("flat round dense color=white")
            ui.label(APP_CODE).classes("text-2xl font-bold")
            ui.label(APP_NAME).classes("text-sm opacity-80")
        with ui.row().classes("items-center gap-3"):
            company = user.company.name if user.company else "Administration"
            ui.icon("account_circle").classes("text-2xl")
            ui.label(f"{user.full_name or user.username} · {company}").classes("text-sm")
            ui.button(icon="key", on_click=lambda: password_dialog(user)).props(
                "flat round dense color=white"
            ).tooltip("Changer mon mot de passe")
            ui.button(icon="logout", on_click=logout).props("flat round dense color=white").tooltip(
                "Déconnexion"
            )

    with ui.column().classes("w-full max-w-6xl mx-auto p-4 gap-4"):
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

