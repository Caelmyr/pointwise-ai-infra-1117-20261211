from fractions import Fraction
from .moments import MomentBank, StatsError, fraction, pair


def comparisons(statistics):
    values = {key: fraction(value) for key, value in statistics['cross'].items()}
    return {a + '*' + b: pair(values[a] * values[b]) for a, b in [('AB', 'CD'), ('AC', 'BD'), ('AD', 'BC')]}


def diagnose(survey):
    bank = MomentBank.from_survey(survey)
    if bank.rows < 6:
        raise StatsError('diagnosis needs at least six synchronous usable tiles')
    stats = bank.summary(dict(survey.heads))
    variances = [fraction(value) for value in stats['variances'].values()]
    spread = max(variances) - min(variances)
    magnitude = max(variances, default=Fraction())
    if magnitude == 0:
        status = 'insufficient'
    else:
        status = 'review' if spread > magnitude / 8 else 'normal'
    return {'survey': survey.name, 'status': status, 'heads_on_hold': [], 'stats': stats,
            'isolated_pair': list(survey.anchors), 'excluded': len(survey.tiles) - bank.rows}
