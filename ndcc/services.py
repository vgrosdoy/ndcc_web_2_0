import hashlib
import secrets
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from . import audit, storage, template_export, template_import
from .config import ADMIN_PASSWORD, ADMIN_USERNAME, MIN_PASSWORD_LENGTH, VENDORS, DEFAULT_FUNCTIONS, DEFAULT_TEMPLATE_TYPES
from .database import SessionLocal
from .models import Company, ConfigFile, Dev_Functions, Device, Site, Template, User, Vendor, TemplateType
from .security import hash_password, verify_password


def _check_password(password: str) -> None:
    if len(password or "") < MIN_PASSWORD_LENGTH:
        raise ValueError(
            f"Le mot de passe doit contenir au moins {MIN_PASSWORD_LENGTH} caractères."
        )

def _check_company_slug(s, name: str, exclude_id: int | None = None) -> None:
    """Refuse deux entreprises dont le nom donnerait le même répertoire."""
    slug = storage.slugify(name)  # lève ValueError si le nom est inutilisable
    for cid, cname in s.execute(select(Company.id, Company.name)):
        if cid == exclude_id:
            continue
        try:
            if storage.slugify(cname) == slug:
                raise ValueError(
                    f"Le nom « {name} » donne le même répertoire que l'entreprise « {cname} »."
                )
            if slug.lower() == "initials":
                raise ValueError("Le nom « initials » est réservé.")
        except ValueError as exc:
            if "même répertoire" in str(exc):
                raise


# ======================= Authentification =======================
def authenticate(username: str, password: str) -> User | None:
    with SessionLocal() as s:
        user = s.scalar(
            select(User)
            .options(joinedload(User.company))
            .where(User.username == (username or "").strip())
        )
        if user and user.is_active and verify_password(password or "", user.password_hash):
            return user
    return None


def get_user(user_id: int) -> User | None:
    with SessionLocal() as s:
        return s.scalar(
            select(User).options(joinedload(User.company)).where(User.id == user_id)
        )


def bootstrap_admin() -> None:
    """Crée le premier administrateur si la table des utilisateurs est vide."""
    with SessionLocal() as s:
        if s.scalar(select(func.count(User.id))):
            return
        password = ADMIN_PASSWORD or secrets.token_urlsafe(12)
        s.add(
            User(
                username=ADMIN_USERNAME,
                full_name="Administrateur",
                password_hash=hash_password(password),
                role="admin",
            )
        )
        s.commit()
    if not ADMIN_PASSWORD:
        print("=" * 60)
        print(f"[NDCC] Administrateur initial créé : {ADMIN_USERNAME} / {password}")
        print("[NDCC] Changez ce mot de passe après la première connexion.")
        print("=" * 60)


def change_password(user_id: int, old: str, new: str) -> None:
    _check_password(new)
    with SessionLocal() as s:
        user = s.get(User, user_id)
        if not user or not verify_password(old or "", user.password_hash):
            raise ValueError("Mot de passe actuel incorrect.")
        user.password_hash = hash_password(new)
        s.commit()



# ======================= Sites (par entreprise) =======================
_SITE_LABELS = {
    "code": "Le code",
    "name": "Le nom",
    "address": "L'adresse",
    "postal_code": "Le code postal",
    "city": "La ville",
}
_SITE_MAX = {"code": 10, "name": 100, "address": 255, "postal_code": 10, "city": 100}


def _clean_site_fields(code, name, address, postal_code, city) -> dict:
    fields = {
        "code": (code or "").strip(),
        "name": (name or "").strip(),
        "address": (address or "").strip(),
        "postal_code": (postal_code or "").strip(),
        "city": (city or "").strip(),
    }
    for key, value in fields.items():
        if not value:
            raise ValueError(f"{_SITE_LABELS[key]} est obligatoire.")
        if len(value) > _SITE_MAX[key]:
            raise ValueError(f"{_SITE_LABELS[key]} ne doit pas dépasser {_SITE_MAX[key]} caractères.")
    return fields


def site_choices(company_id: int) -> dict[int, str]:
    """{id: nom} pour alimenter la liste déroulante d'un device."""
    with SessionLocal() as s:
        rows = s.execute(
            select(Site.id, Site.name)
            .where(Site.company_id == company_id)
            .order_by(Site.name)
        )
        return {sid: name for sid, name in rows}



