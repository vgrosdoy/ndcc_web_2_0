import logging
from collections import Counter
from pathlib import Path

import yaml
from sqlalchemy import select

from . import audit
from .config import TEMPLATE_DIR
from .database import SessionLocal
from .models import Company, Dev_Functions, Template, TemplateType
from .storage import slugify


class _Quoted(str):
    """Chaîne à écrire entre guillemets doubles."""


class _Dumper(yaml.SafeDumper):
    pass


_Dumper.add_representer(
    _Quoted,
    lambda dumper, value: dumper.represent_scalar("tag:yaml.org,2002:str", str(value), style='"'),
)


def _newlines(value: str | None) -> _Quoted:
    # Un « \n » saisi dans le formulaire devient un vrai retour à la ligne
    return _Quoted((value or "").replace("\\n", "\n"))


def _to_yaml(t: Template, function_name: str, type_name: str) -> str:
    data = [{
        "fields": {
            "name": t.name,
            "description": t.description or "",
            "first_line": t.first_line or "",
            "last_lines": _newlines(t.last_line),
            "content": _newlines(t.content),
            "function": function_name,
            "type": type_name,
            "cotation": t.cotation,
        },
    }]
    return yaml.dump(data, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=100000)


def _path(company_name: str, template_name: str) -> Path:
    return TEMPLATE_DIR / slugify(company_name) / f"{slugify(template_name)}.yaml"


def export_templates(company_id: int | None = None, template_id: int | None = None):
    """Renvoie (fichiers écrits, messages d'erreur). company_id=None : toutes les entreprises."""
    with SessionLocal() as s:
        q = (
            select(Template, Company.name, Dev_Functions.name, TemplateType.name)
            .join(Company, Template.company_id == Company.id)
            .join(Dev_Functions, Template.function_id == Dev_Functions.id)
            .join(TemplateType, Template.type_id == TemplateType.id)
        )
        if company_id is not None:
            q = q.where(Template.company_id == company_id)
        rows = list(s.execute(q))

    paths, errors = {}, []
    for t, cname, _, _ in rows:
        try:
            paths[t.id] = _path(cname, t.name)
        except ValueError as exc:
            if template_id in (None, t.id):
                errors.append(str(exc))
    used = Counter(paths.values())

    written = []
    for t, _, function_name, type_name in rows:
        if template_id not in (None, t.id) or t.id not in paths:
            continue
        path = paths[t.id]
        if used[path] > 1:
            errors.append(f"« {t.name} » : un autre template donne le même nom de fichier.")
            continue
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(_to_yaml(t, function_name, type_name), encoding="utf-8")
        except OSError as exc:
            logging.getLogger("ndcc").exception("Échec de génération du template %s", t.id)
            errors.append(f"« {t.name} » : {exc.strerror}")
            continue
        audit.record("EXPORT", f"Template #{t.id} -> {path}")
        written.append(path)
    return written, errors


def remove_file(company_id: int, company_name: str, template_name: str) -> None:
    """Supprime le fichier, sauf si un autre template utilise le même."""
    try:
        path = _path(company_name, template_name)
        with SessionLocal() as s:
            names = s.scalars(select(Template.name).where(Template.company_id == company_id)).all()
        for name in names:
            if _path(company_name, name) == path:
                return
        if path.is_file():
            path.unlink()
            audit.record("DELETE_FILE", str(path))
    except (OSError, ValueError):
        logging.getLogger("ndcc").exception("Suppression du fichier de « %s »", template_name)


def sync_after_update(template_id: int, company_id: int, company_name: str, old_name: str) -> None:
    """Si un fichier avait été généré, le renomme et actualise son contenu."""
    try:
        if not _path(company_name, old_name).is_file():
            return
    except ValueError:
        return
    remove_file(company_id, company_name, old_name)  # sans effet si le nom de fichier est inchangé
    _, errors = export_templates(company_id, template_id)
    for message in errors:
        logging.getLogger("ndcc").warning(message)


def rename_company_files(old_name: str, new_name: str) -> None:
    try:
        src = TEMPLATE_DIR / slugify(old_name)
        dst = TEMPLATE_DIR / slugify(new_name)
        if src == dst or not src.is_dir():
            return
        dst.mkdir(parents=True, exist_ok=True)
        for file in src.glob("*.yaml"):
            file.replace(dst / file.name)
        delete_company_dir(old_name)
    except (OSError, ValueError):
        logging.getLogger("ndcc").exception("Renommage des fichiers de « %s »", old_name)


def delete_company_dir(company_name: str) -> None:
    """Supprime le dossier de l'entreprise s'il est vide."""
    try:
        (TEMPLATE_DIR / slugify(company_name)).rmdir()
    except (OSError, ValueError):
        pass