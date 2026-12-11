from collections import Counter
from .ticket import EvidenceError, Reading, authorize


def expected(job, session):
    if session['route'] == 'reference':
        return 'reference'
    return 'heads-' + job['group'].lower()


def inspect(job, session, candidates):
    rows = []
    for raw in candidates:
        reading = Reading.load(raw)
        try:
            diagnostic = authorize(job, session, reading)
        except EvidenceError as error:
            rows.append({'scan': reading.scan, 'applicable': False, 'note': str(error)})
        else:
            agrees = diagnostic['expected_probe'] == reading.probe
            rows.append({'scan': reading.scan, 'applicable': agrees, 'spread': diagnostic['spread'],
                         'probe': reading.probe, 'note': None if agrees else 'unexpected scanner'})
    return {'job': job['job'], 'expected_probe': expected(job, session), 'readings': rows}


def classify_receipts(releases):
    out = {'matched': [], 'unexpected_probe': [], 'duplicates': []}
    consumed = set()
    for receipt in releases:
        if receipt['scan'] in consumed:
            out['duplicates'].append(receipt['job'])
            continue
        consumed.add(receipt['scan'])
        key = 'matched' if expected(receipt, receipt) == receipt['probe'] else 'unexpected_probe'
        out[key].append(receipt['job'])
    return out


def summary(scans):
    instruments = Counter()
    spreads = []
    for source in scans:
        row = Reading.load(source)
        instruments[row.probe] += 1
        spreads.append(abs(row.values[0] - row.values[1]))
    return {'scans': len(spreads), 'per_probe': dict(sorted(instruments.items())),
            'smallest_spread': min(spreads, default=None), 'largest_spread': max(spreads, default=None)}


def trace_departure(receipt, scans):
    bound = [row for row in scans if row['scan'] == receipt['scan']]
    alternatives = sorted(row['scan'] for row in scans if row['scan'] != receipt['scan'])
    wanted = expected(receipt, receipt)
    if len(bound) != 1 or bound[0]['job'] != receipt['job']:
        return {'job': receipt['job'], 'expected': wanted, 'verified': False, 'unconsumed': alternatives}
    proof = Reading.load(bound[0])
    verified = (proof.tile == receipt['tile'] and proof.session == receipt['session'] and
                proof.probe == wanted and proof.probe == receipt['probe'])
    return {'job': receipt['job'], 'expected': wanted, 'verified': verified, 'scan': proof.package(),
            'unconsumed': alternatives}
