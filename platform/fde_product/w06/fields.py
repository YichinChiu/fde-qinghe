"""Field sensitivity from a LinkML overlay, and a walker that applies one decision per field.

W05 objects keep source rows inside `payload` JSON, so the sensitive keys (nm, birth, reg_dev, mobile, tag, ...)
are not LinkML slots of Member or SourceAccount. Annotating them in customer/w05/member.linkml.yaml would also
change its hash and force a new prepare. The overlay customer/w06/fields.linkml.yaml therefore declares the keys
that member tools return, each with annotations.sensitivity; the W05 model stays untouched.
"""
from pathlib import Path

CATEGORIES = ('internal_id', 'personal', 'free_text', 'transaction', 'aggregate', 'program')

def load_categories(path):
    """{field key: category}. Keys without an annotation are reported, not guessed."""
    from linkml_runtime.utils.schemaview import SchemaView
    view = SchemaView(str(Path(path)))
    categories, missing = {}, []
    for name, slot in view.all_slots().items():
        ann = slot.annotations.get('sensitivity') if slot.annotations else None
        value = getattr(ann, 'value', ann)
        if value in CATEGORIES: categories[name] = value
        else: missing.append(name)
    if missing: raise ValueError('W06_FIELD_SENSITIVITY_MISSING:' + ','.join(sorted(missing)))
    return categories

def walk(value, decide, path=()):
    """Rebuild value; decide(key, item, path) returns ('keep', item), ('drop', None) or ('replace', new_item)."""
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            action, new = decide(k, v, path + (k,))
            if action == 'drop': continue
            out[k] = walk(v, decide, path + (k,)) if action == 'keep' else new
        return out
    if isinstance(value, list): return [walk(v, decide, path) for v in value]
    return value
