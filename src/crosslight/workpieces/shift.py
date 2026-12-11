from collections import Counter
from .orders import HEAD_GROUPS, ORDER_LIMITS
from ..witness import InputError, label, object_fields


def check_group(group):
    if not isinstance(group, str) or group not in HEAD_GROUPS:
        raise InputError('group must be AB or CD')
    return group


def queue_allowed(route, blocked):
    return [group for group, heads in HEAD_GROUPS.items() if route == 'reference' or not heads.intersection(blocked)]


def lane_report(session, diagnosis, items, departed):
    count = Counter(job['group'] for job in items)
    released = {entry['job'] for entry in departed}
    remain = ORDER_LIMITS[session['route']] - len(items)
    return {**session, 'remaining': remain, 'eligible_groups': queue_allowed(session['route'], diagnosis['heads_on_hold']),
            'groups': {group: count[group] for group in HEAD_GROUPS}, 'departed': len(released),
            'waiting': [job['job'] for job in items if job['job'] not in released]}


def dispatch_changes(first, second):
    before = set(queue_allowed(first['route'], first['heads_on_hold']))
    after = set(queue_allowed(second['route'], second['heads_on_hold']))
    return {'no_longer_admitted': sorted(before - after), 'newly_admitted': sorted(after - before),
            'capacity_change': ORDER_LIMITS[second['route']] - ORDER_LIMITS[first['route']]}


def as_label(job):
    return {key: job[key] for key in ('job','session','tile','group')}


def queue_preview(window, jobs):
    if not isinstance(jobs, list) or not 1 <= len(jobs) <= 128:
        raise InputError('preview requires 1 to 128 arrivals')
    entries = []
    seen = set()
    for value in jobs:
        object_fields(value, 'arrival preview', 'tile group')
        name = label(value['tile'], 'tile')
        if name in seen:
            raise InputError('preview tile names must be unique')
        seen.add(name)
        entries.append((name, check_group(value['group'])))
    free = max(0, window['remaining']) if window['active'] else 0
    rows = []
    for tile, group in entries:
        if group not in window['eligible_groups']:
            status = 'group on hold'
        elif not free:
            status = 'no pass slot'
        else:
            status = 'can queue'
            free -= 1
        rows.append({'tile': tile, 'group': group, 'status': status})
    return {'session': window['session'], 'remaining_after': free, 'arrivals': rows}



def choose_route(report, arrivals):
    allowed = queue_allowed('inline', report['heads_on_hold'])
    return 'inline' if any(item['group'] in allowed for item in arrivals) else 'reference'


def dispatch_form(document):
    object_fields(document, 'dispatch', 'session survey arrivals')
    label(document['survey'], 'survey')
    label(document['session'], 'session')
    queue_preview({'session':document['session'], 'active':True, 'remaining':0,
                   'eligible_groups':list(HEAD_GROUPS)}, document['arrivals'])
    return document
