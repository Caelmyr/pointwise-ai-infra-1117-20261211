import sqlite3
from pathlib import Path
from ..evidence import Reading, authorize, canonical_band_envelope, classify_receipts, inspect, paired_bands, summary, trace_departure, upcoming_requirements
from ..ledger import Absent, Archive, Conflict, backup, jobs, json_text, releases, save_export, scan_sessions, scans, sessions, tallies, verify, window_export
from ..signals import band_sensitivity, channel_agreement, compare_signals, diagnose, fit_differences, gains_report, repeatability, residual, scatter_report, signal_review
from ..witness import Survey, compare_coverage, coverage, label, object_fields, range_check, trace_tile
from ..workpieces import Arrival, HEAD_GROUPS, ORDER_LIMITS, SessionRequest, arrivals_from_doc, choose_route, compare_handoff, dispatch_form, group_wait, handoff_unreleased, lane_report, queue_preview, shift_handoff


class Station:
    def __init__(self, path):
        self.archive = Archive(path)

    def diagnose(self, body):
        observe = Survey.load(body)
        result = diagnose(observe)
        with self.archive.access(write=True) as db:
            return self.archive.save_survey(db, observe, result)

    def plan(self, body):
        request = SessionRequest.load(body)
        with self.archive.access(write=True) as db:
            _, report = self.archive.survey(db, request.survey)
            if report['status'] == 'insufficient':
                raise Conflict('survey cannot authorize a session')
            existing = db.execute('SELECT id FROM sessions WHERE id=?', (request.name,)).fetchone()
            if existing is None:
                if db.execute('SELECT id FROM sessions WHERE active=1').fetchone() is not None:
                    raise Conflict('close the active session before changing the gate')
                db.execute('INSERT INTO sessions VALUES (?,?,?,1)', (request.name, request.survey, request.route))
            record = self.archive.session(db, request.name)
            if (record['survey'], record['route']) != (request.survey, request.route):
                raise Conflict('session already has a frozen route')
            return {**record, 'capacity': ORDER_LIMITS[request.route]}

    def queue(self, body):
        entry = Arrival.load(body)
        with self.archive.access(write=True) as db:
            session = self.archive.session(db, entry.session)
            _, report = self.archive.survey(db, session['survey'])
            prior = db.execute('SELECT id FROM jobs WHERE id=?', (entry.job,)).fetchone()
            if prior is not None:
                old = self.archive.job(db, entry.job)
                if old != entry.portable():
                    raise Conflict('job identity already used for another tile')
                return old
            if not session['active']:
                raise Conflict('session is closed')
            if session['route'] == 'inline' and HEAD_GROUPS[entry.group].intersection(report['heads_on_hold']):
                raise Conflict(f'{entry.group} has no direct clearance')
            count, = db.execute('SELECT count(*) FROM jobs WHERE session=?', (entry.session,)).fetchone()
            if count >= ORDER_LIMITS[session['route']]:
                raise Conflict('session has no remaining pass slots')
            try:
                db.execute('INSERT INTO jobs VALUES (?,?,?,?)', (entry.job, entry.session, entry.tile, entry.group))
            except sqlite3.IntegrityError as error:
                raise Conflict('tile is already in the session') from error
            return entry.portable()

    def read_scan(self, body):
        scan = Reading.load(body)
        raw = json_text(scan.package())
        with self.archive.access(write=True) as db:
            job = self.archive.job(db, scan.job)
            if (scan.session, scan.tile) != (job['session'], job['tile']):
                raise Conflict('scan has a different item or session')
            prior = db.execute('SELECT body FROM scans WHERE id=?', (scan.scan,)).fetchone()
            if prior is not None:
                if prior['body'] != raw:
                    raise Conflict('scan identity already refers to another result')
            else:
                db.execute('INSERT INTO scans VALUES (?,?,?)', (scan.scan, scan.job, raw))
            return scan.package()

    def out(self, job, proof):
        label(job, 'job')
        label(proof, 'scan')
        with self.archive.access(write=True) as db:
            prior = self.archive.release(db, job)
            if prior is not None:
                if prior['scan'] != proof:
                    raise Conflict('item has already departed under another scan')
                return prior
            queued = self.archive.job(db, job)
            session = self.archive.session(db, queued['session'])
            if not session['active']:
                raise Conflict('session is closed')
            measure = Reading.load(self.archive.scan(db, proof))
            result = authorize(queued, session, measure)
            receipt = {**queued, 'scan': proof, 'route': session['route'], 'survey': session['survey'],
                       'departed': True, **result}
            db.execute('INSERT INTO releases VALUES (?,?,?)', (job, proof, json_text(receipt)))
            return receipt

    def close(self, name):
        label(name, 'session')
        with self.archive.access(write=True) as db:
            session = self.archive.session(db, name)
            db.execute('UPDATE sessions SET active=0 WHERE id=?', (name,))
            return {**session, 'active': False}

    def receipt(self, job):
        label(job, 'job')
        with self.archive.access() as db:
            record = self.archive.release(db, job)
            if record is None:
                raise Absent('no departure for this job')
            return record

    def survey(self, name):
        label(name, 'survey')
        with self.archive.access() as db:
            raw, _ = self.archive.survey(db, name)
            return Survey.load(raw)

    def quality(self, name):
        survey = self.survey(name)
        return {**coverage(survey), 'raw_ranges': range_check(survey)}

    def drift(self, older, newer):
        first, second = self.survey(older), self.survey(newer)
        return {**compare_signals(first, second), 'coverage': compare_coverage(first, second)}

    def witness(self, name, tile):
        return trace_tile(self.survey(name), tile)

    def head(self, name, head):
        return repeatability(self.survey(name), head)

    def review_signals(self, name):
        result = signal_review(self.survey(name))
        return {**result, 'cross_review': residual(result)}

    def session(self, name):
        label(name, 'session')
        with self.archive.access() as db:
            session = self.archive.session(db, name)
            _, diagnosis = self.archive.survey(db, session['survey'])
            return lane_report(session, diagnosis, jobs(db, name), releases(db, name))

    def status(self):
        with self.archive.access() as db:
            return {'sessions': sessions(db)}

    def previews(self, name, arrivals):
        return queue_preview(self.session(name), arrivals)

    def scan_audit(self, name):
        label(name, 'job')
        with self.archive.access() as db:
            job = self.archive.job(db, name)
            session = self.archive.session(db, job['session'])
            proof = scans(db, name)
            receipt = self.archive.release(db, name)
            result = inspect(job, session, proof)
            return {**result, 'scan_summary': summary(proof),
                    'departure': trace_departure(receipt, proof) if receipt else None}

    def audit_session(self, name):
        label(name, 'session')
        with self.archive.access() as db:
            session = self.archive.session(db, name)
            return {**session, **classify_receipts(releases(db, name))}

    def usage(self, name):
        label(name, 'survey')
        with self.archive.access() as db:
            return {'survey': name, 'sessions': scan_sessions(db, name)}

    def verify(self):
        with self.archive.access() as db:
            return verify(db)

    def calibrations(self):
        with self.archive.access() as db:
            return {'surveys':tallies(db)}

    def copy(self, path):
        with self.archive.access():
            pass
        return backup(self.archive, path)

    def export(self, name, filename=None):
        label(name, 'session')
        with self.archive.access() as db:
            data = window_export(self.archive, name, db)
        if filename is None:
            return data
        if Path(filename).resolve() == Path(self.archive.path).resolve():
            raise Conflict('export requires a path distinct from the archive')
        return {'session':name, **save_export(filename,data)}

    def handoff(self, name):
        data = self.export(name)
        return shift_handoff(data['session'], data['jobs'], data['releases'])

    def handoff_compare(self, before, after):
        return compare_handoff(self.handoff(before),self.handoff(after))

    def compare_scans(self, first, second):
        with self.archive.access() as db:
            return paired_bands(self.archive.scan(db,first),self.archive.scan(db,second))

    def scan_envelopes(self, name):
        data=self.export(name)
        return {'session':name,'instruments':canonical_band_envelope(data['scans'])}

    def preview(self, document):
        name, arrivals=arrivals_from_doc(document)
        return self.previews(name, arrivals)

    def laboratory(self, name):
        data=self.export(name)
        departed={row['job'] for row in data['releases']}
        todo=[row for row in data['jobs'] if row['job'] not in departed]
        return {'session':name,'outstanding':upcoming_requirements(todo,data['session']['route'])}

    def head_delta(self, name, first, second):
        return {'survey':name, **fit_differences(self.survey(name),first,second)}

    def gains(self, name):
        return gains_report(self.survey(name))

    def groups(self,name):
        data = self.handoff(name)
        return {**group_wait(data), 'unreleased': handoff_unreleased(data)}

    def scatter(self,name):
        return scatter_report(self.survey(name))

    def zero_review(self, body):
        object_fields(body,'zero review','survey head shifts')
        return band_sensitivity(self.survey(body['survey']),body['head'],body['shifts'])

    def agreement(self, name, group):
        return channel_agreement(self.survey(name),group)


    def dispatch(self, body):
        request = dispatch_form(body)
        with self.archive.access() as db:
            _, report = self.archive.survey(db, request['survey'])
        route = choose_route(report, request['arrivals'])
        issued = self.plan({'session':request['session'], 'survey':request['survey'], 'route':route})
        preview = self.previews(issued['session'],request['arrivals'])
        return {'assignment':issued,'intake':preview}
