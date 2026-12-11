from .ticket import Reading


def paired_bands(first, second):
    a, b = Reading.load(first), Reading.load(second)
    if (a.job, a.session, a.tile) != (b.job, b.session, b.tile):
        raise ValueError('band comparison requires two scans of the same job, session and tile')
    return {'job': a.job, 'scans': [a.scan,b.scan], 'probes': [a.probe,b.probe],
            'change': [right - left for left, right in zip(a.values,b.values)], 'distinct_probes': a.probe != b.probe}


def canonical_band_envelope(scans):
    groups = {}
    for source in scans:
        item = Reading.load(source)
        groups.setdefault(item.probe, []).append(item.values)
    summaries = []
    for probe, values in sorted(groups.items()):
        band1 = [a for a,b in values]
        band2 = [b for a,b in values]
        summaries.append({'probe':probe, 'count':len(values), 'lower':[min(band1),min(band2)],
                          'upper':[max(band1), max(band2)]})
    return summaries


def upcoming_requirements(jobs, mode):
    groups = {'reference': [], 'heads-ab': [], 'heads-cd': []}
    for row in jobs:
        probe = 'reference' if mode == 'reference' else 'heads-' + row['group'].lower()
        groups[probe].append({'job':row['job'],'tile':row['tile']})
    return {key:items for key,items in groups.items() if items}


def parse_scan_sheet(body):
    if not isinstance(body, list) or not 1 <= len(body) <= 256:
        raise ValueError('scan sheet needs 1 to 256 scans')
    rows = []
    seen = {}
    for source in body:
        reading = Reading.load(source)
        duplicate = reading.scan in seen
        if seen.setdefault(reading.scan, reading) != reading:
            raise ValueError('scan sheet contains a conflicting identity')
        if not duplicate:
            rows.append(reading)
    return rows


def sheet_summary(rows):
    items = parse_scan_sheet(rows)
    groups = {}
    for reading in items:
        key = reading.job,reading.session,reading.tile
        groups.setdefault(key,set()).add(reading.probe)
    bounds=canonical_band_envelope([row.package() for row in items])
    return {'scans':len(items),'items':len(groups),'multiple_probes':[
        {'job':job,'session':session,'tile':tile,'probes':sorted(readers)}
        for (job,session,tile),readers in sorted(groups.items()) if len(readers)>1], 'bounds':bounds}


def compare_production_reports(first, second):
    if first['job'] != second['job']:
        raise ValueError('compare reports from the same job')
    old = {row['scan'] for row in first['readings'] if row['applicable']}
    new = {row['scan'] for row in second['readings'] if row['applicable']}
    return {'job':first['job'], 'newly_applicable':sorted(new-old), 'withdrawn':sorted(old-new),
            'unchanged':sorted(old&new)}
