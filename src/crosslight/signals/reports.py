from fractions import Fraction
from .moments import MomentBank, StatsError, fraction, pair
from .diagnosis import comparisons
from ..witness import HEADS


def signal_review(survey):
    bank = MomentBank.from_survey(survey)
    stats = bank.summary(dict(survey.heads))
    anchors = ''.join(survey.anchors)
    value = fraction(stats['cross'][anchors])
    spread = max((abs(fraction(value)) for value in stats['cross'].values()), default=Fraction())
    return {'survey': survey.name, 'stats': stats, 'trusted_pair': anchors, 'trusted_pair_signal': pair(value),
            'largest_cross_moment': pair(spread), 'pair_products': comparisons(stats)}


def residual(profile):
    cross = profile['stats']['cross']
    cleaned = {key: fraction(value) for key, value in cross.items()}
    values = [pair(cleaned[key]) for key in sorted(cleaned)]
    return {'ordered_pairs': sorted(cleaned), 'cross_moments': values, 'negative_pairs': [key for key in sorted(cleaned)
                                                                                        if cleaned[key] < 0]}


def compare_signals(left, right):
    older, newer = signal_review(left), signal_review(right)
    deltas = {}
    for field in ('means', 'variances', 'cross'):
        a, b = older['stats'][field], newer['stats'][field]
        deltas[field] = {key: pair(fraction(b[key]) - fraction(a[key])) for key in a}
    products = {name: pair(fraction(value) - fraction(older['pair_products'][name]))
                for name, value in newer['pair_products'].items()}
    return {'older': left.name, 'newer': right.name, 'deltas': deltas, 'pair_product_delta': products}


def repeatability(survey, head):
    if head not in HEADS:
        raise StatsError('unknown optical head')
    bank = MomentBank.from_survey(survey)
    if not bank.rows:
        raise StatsError('no synchronous usable tiles')
    gains = dict(survey.heads)
    spread = bank.covariance(head, head, gains)
    peer = {other: bank.covariance(head, other, gains) for other in HEADS if other != head}
    return {'head': head, 'tiles': bank.rows, 'variance': pair(spread),
            'peers': {other: pair(value) for other, value in peer.items()},
            'signal_fraction': None if not spread else pair(sum(peer.values()) / (3 * spread))}


def fit_differences(survey, first, second):
    if first == second or first not in HEADS or second not in HEADS:
        raise StatsError('difference requires distinct known heads')
    bank = MomentBank.from_survey(survey)
    gains = dict(survey.heads)
    shift = bank.mean(first,gains) - bank.mean(second,gains)
    cross = bank.covariance(first,second,gains)
    variance = bank.covariance(first,first,gains) + bank.covariance(second,second,gains) - 2 * cross
    return {'heads':[first,second], 'tiles':bank.rows, 'mean_difference':pair(shift),
            'difference_variance':pair(variance), 'cross_moment':pair(cross)}


def gains_report(survey):
    bank = MomentBank.from_survey(survey)
    calibrated = dict(survey.heads)
    raw = bank.summary(dict.fromkeys(HEADS,1))
    comparable = bank.summary(calibrated)
    result = []
    for head, gain in calibrated.items():
        result.append({'head':head,'gain':gain,'raw_mean':raw['means'][head],
                       'normalized_mean':comparable['means'][head],'raw_variance':raw['variances'][head],
                       'normalized_variance':comparable['variances'][head]})
    return {'survey':survey.name,'tiles':bank.rows,'calibration':result}


def scatter_report(survey):
    bank=MomentBank.from_survey(survey)
    if not bank.rows:
        raise StatsError('no synchronous usable tiles')
    gains=dict(survey.heads)
    all_cross=bank.summary(gains)
    return {'survey':survey.name,'tiles':bank.rows,'linear_means':all_cross['means'],
            'scatter':{''.join(key):pair(bank.covariance(*key,gains)*bank.rows)
                        for key in bank.products}}