def list_sites(company_id: int | None = None) -> list[dict]:
    with SessionLocal() as s:
        q = (
            select(Site, Company.name)
            .join(Company, Site.company_id == Company.id)
            .order_by(Company.name, Site.code)
        )
        if company_id is not None:
            q = q.where(Site.company_id == company_id)
        return [
            {
                "id": site.id,
                "company_id": site.company_id,
                "company": cname,
                "code": site.code,
                "name": site.name,
                "address": site.address,
                "postal_code": site.postal_code,
                "city": site.city,
            }
            for site, cname in s.execute(q)
        ]


def add_site(company_id, code, name, address, postal_code, city) -> None:
    if not company_id:
        raise ValueError("Une entreprise est obligatoire.")
    fields = _clean_site_fields(code, name, address, postal_code, city)
    with SessionLocal() as s:
        if not s.get(Company, company_id):
            raise ValueError("Entreprise introuvable.")
        s.add(Site(company_id=company_id, **fields))
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            raise ValueError(f"Le code « {fields['code']} » existe déjà pour cette entreprise.")


def update_site(site_id, company_id, code, name, address, postal_code, city) -> None:
    """company_id = périmètre de l'utilisateur (None pour un administrateur)."""
    fields = _clean_site_fields(code, name, address, postal_code, city)
    with SessionLocal() as s:
        site = s.get(Site, site_id)
        if not site or (company_id is not None and site.company_id != company_id):
            raise ValueError("Site introuvable.")
        for key, value in fields.items():
            setattr(site, key, value)
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            raise ValueError(f"Le code « {fields['code']} » existe déjà pour cette entreprise.")


def delete_site(site_id: int, company_id: int | None = None) -> None:
    with SessionLocal() as s:
        site = s.get(Site, site_id)
        if site and (company_id is None or site.company_id == company_id):
            s.delete(site)
            s.commit()




# ======================= Entreprises =======================
def list_companies() -> list[dict]:
    with SessionLocal() as s:
        companies = list(s.scalars(select(Company).order_by(Company.name)))
        users = dict(s.execute(select(User.company_id, func.count(User.id)).group_by(User.company_id)).all())
        devices = dict(s.execute(select(Device.company_id, func.count(Device.id)).group_by(Device.company_id)).all())
        return [
            {
                "id": c.id,
                "name": c.name,
                "users": users.get(c.id, 0),
                "devices": devices.get(c.id, 0),
                "created_at": c.created_at.strftime("%d/%m/%Y"),
            }
            for c in companies
        ]


def add_company(name: str) -> list[str]:
    name = (name or "").strip()
    if not name:
        raise ValueError("Le nom de l'entreprise est obligatoire.")
    with SessionLocal() as s:
        _check_company_slug(s, name)
        company = Company(name=name)
        s.add(company)
        try:
            s.flush()
            s.add_all(Vendor(company_id=company.id, name=v) for v in VENDORS)
            s.add_all(Dev_Functions(company_id=company.id, name=f) for f in DEFAULT_FUNCTIONS)
            s.add_all(TemplateType(company_id=company.id, name=t) for t in DEFAULT_TEMPLATE_TYPES)
            s.flush()
            warnings = template_import.import_initial_templates(s, company.id)
            s.commit()
        except IntegrityError:
            s.rollback()
            raise ValueError(f"Impossible de créer « {name} » : un élément existe déjà.")
    return warnings

def rename_company(company_id: int, name: str) -> None:
    name = (name or "").strip()
    if not name:
        raise ValueError("Le nom de l'entreprise est obligatoire.")
    with SessionLocal() as s:
        company = s.get(Company, company_id)
        if not company:
            raise ValueError("Entreprise introuvable.")
        _check_company_slug(s, name, exclude_id=company_id)

        old_name = company.name
        old_slug, new_slug = storage.slugify(old_name), storage.slugify(name)

        # Charger les fichiers AVANT de modifier le nom (évite un flush prématuré)
        configs = list(
            s.scalars(
                select(ConfigFile)
                .join(Device, ConfigFile.device_id == Device.id)
                .where(Device.company_id == company_id)
            )
        )
        company.name = name
        if old_slug != new_slug:
            for cfg in configs:
                if cfg.stored_path.startswith(old_slug + "/"):
                    cfg.stored_path = new_slug + cfg.stored_path[len(old_slug):]

        storage.rename_company_dir(old_name, name)
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            storage.rename_company_dir(name, old_name)
            raise ValueError(f"L'entreprise « {name} » existe déjà.")
        except Exception:
            s.rollback()
            storage.rename_company_dir(name, old_name)
            raise
        template_export.rename_company_files(old_name, name)

