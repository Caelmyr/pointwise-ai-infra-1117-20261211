from collections import Counter
from .survey import HEADS, InputError, label


def coverage(survey):
    missing = {head: [] for head in HEADS}
    masked = []
    complete = []
    for tile in survey.tiles:
        if not tile.clear:
            masked.append(tile.tile)
        elif tile.usable:
            complete.append(tile.tile)
        else:
            for head in missing.keys() - dict(tile.readings).keys():
                missing[head].append(tile.tile)
    return {'survey': survey.name, 'received': survey.received, 'unique': len(survey.tiles),
            'masked': masked, 'complete': complete, 'missing': {head: values for head, values in missing.items() if values}}


def compare_coverage(first, second):
    a = {tile.tile: tile for tile in first.tiles}
    b = {tile.tile: tile for tile in second.tiles}
    same_support = []
    changed = []
    for name in sorted(a.keys() & b.keys()):
        if a[name].usable and b[name].usable:
            same_support.append(name)
        if a[name] != b[name]:
            changed.append(name)
    return {'before': first.name, 'after': second.name, 'removed': sorted(a.keys() - b.keys()),
            'added': sorted(b.keys() - a.keys()), 'joint_complete': same_support, 'changed': changed}


def trace_tile(survey, identity):
    label(identity, 'tile')
    for tile in survey.tiles:
        if tile.tile == identity:
            doc = tile.as_document()
            missing = [head for head in HEADS if head not in doc['heads']]
            return {'survey': survey.name, **doc, 'missing': missing, 'usable': tile.usable}
    raise InputError('witness tile was not observed')


def range_check(survey):
    """Compact raw extrema report for the calibration technician."""
    low, high = {}, {}
    counts = Counter()
    for tile in survey.tiles:
        if not tile.clear:
            continue
        for head, reading in tile.readings:
            low[head] = min(low.get(head, reading), reading)
            high[head] = max(high.get(head, reading), reading)
            counts[head] += 1
    return [{'head': head, 'count': counts[head], 'min': low.get(head), 'max': high.get(head)} for head in HEADS]
