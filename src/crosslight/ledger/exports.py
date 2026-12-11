from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import NamedTemporaryFile
from .archive import Conflict, json_text
from .records import jobs, releases, verify


def scan_payloads(db, name):
    return [json.loads(row['body']) for row in db.execute('''SELECT z.body FROM scans z JOIN jobs j ON j.id=z.job
                 WHERE j.session=? ORDER BY z.id''', (name,))]


def tallies(db):
    return [{'survey':row['id'], 'sessions':row['windows'], 'status':json.loads(row['report'])['status']}
            for row in db.execute('''SELECT u.id,u.report,count(s.id) AS windows FROM surveys u
                               LEFT JOIN sessions s ON s.survey=u.id GROUP BY u.id ORDER BY u.id''')]


def window_export(archive, name, db):
    session = archive.session(db, name)
    source, diagnosis = archive.survey(db, session['survey'])
    roster = jobs(db, name)
    return {'session':session, 'diagnosis':diagnosis, 'witness_count':len(source['readings']),
            'jobs':[row for row in roster if not row['removed']],'scans':scan_payloads(db,name),
            'releases':releases(db,name),'withdrawn':[row for row in roster if row['removed']]}


def save_export(path, payload):
    target = Path(path)
    pending = None
    try:
        with NamedTemporaryFile(dir=target.parent,prefix='.shift-',delete=False, mode='w', encoding='utf-8') as output:
            pending = Path(output.name)
            output.write(json_text(payload) + '\n')
        pending.replace(target)
    finally:
        if pending:
            pending.unlink(missing_ok=True)
    return {'path':str(target), 'bytes':target.stat().st_size}


def backup(archive, path):
    target = Path(path)
    if target.resolve() == Path(archive.path).resolve() or target.exists():
        raise Conflict('backup requires an unused separate database path')
    pending = None
    try:
        with NamedTemporaryFile(dir=target.parent,prefix='.archive-',delete=False) as file:
            pending = Path(file.name)
        with closing(sqlite3.connect(archive.path, timeout=2)) as source:
            with closing(sqlite3.connect(pending)) as destination:
                source.backup(destination)
                destination.row_factory = sqlite3.Row
                result = verify(destination)
        pending.replace(target)
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)
    return {**result, 'bytes':target.stat().st_size}