def delete_company(company_id: int) -> None:
    with SessionLocal() as s:
        nb_users = s.scalar(select(func.count(User.id)).where(User.company_id == company_id))
        nb_devices = s.scalar(select(func.count(Device.id)).where(Device.company_id == company_id))
        nb_templates = s.scalar(select(func.count(Template.id)).where(Template.company_id == company_id))
        nb_sites = s.scalar(select(func.count(Site.id)).where(Site.company_id == company_id))
        if nb_users or nb_devices or nb_templates or nb_sites:
            raise ValueError(
                "Impossible de supprimer une entreprise qui possède encore "
                f"{nb_users} utilisateur(s), {nb_devices} équipement(s), "
                f"{nb_templates} template(s) et {nb_sites} site(s)."
            )
        company = s.get(Company, company_id)
        if company:
            name = company.name
            s.execute(delete(Vendor).where(Vendor.company_id == company_id))
            s.execute(delete(Dev_Functions).where(Dev_Functions.company_id == company_id))
            s.execute(delete(TemplateType).where(TemplateType.company_id == company_id))
            s.delete(company)
            s.commit()
            audit.record(
                "DELETE",
                f"Constructeurs et fonctions de l'entreprise « {name} » supprimés avec elle",
            )
            storage.delete_company_dir(name)
            template_export.delete_company_dir(name)


# ======================= Utilisateurs =======================
def list_users() -> list[dict]:
    with SessionLocal() as s:
        rows = s.execute(
            select(User, Company.name)
            .outerjoin(Company, User.company_id == Company.id)
            .order_by(User.username)
        )
        return [
            {
                "id": u.id,
                "username": u.username,
                "full_name": u.full_name or "",
                "company": cname or "—",
                "role": "Administrateur" if u.is_admin else "Utilisateur",
                "active": "Oui" if u.is_active else "Non",
                "is_active": u.is_active,
            }
            for u, cname in rows
        ]


def add_user(username, full_name, password, role, company_id) -> None:
    username = (username or "").strip()
    if not username:
        raise ValueError("L'identifiant est obligatoire.")
    if role not in ("admin", "user"):
        raise ValueError("Rôle invalide.")
    if role == "user" and not company_id:
        raise ValueError("Un utilisateur standard doit appartenir à une entreprise.")
    _check_password(password)
    with SessionLocal() as s:
        s.add(
            User(
                username=username,
                full_name=(full_name or "").strip() or None,
                password_hash=hash_password(password),
                role=role,
                company_id=company_id or None,
            )
        )
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            raise ValueError(f"L'identifiant « {username} » existe déjà.")


def set_user_active(user_id: int, active: bool, acting_user_id: int) -> None:
    if user_id == acting_user_id and not active:
        raise ValueError("Vous ne pouvez pas désactiver votre propre compte.")
    with SessionLocal() as s:
        user = s.get(User, user_id)
        if user:
            user.is_active = active
            s.commit()


def reset_user_password(user_id: int, new_password: str) -> None:
    _check_password(new_password)
    with SessionLocal() as s:
        user = s.get(User, user_id)
        if user:
            user.password_hash = hash_password(new_password)
            s.commit()


def delete_user(user_id: int, acting_user_id: int) -> None:
    if user_id == acting_user_id:
        raise ValueError("Vous ne pouvez pas supprimer votre propre compte.")
    with SessionLocal() as s:
        user = s.get(User, user_id)
        if user:
            s.delete(user)
            s.commit()


