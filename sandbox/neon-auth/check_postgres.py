"""Sonda SQL por HTTPS para entornos que solo permiten tráfico web saliente."""
import os
from urllib.parse import urlsplit

import httpx


def main():
    dsn = os.environ["DATABASE_URL"]
    host = urlsplit(dsn).hostname
    if not host or not host.endswith(".neon.tech"):
        raise ValueError("Se requiere el host de Neon del sandbox")
    response = httpx.post(
        f"https://{host}/sql",
        headers={"Neon-Connection-String": dsn},
        json={"query": "SELECT current_database() AS db, 1 AS ok", "params": []},
        timeout=20,
    )
    response.raise_for_status()
    row, = response.json()["rows"]
    if str(row["ok"]) != "1":
        raise RuntimeError("Respuesta SQL inesperada")
    print(f"Postgres: database={row['db']} SELECT 1={row['ok']}")


if __name__ == "__main__":
    main()
