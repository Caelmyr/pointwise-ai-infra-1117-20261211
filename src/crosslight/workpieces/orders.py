from dataclasses import dataclass
from ..witness import InputError, label, object_fields

ORDER_LIMITS = {'inline': 4, 'reference': 2}
HEAD_GROUPS = {'AB': frozenset('AB'), 'CD': frozenset('CD')}


@dataclass(frozen=True, slots=True)
class SessionRequest:
    name: str
    survey: str
    route: str

    @classmethod
    def load(cls, body):
        object_fields(body, 'session', 'session survey route')
        route = body['route']
        if not isinstance(route, str) or route not in ORDER_LIMITS:
            raise InputError('route must be inline or reference')
        return cls(label(body['session'], 'session'), label(body['survey'], 'survey'), route)


@dataclass(frozen=True, slots=True)
class Arrival:
    job: str
    session: str
    tile: str
    group: str

    @classmethod
    def load(cls, body):
        object_fields(body, 'queue item', 'job session tile group')
        if not isinstance(body['group'], str) or body['group'] not in HEAD_GROUPS:
            raise InputError('group must be AB or CD')
        return cls(label(body['job'], 'job'), label(body['session'], 'session'),
                   label(body['tile'], 'tile'), body['group'])

    def portable(self):
        return {'job': self.job, 'session': self.session, 'tile': self.tile, 'group': self.group}