# ======================= Statistiques =======================
def stats(company_id: int | None = None) -> dict:
    """company_id=None : vue globale (administrateur)."""
    with SessionLocal() as s:
        dq = select(func.count(Device.id))
        cq = select(func.count(ConfigFile.id)).select_from(ConfigFile).join(Device)
        if company_id is not None:
            dq = dq.where(Device.company_id == company_id)
            cq = cq.where(Device.company_id == company_id)
        data = {"devices": s.scalar(dq) or 0, "configs": s.scalar(cq) or 0}
        if company_id is None:
            data["companies"] = s.scalar(select(func.count(Company.id))) or 0
            data["users"] = s.scalar(select(func.count(User.id))) or 0
        return data


# ======================= Équipements =======================
def _check_device_vendor(s, vendor_id, company_id) -> int | None:
    if not vendor_id:
        return None
    vendor = s.get(Vendor, vendor_id)
    if not vendor or vendor.company_id != company_id:
        raise ValueError("Constructeur invalide pour cette entreprise.")
    return vendor.id


def _check_device_function(s, function_id, company_id) -> int | None:
    if not function_id:
        return None
    return _check_function(s, function_id, company_id)


def list_devices(company_id: int | None = None) -> list[dict]:
    with SessionLocal() as s:
        q = (
            select(Device, Company.name, Vendor.name, Site.code, Dev_Functions.name)
            .join(Company, Device.company_id == Company.id)
            .outerjoin(Vendor, Device.vendor_id == Vendor.id)
            .outerjoin(Site, Device.site_id == Site.id)
            .outerjoin(Dev_Functions, Device.function_id == Dev_Functions.id)
            .order_by(Company.name, Device.hostname)
        )
        if company_id is not None:
            q = q.where(Device.company_id == company_id)
        return [
            {
                "id": d.id,
                "company_id": d.company_id,
                "company": cname,
                "hostname": d.hostname,
                "ip": d.ip_address or "",
                "vendor_id": d.vendor_id,
                "vendor": vname or "",
                "description": d.description or "",
                "site_id": d.site_id,
                "site_code": scode or "",
                "function_id": d.function_id,
                "function": fname or "",
                "created_at": d.created_at,
            }
            for d, cname, vname, scode, fname in s.execute(q)
        ]

def add_device(company_id, hostname, ip_address, vendor_id, function_id, description, site_id) -> None:
    hostname = (hostname or "").strip()
    if not company_id:
        raise ValueError("Une entreprise est obligatoire.")
    if not hostname:
        raise ValueError("Le nom d'hôte est obligatoire.")
    slug = storage.slugify(hostname)  # lève ValueError si inutilisable
    with SessionLocal() as s:
        if not s.get(Company, company_id):
            raise ValueError("Entreprise introuvable.")
        for (other,) in s.execute(select(Device.hostname).where(Device.company_id == company_id)):
            try:
                same = other != hostname and storage.slugify(other) == slug
            except ValueError:
                same = False
            if same:
                raise ValueError(f"Le nom « {hostname} » donne le même répertoire que « {other} ».")
        s.add(
            Device(
                company_id=company_id,
                hostname=hostname,
                ip_address=(ip_address or "").strip() or None,
                vendor_id=_check_device_vendor(s, vendor_id, company_id),
                function_id=_check_device_function(s, function_id, company_id),
                description=(description or "").strip() or None,
                site_id=site_id,
            )
        )
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            raise ValueError(f"L'équipement « {hostname} » existe déjà pour cette entreprise.")


def _device_in_scope(s, device_id: int, company_id: int | None) -> Device | None:
    device = s.get(Device, device_id)
    if device and (company_id is None or device.company_id == company_id):
        return device
    return None


def delete_device(device_id: int, company_id: int | None = None) -> None:
    with SessionLocal() as s:
        device = _device_in_scope(s, device_id, company_id)
        if device:
            hostname = device.hostname
            company = s.get(Company, device.company_id)
            company_name = company.name
            s.delete(device)
            s.commit()
            storage.delete_device_dir(company_name, hostname)


