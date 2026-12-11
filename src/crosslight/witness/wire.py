import json
from pathlib import Path
from .survey import InputError

MAX_BODY = 4 * 1024 * 1024


def unique(members):
    result = {}
    for key, value in members:
        if key in result:
            raise InputError(f'duplicate JSON field {key}')
        result[key] = value
    return result


def invalid(token):
    raise InputError(f'non-finite JSON constant {token}')


def decode_document(data):
    try:
        return json.loads(data, object_pairs_hook=unique, parse_constant=invalid)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise InputError(f'bad JSON: {error}') from error


def read_document(name):
    with Path(name).open('rb') as stream:
        data = stream.read(MAX_BODY + 1)
    if len(data) > MAX_BODY:
        raise InputError('request exceeds 4 MiB')
    return decode_document(data)
