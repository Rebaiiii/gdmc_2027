"""Provisional block-state codec for Nao's build.py. No NBT parsing."""
import re

def parse(block):
    match = re.fullmatch(r'([a-z0-9_./:-]+)(?:\[([^\]]*)\])?', block.strip())
    if not match:
        raise ValueError(f'Invalid block state {block!r}')
    name, raw = match.groups()
    props = {}
    if raw:
        for pair in raw.split(','):
            key, value = pair.split('=', 1)
            if key in props or not key or not value:
                raise ValueError(pair)
            props[key] = value
    return name, props

def fmt(name, states=None):
    base, props = parse(name)
    props.update(states or {})
    suffix = ','.join(f'{k}={str(v).lower()}' for k,v in sorted(props.items()))
    return base + ('[' + suffix + ']' if suffix else '')
