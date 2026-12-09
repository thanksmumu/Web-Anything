import argparse
import ipaddress
import json
import socket
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from werkzeug.serving import make_server

parser = argparse.ArgumentParser()
parser.add_argument('--port', type=int, default=5002)
parser.add_argument('--stop-file', type=Path, required=True)
parser.add_argument('--identity-file', type=Path)
parser.add_argument('--block-outbound', action='store_true')
arguments = parser.parse_args()
outbound_blocked = False
if arguments.block_outbound:
    def network_boundary(event, values):
        if event in ('socket.connect', 'socket.sendto', 'socket.getaddrinfo'):
            host = values[1][0] if event != 'socket.getaddrinfo' else values[0]
            try:
                allowed = ipaddress.ip_address(host).is_loopback
            except ValueError:
                allowed = host == 'localhost'
            if not allowed:
                raise PermissionError('Isolated synthetic check forbids outbound network')
    sys.addaudithook(network_boundary)
    try:
        with socket.socket() as probe:
            probe.connect(('198.51.100.1', 443))
    except PermissionError:
        outbound_blocked = True
from app import app

if arguments.identity_file:
    import app as application
    import search_history
    databases = []
    for module in (application, search_history):
        with module.sqlite3.connect(module.DB) as connection:
            opened_path = Path(connection.execute('pragma database_list').fetchone()[2]).resolve()
        databases.append({'runtime': str(module.DB.resolve()), 'sqlite_path_matches': opened_path == module.DB.resolve(), 'device': module.DB.stat().st_dev, 'inode': module.DB.stat().st_ino})
    arguments.identity_file.write_text(json.dumps({'app_base': str(BASE), 'databases': databases, 'outbound_blocked': outbound_blocked}))
server = make_server('127.0.0.1', arguments.port, app)
server.timeout = 0.25
try:
    while not arguments.stop_file.exists():
        server.handle_request()
finally:
    server.server_close()