def update_device(device_id, company_id, hostname, ip_address, vendor_id, function_id, description, site_id) -> None:
    """company_id = périmètre de l'utilisateur (None pour un administrateur)."""
    hostname = (hostname or "").strip()
    if not hostname:
        raise ValueError("Le nom d'hôte est obligatoire.")
    new_slug = storage.slugify(hostname)  # lève ValueError si inutilisable

    with SessionLocal() as s:
        device = _device_in_scope(s, device_id, company_id)
        if not device:
            raise ValueError("Équipement introuvable.")
        company = s.get(Company, device.company_id)
        old_hostname = device.hostname

        # Deux équipements ne doivent pas donner le même répertoire
        for other_id, other in s.execute(
            select(Device.id, Device.hostname).where(Device.company_id == device.company_id)
        ):
            if other_id == device_id:
                continue
            try:
                same = storage.slugify(other) == new_slug
            except ValueError:
                same = False
            if same:
                raise ValueError(f"Le nom « {hostname} » donne le même répertoire que « {other} ».")

        # Charger les fichiers AVANT de modifier le nom (évite un flush prématuré)
        configs = list(s.scalars(select(ConfigFile).where(ConfigFile.device_id == device_id)))

        device.hostname = hostname
        device.ip_address = (ip_address or "").strip() or None
        device.vendor_id = _check_device_vendor(s, vendor_id, device.company_id)
        device.function_id = _check_device_function(s, function_id, device.company_id)
        device.description = (description or "").strip() or None
        device.site_id = site_id

        renamed = False
        old_slug = storage.slugify(old_hostname)
        if old_slug != new_slug:
            company_slug = storage.slugify(company.name)
            old_prefix = f"{company_slug}/{old_slug}/"
            new_prefix = f"{company_slug}/{new_slug}/"
            for cfg in configs:
                if cfg.stored_path.startswith(old_prefix):
                    cfg.stored_path = new_prefix + cfg.stored_path[len(old_prefix):]
            renamed = storage.rename_device_dir(company.name, old_hostname, hostname)

        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            if renamed:
                storage.rename_device_dir(company.name, hostname, old_hostname)
            raise ValueError(f"L'équipement « {hostname} » existe déjà pour cette entreprise.")
        except Exception:
            s.rollback()
            if renamed:
                storage.rename_device_dir(company.name, hostname, old_hostname)
            raise


# ======================= Configurations =======================
def list_configs(company_id: int | None = None) -> list[dict]:
    with SessionLocal() as s:
        q = (
            select(
                ConfigFile.id,
                Company.name.label("company"),
                Device.hostname,
                ConfigFile.filename,
                ConfigFile.size,
                ConfigFile.uploaded_at,
            )
            .select_from(ConfigFile)
            .join(Device, ConfigFile.device_id == Device.id)
            .join(Company, Device.company_id == Company.id)
            .order_by(ConfigFile.uploaded_at.desc())
        )
        if company_id is not None:
            q = q.where(Device.company_id == company_id)
        return [
            {
                "id": r.id,
                "company": r.company,
                "hostname": r.hostname,
                "filename": r.filename,
                "size": r.size,
                "uploaded_at": r.uploaded_at.strftime("%d/%m/%Y %H:%M"),
            }
            for r in s.execute(q)
        ]


def add_config(device_id: int, filename: str, raw: bytes, company_id: int | None = None) -> None:
    digest = hashlib.sha256(raw).hexdigest()
    with SessionLocal() as s:
        device = _device_in_scope(s, device_id, company_id)
        if not device:
            raise ValueError("Équipement introuvable.")
        company = s.get(Company, device.company_id)
        stored_path = storage.save_file(company.name, device.hostname, raw)
        s.add(
            ConfigFile(
                device_id=device.id,
                filename=Path(filename).name,
                stored_path=stored_path,
                sha256=digest,
                size=len(raw),
            )
        )
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            storage.delete_file(stored_path)
            raise ValueError("Ce fichier (même contenu) est déjà enregistré pour cet équipement.")
        except Exception:
            s.rollback()
            storage.delete_file(stored_path)
            raise


def get_config(config_id: int, company_id: int | None = None) -> dict | None:
    with SessionLocal() as s:
        cfg = s.get(ConfigFile, config_id)
        if cfg and _device_in_scope(s, cfg.device_id, company_id):
            return {"filename": cfg.filename, "content": cfg.content}
    return None


