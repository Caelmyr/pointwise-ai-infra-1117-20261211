from fractions import Fraction
from .moments import MomentBank, StatsError, pair
from ..witness import HEADS, integer


def band_sensitivity(survey, head, deltas):
    if head not in HEADS:
        raise StatsError('unknown optical head')
    if not isinstance(deltas, list) or not 1 <= len(deltas) <= 100:
        raise StatsError('sensitivity table requires 1 to 100 proposed zero shifts')
    bank=MomentBank.from_survey(survey)
    gains=dict(survey.heads)
    mean=bank.mean(head,gains)
    result=[]
    for amount in deltas:
        change=integer(amount,'proposed zero shift',-10**12,10**12)
        result.append({'shift':change,'new_mean':pair(mean + Fraction(change,gains[head]))})
    base = bank.summary(gains)
    return {'survey':survey.name,'head':head,'means':result,'unchanged_cross':base['cross']}


def channel_agreement(survey, group):
    members={'AB':('A','B'),'CD':('C','D')}
    if group not in members:
        raise StatsError('unknown group')
    a,b=members[group]
    gains=dict(survey.heads)
    low=maximum=None
    absolute=Fraction()
    count=0
    for tile in survey.tiles:
        if not tile.usable:
            continue
        row=dict(tile.readings)
        difference=Fraction(row[a],gains[a])-Fraction(row[b],gains[b])
        low=difference if low is None else min(difference,low)
        maximum=difference if maximum is None else max(difference,maximum)
        absolute+=abs(difference)
        count+=1
    if not count:
        raise StatsError('no synchronous usable tiles')
    return {'survey':survey.name,'group':group,'tiles':count,'min_difference':pair(low),
            'max_difference':pair(maximum),'mean_absolute_difference':pair(absolute/count)}
