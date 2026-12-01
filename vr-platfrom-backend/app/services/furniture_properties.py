"""Versioned shared editing constraints stored in the existing extra_data column."""
import json

DEFAULTS = {"gravity": True, "upright": True, "attachment": "free", "wallSide": "xMin", "lightEnabled": False}

def normalize_properties(raw=None):
    if raw is None:
        return dict(DEFAULTS)
    if not isinstance(raw, dict) or set(raw) - set(DEFAULTS):
        raise ValueError("Invalid furniture properties")
    result = {**DEFAULTS, **raw}
    if any(type(result[key]) is not bool for key in ('gravity', 'upright', 'lightEnabled')):
        raise ValueError("Furniture flags must be booleans")
    if result['attachment'] not in ('free', 'floor', 'wall', 'ceiling'):
        raise ValueError("Invalid attachment")
    if result['wallSide'] not in ('xMin', 'xMax', 'zMin', 'zMax'):
        raise ValueError("Invalid wall side")
    return result

def read_properties(item):
    try:
        return normalize_properties(json.loads(getattr(item, 'extra_data', None) or '{}').get('properties'))
    except (ValueError, TypeError, AttributeError):
        return dict(DEFAULTS)

def write_properties(item, properties):
    try:
        extra = json.loads(item.extra_data or '{}')
        if not isinstance(extra, dict): extra = {}
    except (ValueError, TypeError):
        extra = {}
    extra['properties'] = normalize_properties(properties)
    item.extra_data = json.dumps(extra)
