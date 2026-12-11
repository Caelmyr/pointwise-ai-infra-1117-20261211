from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations_with_replacement
from ..witness import HEADS


class StatsError(ValueError):
    """There is insufficient comparable signal evidence."""


def pair(value):
    return [value.numerator, value.denominator]


def fraction(value):
    return Fraction(*value)


PAIRS = tuple(combinations_with_replacement(HEADS, 2))


@dataclass
class MomentBank:
    rows: int
    sums: dict
    products: dict

    @classmethod
    def empty(cls):
        return cls(0, dict.fromkeys(HEADS, 0), dict.fromkeys(PAIRS, 0))

    def feed(self, values):
        self.rows += 1
        for head in HEADS:
            self.sums[head] += values[head]
        for left, right in PAIRS:
            self.products[left, right] += values[left] * values[right]

    @classmethod
    def from_survey(cls, survey):
        bank = cls.empty()
        for tile in survey.tiles:
            if tile.usable:
                bank.feed(dict(tile.readings))
        return bank

    def absorb(self, other):
        self.rows += other.rows
        for key, value in other.sums.items():
            self.sums[key] += value
        for key, value in other.products.items():
            self.products[key] += value

    def covariance(self, left, right, gains):
        if self.rows == 0:
            raise StatsError('no synchronous usable tiles')
        key = tuple(sorted((left, right)))
        numerator = self.rows * self.products[key] - self.sums[left] * self.sums[right]
        return Fraction(numerator, self.rows ** 2 * gains[left] * gains[right])

    def mean(self, head, gains):
        if self.rows == 0:
            raise StatsError('no synchronous usable tiles')
        return Fraction(self.sums[head], self.rows * gains[head])

    def summary(self, gains):
        return {'tiles': self.rows,
                'means': {head: pair(self.mean(head, gains)) for head in HEADS},
                'variances': {head: pair(self.covariance(head, head, gains)) for head in HEADS},
                'cross': {''.join(key): pair(self.covariance(*key, gains)) for key in PAIRS if key[0] != key[1]}}
