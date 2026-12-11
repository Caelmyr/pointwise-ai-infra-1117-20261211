from contextlib import closing, contextmanager
import json
import sqlite3


class Conflict(ValueError):
    """The requested work would conflict with persisted work."""


class Absent(ValueError):
    """A record could not be found."""


SCHEMA = ('CREATE TABLE IF NOT EXISTS surveys(id TEXT PRIMARY KEY, body TEXT NOT NULL, report TEXT NOT NULL)',
          'CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, survey TEXT NOT NULL REFERENCES surveys(id), route TEXT NOT NULL, active INTEGER NOT NULL)',
          'CREATE UNIQUE INDEX IF NOT EXISTS active_session ON sessions(active) WHERE active=1',
          'CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, session TEXT NOT NULL REFERENCES sessions(id), tile TEXT NOT NULL, band TEXT NOT NULL, path TEXT NOT NULL, removed INTEGER NOT NULL DEFAULT 0, UNIQUE(session,tile))',
          'CREATE TABLE IF NOT EXISTS scans(id TEXT PRIMARY KEY, job TEXT NOT NULL REFERENCES jobs(id), body TEXT NOT NULL)',
          'CREATE TABLE IF NOT EXISTS releases(job TEXT PRIMARY KEY REFERENCES jobs(id), scan TEXT UNIQUE NOT NULL REFERENCES scans(id), body TEXT NOT NULL)')

REVISION = 3
MIGRATIONS = {1: ('ALTER TABLE jobs ADD COLUMN removed INTEGER NOT NULL DEFAULT 0',),
             2: ('ALTER TABLE jobs ADD COLUMN path TEXT NOT NULL DEFAULT \'inline\'',)}


def json_text(obj):
    return json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(',', ':'))


def need(db, statement, args, message):
    row = db.execute(statement, args).fetchone()
    if row is None:
        raise Absent(message)
    return row


class Archive:
    def __init__(self, path):
        self.path = path

    @contextmanager
    def access(self, *, write=False):
        with closing(sqlite3.connect(self.path, timeout=2, isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA foreign_keys=ON')
            revision, = db.execute('PRAGMA user_version').fetchone()
            if revision == 0:
                db.execute('BEGIN IMMEDIATE')
                for sql in SCHEMA:
                    db.execute(sql)
                db.execute(f'PRAGMA user_version={REVISION}')
                db.commit()
            elif revision in MIGRATIONS:
                db.execute('BEGIN IMMEDIATE')
                for sql in MIGRATIONS[revision]:
                    db.execute(sql)
                db.execute(f'PRAGMA user_version={REVISION}')
                db.commit()
            elif revision != REVISION:
                raise Conflict(f'unsupported archive version {revision}')
            db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            try:
                yield db
            except BaseException:
                db.rollback()
                raise
            else:
                db.commit()

    @staticmethod
    def save_survey(db, survey, diagnosis):
        body = json_text(survey.as_document())
        report = json_text(diagnosis)
        row = db.execute('SELECT body,report FROM surveys WHERE id=?', (survey.name,)).fetchone()
        if row is None:
            db.execute('INSERT INTO surveys VALUES (?,?,?)', (survey.name, body, report))
            return diagnosis
        if row['body'] != body:
            raise Conflict('survey identity already binds another set of tiles')
        return json.loads(row['report'])

    @staticmethod
    def survey(db, name):
        row = need(db, 'SELECT * FROM surveys WHERE id=?', (name,), 'survey not found')
        return json.loads(row['body']), json.loads(row['report'])

    @staticmethod
    def session(db, name):
        row = need(db, 'SELECT * FROM sessions WHERE id=?', (name,), 'session not found')
        return {'session': row['id'], 'survey': row['survey'], 'route': row['route'], 'active': bool(row['active'])}

    @staticmethod
    def job(db, name):
        row = need(db, 'SELECT * FROM jobs WHERE id=?', (name,), 'job not found')
        return {'job': row['id'], 'session': row['session'], 'tile': row['tile'], 'group': row['band'],
                'route': row['path'], 'removed': bool(row['removed'])}

    @staticmethod
    def scan(db, name):
        return json.loads(need(db, 'SELECT body FROM scans WHERE id=?', (name,), 'scan not found')['body'])

    @staticmethod
    def release(db, job):
        row = db.execute('SELECT body FROM releases WHERE job=?', (job,)).fetchone()
        return None if row is None else json.loads(row['body'])
