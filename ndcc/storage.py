import re
import shutil
import unicodedata
import uuid
from pathlib import Path

from .config import STORAGE_DIR

ROOT = Path(STORAGE_DIR).resolve()
print (f"Répertoire de stockage des fichiers de configuration : {ROOT} --- {STORAGE_DIR}")

def slugify(name: str) -> str:
    """Transforme un nom en nom de répertoire sûr (sans accents ni caractères spéciaux)."""
    text = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode()
    text = re.sub(r"[^A-Za-z0-9._-]+", "_", text).strip("._-")[:100].strip("._-")
    if not text:
        raise ValueError(
            f"« {name} » ne peut pas servir de nom de répertoire "
            "(utilisez au moins une lettre ou un chiffre)."
        )
    return text


def _safe_path(relative: str) -> Path:
    """Empêche toute sortie du dossier de stockage."""
    path = (ROOT / relative).resolve()
    if ROOT not in path.parents:
        raise ValueError("Chemin de stockage invalide.")
    return path


def save_file(company_name: str, hostname: str, raw: bytes) -> str:
    relative = f"{slugify(company_name)}/{slugify(hostname)}/{uuid.uuid4().hex}.cfg"
    path = _safe_path(relative)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return relative


def read_file(relative: str) -> bytes:
    return _safe_path(relative).read_bytes()


def delete_file(relative: str) -> None:
    _safe_path(relative).unlink(missing_ok=True)


def move_file(old_relative: str, new_relative: str) -> None:
    src, dst = _safe_path(old_relative), _safe_path(new_relative)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))


def delete_device_dir(company_name: str, hostname: str) -> None:
    try:
        shutil.rmtree(_safe_path(f"{slugify(company_name)}/{slugify(hostname)}"), ignore_errors=True)
    except ValueError:
        pass


def delete_company_dir(company_name: str) -> None:
    """Supprime le répertoire de l'entreprise s'il est vide."""
    try:
        _safe_path(slugify(company_name)).rmdir()
    except (OSError, ValueError):
        pass


def rename_company_dir(old_name: str, new_name: str) -> None:
    old, new = slugify(old_name), slugify(new_name)
    if old == new:
        return
    src, dst = _safe_path(old), _safe_path(new)
    if dst.exists():
        raise ValueError(f"Le répertoire « {new} » existe déjà sur le serveur.")
    if src.exists():
        src.rename(dst)

def rename_device_dir(company_name: str, old_hostname: str, new_hostname: str) -> bool:
    """Renomme le répertoire d'un équipement. Renvoie True si un déplacement a eu lieu."""
    base = slugify(company_name)
    old, new = slugify(old_hostname), slugify(new_hostname)
    if old == new:
        return False
    src, dst = _safe_path(f"{base}/{old}"), _safe_path(f"{base}/{new}")
    if dst.exists():
        raise ValueError(f"Le répertoire « {new} » existe déjà sur le serveur.")
    if src.exists():
        src.rename(dst)
        return True
    return False