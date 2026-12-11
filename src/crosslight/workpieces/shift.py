from collections import Counter
from .orders import HEAD_GROUPS, ORDER_LIMITS
from ..witness import InputError, label, object_fields

# Where the same arrivals can run on either gate, the shift has to choose
# between two real goals.  The site has not ranked them, so the choice is made
# explicit here and in the dispatch receipt:
#
#   throughput  keep the cleared group's output volume.  Inline runs whenever a
#               cleared group has more candidates than a reference shift can
#               take (two), so that group keeps its four-slot lane.  The held
#               group waits for a reference shift instead of getting an
#               independent result this shift.
#   isolation   give the waiting group an independent result this shift.
#               Reference runs whenever a held-group candidate is present, even
#               though it moves at most two pieces.
#
# Both are allowed by acceptance; a receipt always states which one ran and
# which candidates were deferred because of it.
STRATEGIES = ('throughput', 'isolation')
DEFAULT_STRATEGY = 'throughput'


def check_group(group):
    if not isinstance(group, str) or group not in HEAD_GROUPS:
        raise InputError('group must be AB or CD')
    return group


def check_strategy(name):
    if not isinstance(name, str) or name not in STRATEGIES:
        raise InputError('strategy must be throughput or isolation')
    return name


def queue_allowed(route, blocked):
    return [group for group, heads in HEAD_GROUPS.items() if route == 'reference' or not heads.intersection(blocked)]


def live_items(items):
    return [job for job in items if not job.get('removed')]


def lane_report(session, diagnosis, items, departed, withdrawn=()):
    live = live_items(items)
    count = Counter(job['group'] for job in live)
    released = {entry['job'] for entry in departed}
    remain = ORDER_LIMITS[session['route']] - len(live)
    return {**session, 'remaining': remain,
            'eligible_groups': queue_allowed(session['route'], diagnosis['heads_on_hold']),
            'groups': {group: count[group] for group in HEAD_GROUPS}, 'departed': len(released),
            'waiting': [job['job'] for job in live if job['job'] not in released],
            'withdrawn': [job['job'] for job in withdrawn],
            'diagnosis': {'status': diagnosis.get('status'), 'scope': diagnosis.get('scope'),
                          'group': diagnosis.get('group'), 'heads_on_hold': diagnosis['heads_on_hold'],
                          'reason': diagnosis.get('reason')}}


def dispatch_changes(first, second):
    before = set(queue_allowed(first['route'], first['heads_on_hold']))
    after = set(queue_allowed(second['route'], second['heads_on_hold']))
    return {'no_longer_admitted': sorted(before - after), 'newly_admitted': sorted(after - before),
            'capacity_change': ORDER_LIMITS[second['route']] - ORDER_LIMITS[first['route']]}


def as_label(job):
    return {key: job[key] for key in ('job', 'session', 'tile', 'group')}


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


def route_decision(report, arrivals, strategy=DEFAULT_STRATEGY):
    """Pick the only gate that can actually run this shift and say why."""
    check_strategy(strategy)
    counts = Counter(check_group(item['group']) for item in arrivals)
    cleared = queue_allowed('inline', report['heads_on_hold'])
    held = [group for group in HEAD_GROUPS if group not in cleared]
    cleared_count = sum(counts[group] for group in cleared)
    held_count = sum(counts[group] for group in held)
    if not cleared:
        return {'route': 'reference', 'strategy': strategy, 'reason': 'inline has no cleared group',
                'cleared_groups': [], 'held_groups': held, 'cleared_candidates': cleared_count,
                'held_candidates': held_count}
    if strategy == 'isolation':
        if held_count:
            return {'route': 'reference', 'strategy': strategy,
                    'reason': 'held group awaits an independent result this shift',
                    'cleared_groups': cleared, 'held_groups': held,
                    'cleared_candidates': cleared_count, 'held_candidates': held_count}
        return {'route': 'inline', 'strategy': strategy, 'reason': 'no held-group candidate',
                'cleared_groups': cleared, 'held_groups': held,
                'cleared_candidates': cleared_count, 'held_candidates': held_count}
    if not held_count:
        return {'route': 'inline', 'strategy': strategy, 'reason': 'no held-group candidate',
                'cleared_groups': cleared, 'held_groups': held,
                'cleared_candidates': cleared_count, 'held_candidates': held_count}
    if cleared_count > ORDER_LIMITS['reference']:
        return {'route': 'inline', 'strategy': strategy,
                'reason': 'cleared group fills more than a reference shift could carry',
                'cleared_groups': cleared, 'held_groups': held,
                'cleared_candidates': cleared_count, 'held_candidates': held_count}
    return {'route': 'reference', 'strategy': strategy,
            'reason': 'cleared volume fits a reference shift; the held group gets a result',
            'cleared_groups': cleared, 'held_groups': held,
            'cleared_candidates': cleared_count, 'held_candidates': held_count}


def dispatch_roster(decision, arrivals, remaining):
    """Classify each candidate against the gate that actually opened."""
    free = max(0, remaining)
    rows = []
    for item in arrivals:
        group = check_group(item['group'])
        if group not in queue_allowed(decision['route'], decision.get('heads_on_hold', [])):
            status = 'awaiting-rescan'
        elif not free:
            status = 'deferred-capacity'
        else:
            status = 'accepted'
            free -= 1
        rows.append({'tile': label(item['tile'], 'tile'), 'group': group, 'status': status})
    return {'session': decision['session'], 'route': decision['route'], 'remaining_after': free,
            'arrivals': rows}


def choose_route(report, arrivals, strategy=DEFAULT_STRATEGY):
    return route_decision(report, arrivals, strategy)['route']


def dispatch_form(document):
    if not isinstance(document, dict) or document.keys() - {'strategy'} != {'session', 'survey', 'arrivals'}:
        raise InputError('dispatch requires fields session survey arrivals and optional strategy')
    document = {**document, 'strategy': document.get('strategy', DEFAULT_STRATEGY)}
    label(document['survey'], 'survey')
    label(document['session'], 'session')
    check_strategy(document['strategy'])
    queue_preview({'session': document['session'], 'active': True, 'remaining': 0,
                   'eligible_groups': list(HEAD_GROUPS)}, document['arrivals'])
    return document


def amendment_form(document):
    object_fields(document, 'amendment', 'session remove add')
    name = label(document['session'], 'session')
    remove = document['remove']
    add = document['add']
    if not isinstance(remove, list) or len(remove) > 128:
        raise InputError('remove must be a list of at most 128 job names')
    if not isinstance(add, list) or len(add) > 128:
        raise InputError('add must be a list of at most 128 candidates')
    if not remove and not add:
        raise InputError('amendment requires at least one removal or addition')
    targets = [label(job, 'job') for job in remove]
    if len(set(targets)) != len(targets):
        raise InputError('remove repeats a job name')
    entries = []
    seen = set()
    for value in add:
        object_fields(value, 'amendment candidate', 'job tile group')
        job = label(value['job'], 'job')
        if job in seen:
            raise InputError('add repeats a job name')
        seen.add(job)
        entries.append({'job': job, 'tile': label(value['tile'], 'tile'),
                        'group': check_group(value['group'])})
    return {'session': name, 'remove': targets, 'add': entries}
