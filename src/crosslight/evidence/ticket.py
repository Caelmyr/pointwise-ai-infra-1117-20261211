from dataclasses import dataclass
from ..witness import InputError, label, integer, object_fields

PROBES = ('heads-ab', 'heads-cd', 'reference')


class EvidenceError(ValueError):
    """A scan does not apply to the release request."""


@dataclass(frozen=True, slots=True)
class Reading:
    scan: str
    job: str
    session: str
    tile: str
    probe: str
    values: tuple

    @classmethod
    def load(cls, body):
        object_fields(body, 'scanner reading', 'scan job session tile probe values')
        if body['probe'] not in PROBES:
            raise InputError('unknown scan probe')
        values = body['values']
        if not isinstance(values, list) or len(values) != 2:
            raise InputError('scan requires two measured bands')
        tags = [label(body[field], field) for field in ('scan', 'job', 'session', 'tile')]
        return cls(*tags, body['probe'], tuple(integer(v, 'band', 0, 10000) for v in values))

    def package(self):
        return {'scan': self.scan, 'job': self.job, 'session': self.session, 'tile': self.tile,
                'probe': self.probe, 'values': list(self.values)}


def required_probe(job, session):
    """The probe this item's own shift path requires.

    A direct gate uses only that group's heads.  A serial reference rescan uses
    only the independent reference probe.  The route is frozen on the job, so a
    later shift cannot reinterpret an old scan under a different path.
    """
    route = job.get('route') or session['route']
    return 'reference' if route == 'reference' else 'heads-' + job['group'].lower()


def authorize(job, session, scan):
    if scan.job != job['job'] or scan.tile != job['tile'] or scan.session != session['session']:
        raise EvidenceError('scan does not match the reserved item and session')
    if job.get('removed'):
        raise EvidenceError('the item has been withdrawn from this shift')
    if any(value < 1000 or value > 9000 for value in scan.values):
        raise EvidenceError('scanned bands are outside production release limits')
    expected = required_probe(job, session)
    if scan.probe != expected:
        raise EvidenceError(f'scan probe {scan.probe} is not the {expected} probe this path requires')
    return {'expected_probe': expected, 'probe': scan.probe,
            'spread': abs(scan.values[0] - scan.values[1])}
