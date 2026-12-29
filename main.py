from nicegui import ui

from ndcc import audit, pages  # noqa: F401  (enregistre les pages)
from ndcc.config import APP_PORT, STORAGE_SECRET
from ndcc.database import init_db
from ndcc.logger import setup_logging
from ndcc.services import bootstrap_admin

setup_logging()
audit.register()
init_db()
bootstrap_admin()

if __name__ in {"__main__", "__mp_main__"}:
    ui.run(
        title="NDCC - Network Devices Configuration Check",
        port=APP_PORT,
        reload=False,
        show=False,
        storage_secret=STORAGE_SECRET,
    )