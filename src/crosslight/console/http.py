from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import sqlite3
from urllib.parse import parse_qs, urlsplit
from .station import Station
from ..ledger import Absent, Conflict
from ..witness import InputError, MAX_BODY, decode_document

POST = {'/api/diagnose':'diagnose','/api/plan':'plan','/api/queue':'queue','/api/scans':'read_scan','/api/preview':'preview','/api/dispatch':'dispatch','/api/amend':'amend'}
GET = {'/api/session':('session','session'),'/api/receipt':('receipt','job'),'/api/scan-audit':('scan_audit','job'),
       '/api/signals':('review_signals','survey'),'/api/quality':('quality','survey'),'/api/handoff':('handoff','session')}


def argument(query, key):
    values = parse_qs(query, keep_blank_values=True, errors='strict', max_num_fields=5)
    if values.keys() != {key} or len(values[key]) != 1:
        raise InputError(f'request requires a single {key} query parameter')
    return values[key][0]


def read_station(station, path, query):
    if path == '/healthz':
        return HTTPStatus.OK, {'status':'ok','service':'crosslight'}
    if path == '/routes':
        return HTTPStatus.OK, {'get':[*GET,'/api/status'],'post':[*POST,'/api/out','/api/close']}
    if path == '/api/status':
        return HTTPStatus.OK, station.status()
    if path in GET:
        operation, key = GET[path]
        return HTTPStatus.OK, getattr(station,operation)(argument(query,key))
    return HTTPStatus.NOT_FOUND, {'error':'unknown route'}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def body(self):
        lengths = self.headers.get_all('Content-Length', [])
        if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit() or len(lengths[0]) > 7:
            raise InputError('request requires one decimal Content-Length header')
        size = int(lengths[0])
        if not 1 <= size <= MAX_BODY or self.headers.get_content_type() != 'application/json':
            raise InputError('request requires a JSON body up to 4 MiB')
        return decode_document(self.rfile.read(size))

    def change(self,path):
        station = self.server.station
        if path in POST:
            status = HTTPStatus.CREATED if path in ('/api/queue','/api/plan','/api/dispatch','/api/amend') else HTTPStatus.OK
            return status, getattr(station, POST[path])(self.body())
        if path in ('/api/out','/api/close'):
            body = self.body()
            keys = {'job','scan'} if path == '/api/out' else {'session'}
            if not isinstance(body,dict) or body.keys() != keys:
                raise InputError('invalid gate request fields')
            data = station.out(body['job'],body['scan']) if path == '/api/out' else station.close(body['session'])
            return HTTPStatus.OK, data
        return HTTPStatus.NOT_FOUND, {'error':'unknown route'}

    def dispatch(self, method):
        try:
            target = urlsplit(self.path)
            if method == 'GET':
                status, result = read_station(self.server.station,target.path,target.query)
            else:
                status, result = self.change(target.path)
        except Absent as error:
            status, result = HTTPStatus.NOT_FOUND, {'error':str(error)}
        except Conflict as error:
            status, result = HTTPStatus.CONFLICT, {'error':str(error)}
        except ValueError as error:
            status, result = HTTPStatus.BAD_REQUEST, {'error':str(error)}
        except (sqlite3.Error,OSError):
            status, result = HTTPStatus.SERVICE_UNAVAILABLE, {'error':'line archive unavailable'}
        payload = json.dumps(result,ensure_ascii=True).encode('ascii')
        self.send_response(status.value)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        self.dispatch('GET')

    def do_POST(self):
        self.dispatch('POST')


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self,address,path):
        self.station = Station(path)
        super().__init__(address,Handler)


def serve(host,port,path):
    with Server((host,port),path) as server:
        try:
            server.serve_forever(poll_interval=0.05)
        except KeyboardInterrupt:
            return
