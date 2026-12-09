#!/usr/bin/env python3
"""Declarative Wave 2 SQLite seed fragment for corporate inquiries.

Exports idempotent ``apply_seed(conn: sqlite3.Connection) -> None``.
Creates only the ``corporate_inquiries`` table and inserts a single baseline
enterprise consultation record without touching any Wave 1 tables.
"""

from __future__ import annotations

import sqlite3

SEED_INQUIRIES = [
    (
        '华东智造科技股份有限公司',
        '陈志远',
        '13816209508',
        '500-2000人',
        '差标超标管控难',
        '2026-11-02 14:30',
    ),
]


def apply_seed(conn: sqlite3.Connection) -> None:
    """Idempotently create and seed the ``corporate_inquiries`` table."""
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS corporate_inquiries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT NOT NULL,
            contact_name TEXT NOT NULL,
            phone TEXT NOT NULL,
            scale TEXT NOT NULL,
            pain_point TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    for company_name, contact_name, phone, scale, pain_point, created_at in SEED_INQUIRIES:
        exists = cur.execute(
            """
            SELECT 1 FROM corporate_inquiries
            WHERE company_name = ? AND phone = ? AND created_at = ?
            LIMIT 1
            """,
            (company_name, phone, created_at),
        ).fetchone()
        if not exists:
            cur.execute(
                """
                INSERT INTO corporate_inquiries
                    (company_name, contact_name, phone, scale, pain_point, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (company_name, contact_name, phone, scale, pain_point, created_at),
            )
    conn.commit()
