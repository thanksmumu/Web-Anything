import sqlite3
from pathlib import Path


SEED = Path(__file__).resolve().parent / 'rail-seed.db'


def entries():
    with sqlite3.connect(SEED.as_uri() + '?mode=ro', uri=True) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute('select service, departure, arrival, duration, price, available, origin_station, destination_station from trains order by ordinal')
        return [dict(row, available=bool(row['available'])) for row in rows]
