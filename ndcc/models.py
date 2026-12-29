from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String, Text, UniqueConstraint, Integer, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

#======================= Companies =====================
class Site(Base):
    __tablename__ = "sites"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(
        Integer,
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
    )

    code = Column(String(10), nullable=False)
    name = Column(String(100), nullable=False)
    address = Column(String(255), nullable=False, default="")
    postal_code = Column(String(10), nullable=False, default="")
    city = Column(String(100), nullable=False, default="")


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


#======================= Users =====================
class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(100), unique=True)
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), default="user")  # "admin" | "user"
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    company_id: Mapped[int | None] = mapped_column(
        ForeignKey("companies.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    company: Mapped[Company | None] = relationship()

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


#======================= Devices =======================
class Vendor(Base):
    __tablename__ = "vendors"
    __table_args__ = (UniqueConstraint("company_id", "name", name="uq_company_vendor"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    name: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Dev_Functions(Base):
    __tablename__ = "dev_functions"
    __table_args__ = (UniqueConstraint("company_id", "name", name="uq_company_function"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    name: Mapped[str] = mapped_column(String(100), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Device(Base):
    __tablename__ = "devices"
    __table_args__ = (UniqueConstraint("company_id", "hostname", name="uq_company_hostname"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    hostname: Mapped[str] = mapped_column(String(255))
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    vendor_id: Mapped[int | None] = mapped_column(ForeignKey("vendors.id"), nullable=True)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    function_id: Mapped[int] = mapped_column(ForeignKey("dev_functions.id"))
    site_id: Mapped[int | None] = mapped_column(ForeignKey("sites.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    configs: Mapped[list["ConfigFile"]] = relationship(
        back_populates="device", cascade="all, delete-orphan"
    )

class ConfigFile(Base):
    __tablename__ = "config_files"
    __table_args__ = (UniqueConstraint("device_id", "sha256", name="uq_device_hash"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))
    filename: Mapped[str] = mapped_column(String(255))
    stored_path: Mapped[str] = mapped_column(String(500))
    sha256: Mapped[str] = mapped_column(String(64))
    size: Mapped[int] = mapped_column()
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    device: Mapped[Device] = relationship(back_populates="configs")


# ======================= Templates Types =======================
class TemplateType(Base):
    __tablename__ = "template_types"
    __table_args__ = (UniqueConstraint("company_id", "name", name="uq_company_template_type"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    name: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


#======================== Templates =======================


class Template(Base):
    __tablename__ = "templates"
    __table_args__ = (UniqueConstraint("company_id", "name", name="uq_company_template"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    function_id: Mapped[int] = mapped_column(ForeignKey("dev_functions.id"))
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    first_line: Mapped[str | None] = mapped_column(String(255), nullable=False, default="first_line")
    last_line: Mapped[str | None] = mapped_column(String(255), nullable=False, default="!")
    content: Mapped[str | None] = mapped_column(String(255), nullable=False, default="content")
    criterion_1: Mapped[str | None] = mapped_column(String(255), nullable=True)
    criterion_2: Mapped[str | None] = mapped_column(String(255), nullable=True)
    criterion_3: Mapped[str | None] = mapped_column(String(255), nullable=True)
    cotation: Mapped[int | None] = mapped_column(nullable=False, default=0)
    type_id: Mapped[int] = mapped_column(ForeignKey("template_types.id"))


