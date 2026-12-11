import json
from .archive import Absent


def jobs(db, name, *, live=False):
    rows = db.execute('SELECT * FROM jobs WHERE session=? ORDER BY id', (name,))
    return [{'job': row['id'], 'session': row['session'], 'tile': row['tile'], 'group': row['band'],
             'route': row['path'], 'removed': bool(row['removed'])} for row in rows
            if not live or not row['removed']]


def jobs_withdrawn(db, name):
    rows = db.execute('SELECT * FROM jobs WHERE session=? AND removed=1 ORDER BY id', (name,))
    return [{'job': row['id'], 'session': row['session'], 'tile': row['tile'], 'group': row['band'],
             'route': row['path'], 'removed': True} for row in rows]


def scans(db, job):
    return [json.loads(row['body']) for row in db.execute('SELECT body FROM scans WHERE job=? ORDER BY id', (job,))]


def releases(db, session):
    return [json.loads(row['body']) for row in db.execute('''SELECT r.body FROM releases r JOIN jobs j ON j.id=r.job
                 WHERE j.session=? ORDER BY j.id''', (session,))]


def sessions(db):
    stmt = '''SELECT s.id,s.route,s.survey,s.active,count(j.id) AS total,count(r.job) AS departed
              FROM sessions s LEFT JOIN jobs j ON j.session=s.id LEFT JOIN releases r ON r.job=j.id
              GROUP BY s.id ORDER BY s.active DESC,s.id'''
    return [{'session': row['id'], 'route': row['route'], 'survey': row['survey'], 'active': bool(row['active']),
             'jobs': row['total'], 'departed': row['departed']} for row in db.execute(stmt)]


def scan_sessions(db, survey):
    if db.execute('SELECT id FROM surveys WHERE id=?', (survey,)).fetchone() is None:
        raise Absent('survey not found')
    return [row['id'] for row in db.execute('SELECT id FROM sessions WHERE survey=? ORDER BY id', (survey,))]


def verify(db):
    status, = db.execute('PRAGMA quick_check').fetchone()
    if status != 'ok' or db.execute('PRAGMA foreign_key_check').fetchone() is not None:
        raise ValueError('line archive failed integrity verification')
    counts = db.execute('''SELECT (SELECT count(*) FROM surveys) AS surveys,
                            (SELECT count(*) FROM sessions) AS sessions, (SELECT count(*) FROM jobs) AS jobs,
                            (SELECT count(*) FROM scans) AS scans,(SELECT count(*) FROM releases) AS releases''').fetchone()
    return dict(counts)