def delete_config(config_id: int, company_id: int | None = None) -> None:
    with SessionLocal() as s:
        cfg = s.get(ConfigFile, config_id)
        if cfg and _device_in_scope(s, cfg.device_id, company_id):
            # Suppression du fichier physique
            storage.delete_file(cfg.stored_path)

            # Suppression de l'enregistrement en base
            s.delete(cfg)
            s.commit()

# ======================= Fonctions (par entreprise) =======================
def function_choices(company_id: int) -> dict[int, str]:
    """{id: nom} pour alimenter la liste déroulante d'une entreprise."""
    with SessionLocal() as s:
        rows = s.execute(
            select(Dev_Functions.id, Dev_Functions.name)
            .where(Dev_Functions.company_id == company_id)
            .order_by(Dev_Functions.name)
        )
        return {fid: name for fid, name in rows}


def list_functions(company_id: int | None = None) -> list[dict]:
    with SessionLocal() as s:
        usage = dict(
            s.execute(
                select(Template.function_id, func.count(Template.id)).group_by(Template.function_id)
            ).all()
        )
        dev_usage = dict(
            s.execute(
                select(Device.function_id, func.count(Device.id))
                .where(Device.function_id.is_not(None))
                .group_by(Device.function_id)
            ).all()
        )
        q = (
            select(Dev_Functions, Company.name)
            .join(Company, Dev_Functions.company_id == Company.id)
            .order_by(Company.name, Dev_Functions.name)
        )
        if company_id is not None:
            q = q.where(Dev_Functions.company_id == company_id)
        return [
            {
                "id": f.id,
                "company_id": f.company_id,
                "company": cname,
                "name": f.name,
                "templates": usage.get(f.id, 0),
                "devices": dev_usage.get(f.id, 0),
            }
            for f, cname in s.execute(q)
        ]


def add_function(company_id: int, name: str) -> None:
    name = (name or "").strip()
    if not company_id:
        raise ValueError("Une entreprise est obligatoire.")
    if not name:
        raise ValueError("Le nom de la fonction est obligatoire.")
    with SessionLocal() as s:
        s.add(Dev_Functions(company_id=company_id, name=name))
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            raise ValueError(f"La fonction « {name} » existe déjà pour cette entreprise.")


def rename_function(function_id: int, company_id: int | None, name: str) -> None:
    """company_id = périmètre de l'utilisateur (None pour un administrateur)."""
    name = (name or "").strip()
    if not name:
        raise ValueError("Le nom de la fonction est obligatoire.")
    with SessionLocal() as s:
        function = s.get(Dev_Functions, function_id)
        if not function or (company_id is not None and function.company_id != company_id):
            raise ValueError("Fonction introuvable.")
        function.name = name
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            raise ValueError(f"La fonction « {name} » existe déjà pour cette entreprise.")


def delete_function(function_id: int, company_id: int | None = None) -> None:
    with SessionLocal() as s:
        function = s.get(Dev_Functions, function_id)
        if not function or (company_id is not None and function.company_id != company_id):
            return
        nb_templates = s.scalar(select(func.count(Template.id)).where(Template.function_id == function_id))
        nb_devices = s.scalar(select(func.count(Device.id)).where(Device.function_id == function_id))
        if nb_templates or nb_devices:
            raise ValueError(
                f"Impossible de supprimer : {nb_devices} équipement(s) et "
                f"{nb_templates} template(s) utilisent cette fonction."
            )
        s.delete(function)
        s.commit()


# ======================= Types de templates (par entreprise) =======================
def type_choices(company_id: int) -> dict[int, str]:
    with SessionLocal() as s:
        q = select(TemplateType).where(TemplateType.company_id == company_id).order_by(TemplateType.name)
        return {t.id: t.name for t in s.scalars(q)}


def list_types(company_id: int | None = None) -> list[dict]:
    with SessionLocal() as s:
        usage = dict(s.execute(
            select(Template.type_id, func.count(Template.id)).group_by(Template.type_id)).all())
        q = (select(TemplateType, Company.name)
             .join(Company, TemplateType.company_id == Company.id)
             .order_by(Company.name, TemplateType.name))
        if company_id is not None:
            q = q.where(TemplateType.company_id == company_id)
        return [{"id": t.id, "company": c, "name": t.name, "templates": usage.get(t.id, 0)}
                for t, c in s.execute(q)]


