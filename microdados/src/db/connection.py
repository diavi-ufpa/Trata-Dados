from __future__ import annotations

import os
from typing import Any

from dotenv import load_dotenv


load_dotenv()


def get_connection() -> Any:
    database_url = os.getenv("MICRODADOS_DATABASE_URL", "").strip()
    if not database_url:
        raise RuntimeError("Defina MICRODADOS_DATABASE_URL no ambiente ou no .env.")
    import psycopg2

    return psycopg2.connect(database_url)
