import logging

import yaml
from sqlalchemy import select

from .config import DEFAULT_TEMPLATE_TYPES, TEMPLATE_DIR
from .models import Dev_Functions, Template, TemplateType

INITIALS_DIR = TEMPLATE_DIR / "initials"


def _line(value) -> str | None:
    """Retours à la ligne du YAML -> « \\n », comme dans le formulaire."""
    if value is None:
        return None
    return str(value).replace("\n", "\\n") or None


def _parse(fields: dict) -> dict:
    values = {
        "name": str(fields.get("name") or "").strip(),
        "function": str(fields.get("function_name") or "").strip(),
        "type": str(fields.get("type_name") or "").strip().upper(),
        "description": str(fields.get("description") or "").strip() or None,
        "first_line": _line(fields.get("first_line")),
        "last_line": _line(fields.get("last_lines")),
        "content": _line(fields.get("content")),
        "cotation": int(fields.get("cotation") or 0),
    }
    limits = {"name": 255, "function": 100, "type": 20,
              "first_line": 255, "last_line": 255, "content": 255}
    for key in ("name", "function", "type"):
        if not values[key]:
            raise ValueError(f"champ « {key} » manquant")
    for key, size in limits.items():
        if values[key] and len(values[key]) > size:
            raise ValueError(f"champ « {key} » trop long ({size} caractères maximum)")
    return values


def import_initial_templates(s, company_id: int) -> list[str]:
    """Ajoute les templates à la session (sans commit) et renvoie les avertissements."""
    functions = {f.name.lower(): f for f in s.scalars(
        select(Dev_Functions).where(Dev_Functions.company_id == company_id))}
    types = {t.name.lower(): t for t in s.scalars(
        select(TemplateType).where(TemplateType.company_id == company_id))}
    names, warnings = set(), []

    def get_or_create(cache, model, name):
        if name.lower() not in cache:
            item = model(company_id=company_id, name=name)
            s.add(item)
            s.flush()
            cache[name.lower()] = item
        return cache[name.lower()].id

    for path in sorted(INITIALS_DIR.glob("*.yaml")):
        try:
            entries = yaml.safe_load(path.read_text(encoding="utf-8")) or []
            parsed = [_parse(entry["fields"]) for entry in entries]
        except (OSError, yaml.YAMLError, ValueError, TypeError, KeyError, AttributeError) as exc:
            logging.getLogger("ndcc").warning("Template initial %s ignoré : %s", path.name, exc)
            warnings.append(f"{path.name} ignoré : {exc}")
            continue

        for values in parsed:
            if values["type"] not in DEFAULT_TEMPLATE_TYPES:
                message = f"{path.name} : « {values['name']} » ignoré, type « {values['type']} » non autorisé."
                logging.getLogger("ndcc").warning(message)
                warnings.append(message)
                continue
            if values["name"].lower() in names:
                warnings.append(f"{path.name} : « {values['name']} » en double, ignoré.")
                continue
            names.add(values["name"].lower())
            function_name, type_name = values.pop("function"), values.pop("type")
            s.add(Template(
                company_id=company_id,
                function_id=get_or_create(functions, Dev_Functions, function_name),
                type_id=types[type_name.lower()].id,
                **values,
            ))
    return warnings