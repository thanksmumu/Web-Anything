import json
import sqlite3
from pathlib import Path


BASE = Path(__file__).resolve().parents[1]


def build():
    seed = BASE / 'rail-seed.db'
    with sqlite3.connect(seed.as_uri() + '?mode=rwc', uri=True) as connection:
        connection.execute('create table trains (ordinal integer primary key, service text not null, departure text not null, arrival text not null, duration integer not null, price real not null, available integer not null check (available in (0,1)), origin_station text not null, destination_station text not null)')
        fixtures = json.loads((BASE / 'train-fixtures.json').read_text())
        for ordinal, item in enumerate(fixtures):
            connection.execute('insert into trains values (?,?,?,?,?,?,?,?,?)', (ordinal, item['service'], item['departure'], item['arrival'], item['duration'], item['price'], int(item['available']), item['origin_station'], item['destination_station']))


if __name__ == '__main__':
    build()
