from collections import Counter, defaultdict
from .orders import HEAD_GROUPS
from ..witness import InputError, label, object_fields


def missing_jobs(window):
    candidates = set(window['waiting'])
    groups = {group: 0 for group in HEAD_GROUPS}
    for row in window.get('items', []):
        if row['job'] in candidates:
            groups[row['group']] += 1
    return {'session': window['session'], 'waiting_by_group': groups, 'unclosed': sorted(candidates), 'count': len(candidates)}


def shift_handoff(session, roster, departures, withdrawn=()):
    departed = {row['job']: row for row in departures}
    removed = {row['job'] for row in withdrawn}
    by_group = {group: {'departed': [], 'awaiting': []} for group in HEAD_GROUPS}
    for row in roster:
        if row['job'] in removed:
            continue
        if row['job'] not in departed:
            by_group[row['group']]['awaiting'].append({'job':row['job'],'tile':row['tile']})
        else:
            by_group[row['group']]['departed'].append({'job':row['job'],'tile':row['tile'],
                                                        'scan':departed[row['job']]['scan']})
    return {'session':session['session'], 'survey':session['survey'], 'route':session['route'], 'groups':by_group,
            'withdrawn': sorted(removed)}


def arrivals_from_doc(body):
    object_fields(body, 'arrival sheet', 'session arrivals')
    name = label(body['session'], 'session')
    if not isinstance(body['arrivals'], list) or not 1 <= len(body['arrivals']) <= 128:
        raise InputError('arrival sheet requires 1 to 128 items')
    return name, body['arrivals']


def compare_handoff(history, present):
    groups = ['AB','CD']
    def phases(sheet):
        out = defaultdict(set)
        for group in groups:
            for state, values in sheet['groups'][group].items():
                for row in values:
                    out[group, state].add(row['tile'])
        return out
    earlier, current = phases(history), phases(present)
    return {'before':history['session'],'after':present['session'], 'groups':{
        group:{'new_waiting':sorted(current[group,'awaiting'] - earlier[group,'awaiting']),
               'verified_across':sorted(current[group,'departed'] & earlier[group,'departed']),
               'carried_waiting':sorted(current[group,'awaiting'] & earlier[group,'awaiting'])} for group in groups},
        'withdrawn': {'before': history.get('withdrawn', []), 'after': present.get('withdrawn', [])}}


def repeat_tiles(sheets):
    appearances = Counter()
    for sheet in sheets:
        names = set()
        for branch in sheet['groups'].values():
            for rows in branch.values():
                names.update(row['tile'] for row in rows)
        appearances.update(names)
    return [{'tile':key,'windows':value} for key,value in sorted(appearances.items()) if value > 1]


def group_wait(sheet):
    counts = []
    for group, values in sheet['groups'].items():
        waiting = [item['tile'] for item in values['awaiting']]
        counts.append({'group': group, 'awaiting': len(waiting), 'released': len(values['departed']),
                       'awaiting_tiles': waiting})
    return {'session': sheet['session'], 'counts': counts}


def handoff_unreleased(sheet):
    return [{'group':group, **item} for group, work in sheet['groups'].items()
            for item in work['awaiting']]
