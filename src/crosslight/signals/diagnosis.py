from fractions import Fraction
from math import isfinite, sqrt
from .moments import MomentBank, StatsError, fraction, pair
from ..witness import HEADS

GROUPS = (('AB', ('A', 'B')), ('CD', ('C', 'D')))
MEMBERS = dict(GROUPS)
CROSS = (('A', 'C'), ('A', 'D'), ('B', 'C'), ('B', 'D'))
CONTROLS = len(CROSS)

# A within-pair covariance must exceed the shared four-head component by this
# many standard errors before the pair is named.  Under one shared fluctuation
# the contrast has |z| below 1 across the shifts tested, so two is a deliberate
# margin: one surprising number never names a group, and a change in the
# amplitude of the common fluctuation does not move the verdict.
Z_LIMIT = 2.0

# A head variance may not fall below the joint component the hardware
# assumption attributes to it by more than this many standard errors of that
# variance.  A violation means the assumption cannot explain the witness.
FLOOR_LIMIT = 3.0

# The four cross-group controls must lie within their own sampling noise of
# one another: the spread or the departure of the weakest control from the
# shared component may not exceed this many standard errors.
CONTROL_LIMIT = 2.0


def comparisons(statistics):
    values = {key: fraction(value) for key, value in statistics['cross'].items()}
    return {a + '*' + b: pair(values[a] * values[b]) for a, b in [('AB', 'CD'), ('AC', 'BD'), ('AD', 'BC')]}


def _evidence(bank, statistics, covariance, variances):
    cross = {a + b: covariance[a + b] for a, b in CROSS}
    shared = sum(cross.values(), Fraction()) / CONTROLS
    return {'tiles': bank.rows,
            'shared_component': pair(shared),
            'cross_controls': {key: pair(value) for key, value in cross.items()},
            'cross_spread': pair(max(cross.values()) - min(cross.values())),
            'within_pairs': {group: pair(covariance[group]) for group, _ in GROUPS},
            'excess': {group: pair(covariance[group] - shared) for group, _ in GROUPS},
            'variances': {head: pair(variances[head]) for head in HEADS},
            'registered_isolated_pair': None}


def _standard_errors(bank, covariance, variances):
    n = bank.rows
    moments = {head + head: variances[head] for head in HEADS}
    moments.update({a + b: covariance[a + b] for a, b in CROSS})
    moments.update({group: covariance[group] for group, _ in GROUPS})
    variance = {}
    for key, value in moments.items():
        # Delta-method variance of a second central moment.
        if len(key) == 2 and key[0] != key[1]:
            a, b = key
            variance[key] = (variances[a] * variances[b] + value ** 2) / n
        else:
            variance[key] = 2 * value ** 2 / n
    return variance


def _contrasts(bank, covariance, variances, shared):
    n = bank.rows
    baseline = sum((variances[a] * variances[b] + covariance[a + b] ** 2) / n for a, b in CROSS) / CONTROLS ** 2
    result = {}
    for group in MEMBERS:
        a, b = MEMBERS[group]
        variance = (variances[a] * variances[b] + covariance[group] ** 2) / n + baseline
        excess = covariance[group] - shared
        z = float(excess) / sqrt(float(variance)) if variance > 0 else (0.0 if excess == 0 else float('inf'))
        result[group] = {'excess': pair(excess), 'standard_error': pair(variance),
                         'z': round(z, 6) if isfinite(z) else None}
    return result


def _insufficient(survey, statistics, bank, excluded, evidence, reason, detail, contrasts=None):
    return {'survey': survey.name, 'status': 'insufficient', 'scope': 'undetermined', 'group': None,
            'heads_on_hold': list(HEADS), 'stats': statistics, 'isolated_pair': list(survey.anchors),
            'excluded': excluded, 'evidence': evidence, 'contrasts': contrasts or {},
            'reason': reason, 'detail': detail}


