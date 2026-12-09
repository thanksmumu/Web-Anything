#!/usr/bin/env python3
"""Unified reproducible SQLite seed builder for sites/ctrip (Wave 1 + Wave 2A/2B/2C).

Builds seed.db from Wave 1 base tables + all 3 Wave 2 declarative seed fragments
and syncs instance.db byte-identically using only relative paths.
"""

from __future__ import annotations

import shutil
import sqlite3
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

SEED = BASE / 'seed.db'
DB = BASE / 'instance.db'


def build() -> None:
    from tools.build_wave1_seed import build as build_wave1
    from tools.seed_wave2_commerce import apply_seed as apply_commerce
    from tools.seed_wave2_content import apply_seed as apply_content
    from tools.seed_wave2_corporate import apply_seed as apply_corporate
    from tools.seed_mobile_extras import apply_seed as apply_mobile

    build_wave1()
    conn = sqlite3.connect(SEED)
    try:
        apply_commerce(conn)
        apply_content(conn)
        apply_corporate(conn)
        apply_mobile(conn)
        conn.commit()
    finally:
        conn.close()
    shutil.copyfile(SEED, DB)


if __name__ == '__main__':
    build()
    conn = sqlite3.connect(SEED)
    tables = [
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
    ]
    summary = {t: conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}
    conn.close()
    print('Unified seed.db built & synced to instance.db:', summary)
