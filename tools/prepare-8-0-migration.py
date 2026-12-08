"""Identify the 046→061 migration inputs and generate a read-only prerequisite query."""

import argparse
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
FROM = 46
TO = 61


def migrations():
    files = sorted((ROOT / "database/migrations").glob("*.sql"))
    if len(files) != TO or any(
        not re.fullmatch(f"{number:03d}_[a-z0-9_]+[.]sql", file.name)
        for number, file in enumerate(files, 1)
    ):
        raise ValueError(f"Expected one ordered migration for each version through {TO:03d}")
    return files


def prerequisite_query(files):
    ledger = ", ".join("'" + file.name + "'" for file in files[:FROM])
    return f"""SELECT jsonb_build_object(
    'database_expected', current_database() = 'socialmei_candidate040_20261114',
    'postgres_major_17', current_setting('server_version_num')::int / 10000 = 17,
    'read_only', current_setting('transaction_read_only') = 'on',
    'ledger_matches_046', (
        SELECT array_agg(version::text ORDER BY version)
        FROM socialmei.schema_migrations
    ) = ARRAY[{ledger}]::text[],
    'finance_amounts_fit_051', NOT EXISTS (
        SELECT 1 FROM socialmei.crm_financeiro WHERE valor < 0
    ),
    'stock_fits_055', NOT EXISTS (
        SELECT 1 FROM socialmei.crm_produtos WHERE estoque < 0
    ),
    'new_finance_table_absent',
        to_regclass('socialmei.crm_financeiro_liquidacoes') IS NULL,
    'new_agenda_table_absent',
        to_regclass('socialmei.agenda_appointment_reminder_preferences') IS NULL
) AS preflight;"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("format", choices=("sql", "manifest"))
    args = parser.parse_args()
    files = migrations()
    if args.format == "sql":
        print(prerequisite_query(files))
    else:
        print(json.dumps({
            "from": FROM,
            "to": TO,
            "files": [{"name": file.name, "sha256": hashlib.sha256(file.read_bytes()).hexdigest()}
                      for file in files[FROM:]],
            "writes_authorized": False,
        }, indent=2))


if __name__ == "__main__":
    main()