def diagnose(survey):
    bank = MomentBank.from_survey(survey)
    excluded = len(survey.tiles) - bank.rows
    if bank.rows < 6:
        raise StatsError('diagnosis needs at least six synchronous usable tiles')
    statistics = bank.summary(dict(survey.heads))
    covariance = {key: fraction(value) for key, value in statistics['cross'].items()}
    variances = {head: fraction(value) for head, value in statistics['variances'].items()}
    evidence = _evidence(bank, statistics, covariance, variances)
    evidence['registered_isolated_pair'] = list(survey.anchors)
    evidence['z_limit'] = Z_LIMIT
    shared = fraction(evidence['shared_component'])
    registered = frozenset(survey.anchors)
    registered_group = next((group for group, members in GROUPS if frozenset(members) == registered), None)
    errors = _standard_errors(bank, covariance, variances)

    cross = {a + b: covariance[a + b] for a, b in CROSS}
    if all(value == 0 for value in cross.values()):
        return _insufficient(survey, statistics, bank, excluded, evidence,
                             'cross-group controls absent',
                             'the four cross-group covariances are zero; no shared component exists')

    spread_error = sqrt(float(sum(errors[key] for key in cross)))
    weakest = min(cross, key=cross.get)
    weakest_error = sqrt(float(errors[weakest])) if errors[weakest] > 0 else 0.0
    if (shared <= 0 or
            float(max(cross.values()) - min(cross.values())) > CONTROL_LIMIT * spread_error or
            float(cross[weakest] - shared) > CONTROL_LIMIT * weakest_error):
        return _insufficient(survey, statistics, bank, excluded, evidence,
                             'cross-group controls disagree',
                             'the four cross-group covariances do not describe one shared fluctuation')

    contrasts = _contrasts(bank, covariance, variances, shared)
    separate = [group for group, _ in GROUPS
                if contrasts[group]['z'] is not None and contrasts[group]['z'] > Z_LIMIT]
    if len(separate) == 2:
        return _insufficient(survey, statistics, bank, excluded, evidence,
                             'both pairs carry extra disturbance',
                             'the hardware permits at most one pair with extra common disturbance',
                             contrasts)

    # A single positive pair must dominate the other pair.  A pair of similar
    # positive excesses cannot be explained by "at most one pair carries extra
    # disturbance", and a batch-wide change that is only partly shared is not
    # the same as a full shared fluctuation; neither may name a group.
    group = None
    if separate:
        candidate = separate[0]
        other = 'CD' if candidate == 'AB' else 'AB'
        excess = covariance[candidate] - shared
        mate = covariance[other] - shared
        if mate > excess / 2:
            return _insufficient(survey, statistics, bank, excluded, evidence,
                                 'both pairs carry excess disturbance',
                                 'two pairs show comparable excess variation, which the hardware '
                                 'assumption of at most one disturbed pair cannot explain',
                                 contrasts)
        group = candidate

    floors = {}
    if group is not None:
        for head in HEADS:
            floors[head] = shared + ((covariance[group] - shared) if head in MEMBERS[group] else 0)
            limit = FLOOR_LIMIT * sqrt(float(errors[head + head])) if errors[head + head] > 0 else 0.0
            evidence.setdefault('variance_floor', {})[head] = pair(floors[head])
            if float(floors[head] - variances[head]) > limit:
                owner = group if head in MEMBERS[group] else 'shared'
                return _insufficient(survey, statistics, bank, excluded, evidence,
                                     'head variance below structural floor',
                                     f'head {head} varies less than the {owner} component requires',
                                     contrasts)

    if group is None:
        return {'survey': survey.name, 'status': 'normal', 'scope': 'batch', 'group': None,
                'heads_on_hold': [], 'stats': statistics, 'isolated_pair': list(survey.anchors),
                'excluded': excluded, 'evidence': evidence, 'contrasts': contrasts,
                'reason': 'shared fluctuation only',
                'detail': 'all four heads follow one common fluctuation; no pair carries extra disturbance'}

    if registered_group is None:
        return _insufficient(survey, statistics, bank, excluded, evidence,
                             'isolated pair is not a registered group',
                             'the registered pair does not form AB or CD, so no group can be cleared or held',
                             contrasts)
    if group == registered_group:
        return _insufficient(survey, statistics, bank, excluded, evidence,
                             'joint evidence contradicts the registered isolated pair',
                             f'the registered isolated pair {group} is the pair showing extra joint disturbance',
                             contrasts)

    return {'survey': survey.name, 'status': 'review', 'scope': 'group', 'group': group,
            'heads_on_hold': list(MEMBERS[group]), 'stats': statistics,
            'isolated_pair': list(survey.anchors), 'excluded': excluded, 'evidence': evidence,
            'contrasts': contrasts, 'reason': 'group disturbance isolated',
            'detail': f'pair {group} carries extra common disturbance; only that pair is paused'}
