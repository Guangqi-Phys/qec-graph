"""Validate arXiv identifiers used by the importer and registered filename evidence."""
from datetime import datetime, timedelta
import re

_MODERN_ID = re.compile(r'([0-9]{2})(0[1-9]|1[0-2])\.([0-9]{4,5})')
_LEGACY_ID = re.compile(r'[a-z][a-z-]*(?:\.[A-Z]{2})?/(9[1-9]|0[0-7])(0[1-9]|1[0-2])([0-9]{3})')
_VERSION = re.compile(r'v[1-9][0-9]*$')


def _without_version(identifier):
    return _VERSION.sub('', identifier)


def _date_code(match):
    return int(match[1] + match[2])


def valid_id(identifier: str) -> bool:
    """Validate a bare modern or historical arXiv identifier, with optional version."""
    if not isinstance(identifier, str) or len(identifier) > 128:
        return False
    base = _without_version(identifier)
    if match := _MODERN_ID.fullmatch(base):
        date = _date_code(match)
        digits = 4 if 704 <= date <= 1412 else 5
        return len(match[3]) == digits and int(match[3]) > 0 and not 700 <= date <= 703
    if match := _LEGACY_ID.fullmatch(base):
        date = _date_code(match)
        return (date >= 9107 or date <= 703) and int(match[3]) > 0
    return False


def validate_submission(name, entry):
    """Accept Atom metadata only for the exact versioned source package."""
    fields = {'id', 'title', 'authors', 'published', 'updated'}
    if not isinstance(entry, dict) or set(entry) != fields:
        raise ValueError('Invalid arXiv submission fields')
    identifier = entry['id']
    if (not valid_id(identifier) or not _VERSION.search(identifier)
            or name not in {identifier.replace('/', '_') + ext for ext in
                            ('.gz', '.tar', '.tar.gz', '.zip', '.tex', '.pdf', '.ps')}):
        raise ValueError('arXiv identifier does not match the versioned package filename')
    if (not isinstance(entry['authors'], list)
            or any(not isinstance(value, str) or not value.strip()
                   for value in (entry['title'], *entry['authors']))):
        raise ValueError('Invalid arXiv title or author')
    try:
        published, updated = (datetime.fromisoformat(entry[key]) for key in ('published', 'updated'))
    except (TypeError, ValueError) as exc:
        raise ValueError('Invalid arXiv submission dates') from exc
    if published.utcoffset() != timedelta(0) or updated.utcoffset() != timedelta(0) or updated < published:
        raise ValueError('Expected chronological UTC arXiv submission dates')