def save_type(type_id, company_id, name) -> None:
    """type_id=None : création. company_id=None : admin global (modification)."""
    name = (name or "").strip().upper()
    if not name or len(name) > 20:
        raise ValueError("Le nom doit contenir de 1 à 20 caractères.")
    if name not in DEFAULT_TEMPLATE_TYPES:
        raise ValueError(f"Types autorisés : {', '.join(DEFAULT_TEMPLATE_TYPES)}.")
    with SessionLocal() as s:
        if type_id:
            item = s.get(TemplateType, type_id)
            if not item or (company_id is not None and item.company_id != company_id):
                raise ValueError("Type introuvable.")
            item.name = name
        elif company_id:
            s.add(TemplateType(company_id=company_id, name=name))
        else:
            raise ValueError("Une entreprise est obligatoire.")
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            raise ValueError(f"Le type « {name} » existe déjà pour cette entreprise.")


def delete_type(type_id: int, company_id: int | None = None) -> None:
    with SessionLocal() as s:
        item = s.get(TemplateType, type_id)
        if not item or (company_id is not None and item.company_id != company_id):
            return
        if s.scalar(select(func.count(Template.id)).where(Template.type_id == type_id)):
            raise ValueError("Ce type est utilisé par des templates.")
        s.delete(item)
        s.commit()


def _check_type(s, type_id, company_id) -> int:
    item = s.get(TemplateType, type_id) if type_id else None
    if not item or item.company_id != company_id or item.name not in DEFAULT_TEMPLATE_TYPES:
        raise ValueError("Type non autorisé pour ce template.")
    return item.id



# ======================= Templates (par entreprise) =======================
def _check_function(s, function_id, company_id) -> int:
    function = s.get(Dev_Functions, function_id) if function_id else None
    if not function or function.company_id != company_id:
        raise ValueError("Fonction invalide pour cette entreprise.")
    return function.id


def _parse_cotation(value) -> int:
    if value is None or value == "":
        return 0
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError("La cotation doit être un nombre entier.")


def _clean(value) -> str | None:
    return (value or "").strip() or None


def _template_values(fields: dict) -> dict:
    return {
        "cotation": _parse_cotation(fields.get("cotation")),
        "first_line": fields.get("first_line") or None,
        "last_line": fields.get("last_line") or None,
        "content": _clean(fields.get("content")),
        "criterion_1": _clean(fields.get("criterion_1")),
        "criterion_2": _clean(fields.get("criterion_2")),
        "criterion_3": _clean(fields.get("criterion_3")),
    }


def list_templates(company_id: int | None = None) -> list[dict]:
    with SessionLocal() as s:
        q = (
            select(Template, Company.name, Dev_Functions.name, TemplateType.name)
            .join(Company, Template.company_id == Company.id)
            .join(Dev_Functions, Template.function_id == Dev_Functions.id)
            .join(TemplateType, Template.type_id == TemplateType.id)
            .order_by(Company.name, Template.name)
        )
        if company_id is not None:
            q = q.where(Template.company_id == company_id)
        return [
            {
                "id": t.id,
                "company_id": t.company_id,
                "company": cname,
                "function_id": t.function_id,
                "function": fname,
                "type_id": t.type_id,
                "type_name": tname,
                "name": t.name,
                "description": t.description or "",
                "cotation": t.cotation or 0,
                "first_line": t.first_line or "",
                "last_line": t.last_line or "",
                "content": t.content or "",
                "criterion_1": t.criterion_1 or "",
                "criterion_2": t.criterion_2 or "",
                "criterion_3": t.criterion_3 or "",
            }
            for t, cname, fname, tname in s.execute(q)
        ]


def add_template(company_id, function_id, name, description, fields: dict) -> None:
    name = (name or "").strip()
    if not company_id:
        raise ValueError("Une entreprise est obligatoire.")
    if not name:
        raise ValueError("Le nom du template est obligatoire.")
    values = _template_values(fields)
    with SessionLocal() as s:
        s.add(Template(
            company_id=company_id,
            function_id=_check_function(s, function_id, company_id),
            type_id=_check_type(s, fields.get("type"), company_id),
            name=name,
            description=_clean(description),
            **values,
        ))
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            raise ValueError(f"Le template « {name} » existe déjà pour cette entreprise.")


