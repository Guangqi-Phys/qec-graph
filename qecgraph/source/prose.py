"""Offset-preserving TeX prose for source-bound graph views."""
import re

from .assembly import (
    LITERAL_ENVIRONMENTS, condition_regions, document_bounds, mask_comments_and_definitions,
)

_OPAQUE_ENVS = '|'.join(re.escape(env) for env in sorted(LITERAL_ENVIRONMENTS | {
    'thebibliography', 'tikzpicture', 'picture', 'circuitikz', 'quantikz', 'forest', 'tikzcd',
}))
_OPAQUE = re.compile(
    r'%[^\r\n]*|\\verb\*?(?![A-Za-z@])(?P<delimiter>[^\s])[^\r\n]*?(?P=delimiter)'
    + rf'|\\begin\s*\{{(?P<env>{_OPAQUE_ENVS})\}}[\s\S]*?(?:\\end\s*\{{(?P=env)\}}|\Z)'
    + r'|\\[\\%]'
)
_CONTROLS = re.compile(r'\\[%!,;()\[\]\\]')


def active_text(text, *, registered_body=False):
    """Mask non-prose and unsupported branches with offsets preserved."""
    _, start, stop = document_bounds(text)
    # For headings already located in registered body blocks, a legacy
    # conditional in the preamble must not swallow the entire document.
    # Still suppress every inactive or undecidable branch inside the body.
    scan = '\0' * start + text[start:] if registered_body and start is not None else text
    inactive, uncertain = condition_regions(scan)
    chars = list(text)
    for first, last in [(0, start or 0), (stop if stop is not None else len(text), len(text)),
                        *inactive, *uncertain]:
        chars[first:last] = '\0' * (last - first)
    view = ''.join(chars)
    # Keep comments for the declaration scanner, but remove opaque payloads
    # before it encounters commands that occur outside the active TeX grammar.
    view = _OPAQUE.sub(lambda match: (
        match[0] if match[0].startswith(('%', r'\%', r'\\')) else '\0' * len(match[0])
    ), view)
    controls = list(_CONTROLS.finditer(view))
    chars = list(view)
    for match in controls:
        chars[match.start():match.end()] = '§§'
    chars = list(mask_comments_and_definitions(''.join(chars)))
    for match in controls:
        if chars[match.start():match.end()] == ['§', '§']:
            chars[match.start():match.end()] = match[0]
    return ''.join(chars)
