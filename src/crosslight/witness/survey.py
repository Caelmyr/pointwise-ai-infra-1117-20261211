from dataclasses import dataclass

HEADS = ('A', 'B', 'C', 'D')


class InputError(ValueError):
    """The submitted document lacks required input evidence."""


def label(value, field):
    if not isinstance(value, str) or not 1 <= len(value) <= 64:
        raise InputError(f'{field} must have 1 to 64 characters')
    if not all(char.isascii() and (char.isalnum() or char in '-_.') for char in value):
        raise InputError(f'{field} contains unsupported characters')
    return value


def integer(value, field, low, high):
    if type(value) is not int or not low <= value <= high:
        raise InputError(f'{field} must be an integer in [{low},{high}]')
    return value


def object_fields(value, field, names):
    if not isinstance(value, dict) or value.keys() != set(names.split()):
        raise InputError(f'{field} requires fields {names}')
    return value


@dataclass(frozen=True, slots=True)
class Tile:
    tile: str
    readings: tuple
    clear: bool

    @classmethod
    def load(cls, body):
        object_fields(body, 'reading', 'tile heads clear')
        heads = body['heads']
        clear = body['clear']
        if type(clear) is not bool or not isinstance(heads, dict) or heads.keys() - set(HEADS):
            raise InputError('reading needs a mask and known heads')
        values = tuple((head, integer(heads[head], head, -10**12, 10**12)) for head in HEADS if head in heads)
        return cls(label(body['tile'], 'tile'), values, clear)

    @property
    def usable(self):
        return self.clear and len(self.readings) == len(HEADS)

    def as_document(self):
        return {'tile': self.tile, 'heads': dict(self.readings), 'clear': self.clear}


@dataclass(frozen=True, slots=True)
class Survey:
    name: str
    heads: tuple
    tiles: tuple
    anchors: tuple
    received: int

    @classmethod
    def load(cls, body):
        object_fields(body, 'survey', 'survey gains readings isolated_pair')
        name = label(body['survey'], 'survey')
        gains = body['gains']
        object_fields(gains, 'gains', 'A B C D')
        normalized = tuple((head, integer(gains[head], head, 1, 8192)) for head in HEADS)
        anchors = body['isolated_pair']
        if (not isinstance(anchors, list) or len(anchors) != 2 or
                any(head not in HEADS for head in anchors) or anchors[0] == anchors[1]):
            raise InputError('isolated_pair must contain two distinct heads')
        readings = body['readings']
        if not isinstance(readings, list) or not 1 <= len(readings) <= 16000:
            raise InputError('readings needs 1 to 16000 tiles')
        tiles = {}
        for row in readings:
            tile = Tile.load(row)
            if tiles.setdefault(tile.tile, tile) != tile:
                raise InputError(f'tile {tile.tile} has conflicting witnesses')
        return cls(name, normalized, tuple(tiles[key] for key in sorted(tiles)), tuple(sorted(anchors)), len(readings))

    def as_document(self):
        return {'survey': self.name, 'gains': dict(self.heads), 'isolated_pair': list(self.anchors),
                'readings': [tile.as_document() for tile in self.tiles]}