def update_template(template_id, company_id, function_id, name, description, fields: dict) -> None:
    name = (name or "").strip()
    if not name:
        raise ValueError("Le nom du template est obligatoire.")
    values = _template_values(fields)
    with SessionLocal() as s:
        template = s.get(Template, template_id)
        if not template or (company_id is not None and template.company_id != company_id):
            raise ValueError("Template introuvable.")
        old_name = template.name
        owner_id = template.company_id
        company_name = s.get(Company, owner_id).name
        template.function_id = _check_function(s, function_id, template.company_id)
        template.type_id = _check_type(s, fields.get("type"), template.company_id)
        template.name = name
        template.description = _clean(description)
        for key, value in values.items():
            setattr(template, key, value)
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            raise ValueError(f"Le template « {name} » existe déjà pour cette entreprise.")
        template_export.sync_after_update(template_id, owner_id, company_name, old_name)


def delete_template(template_id: int, company_id: int | None = None) -> None:
    with SessionLocal() as s:
        template = s.get(Template, template_id)
        if not template or (company_id is not None and template.company_id != company_id):
            return
        owner_id, name = template.company_id, template.name
        company_name = s.get(Company, owner_id).name
        s.delete(template)
        s.commit()
    template_export.remove_file(owner_id, company_name, name)

# ======================= Constructeurs (par entreprise) =======================
def vendor_choices(company_id: int) -> dict[int, str]:
    """{id: nom} pour alimenter la liste déroulante d'une entreprise."""
    with SessionLocal() as s:
        rows = s.execute(
            select(Vendor.id, Vendor.name).where(Vendor.company_id == company_id).order_by(Vendor.name)
        )
        return {vid: name for vid, name in rows}


def list_vendors(company_id: int | None = None) -> list[dict]:
    with SessionLocal() as s:
        usage = dict(
            s.execute(
                select(Device.vendor_id, func.count(Device.id))
                .where(Device.vendor_id.is_not(None))
                .group_by(Device.vendor_id)
            ).all()
        )
        q = (
            select(Vendor, Company.name)
            .join(Company, Vendor.company_id == Company.id)
            .order_by(Company.name, Vendor.name)
        )
        if company_id is not None:
            q = q.where(Vendor.company_id == company_id)
        return [
            {
                "id": v.id,
                "company_id": v.company_id,
                "company": cname,
                "name": v.name,
                "devices": usage.get(v.id, 0),
            }
            for v, cname in s.execute(q)
        ]


def add_vendor(company_id: int, name: str) -> None:
    name = (name or "").strip()
    if not company_id:
        raise ValueError("Une entreprise est obligatoire.")
    if not name:
        raise ValueError("Le nom du constructeur est obligatoire.")
    with SessionLocal() as s:
        s.add(Vendor(company_id=company_id, name=name))
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            raise ValueError(f"Le constructeur « {name} » existe déjà pour cette entreprise.")


def rename_vendor(vendor_id: int, company_id: int | None, name: str) -> None:
    name = (name or "").strip()
    if not name:
        raise ValueError("Le nom du constructeur est obligatoire.")
    with SessionLocal() as s:
        vendor = s.get(Vendor, vendor_id)
        if not vendor or (company_id is not None and vendor.company_id != company_id):
            raise ValueError("Constructeur introuvable.")
        vendor.name = name
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            raise ValueError(f"Le constructeur « {name} » existe déjà pour cette entreprise.")


def delete_vendor(vendor_id: int, company_id: int | None = None) -> None:
    with SessionLocal() as s:
        vendor = s.get(Vendor, vendor_id)
        if not vendor or (company_id is not None and vendor.company_id != company_id):
            return
        nb = s.scalar(select(func.count(Device.id)).where(Device.vendor_id == vendor_id))
        if nb:
            raise ValueError(f"Impossible de supprimer : {nb} équipement(s) utilisent ce constructeur.")
        s.delete(vendor)
        s.commit()