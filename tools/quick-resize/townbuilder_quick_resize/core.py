"""Pure matching helpers; no Blender imports or scene mutation."""
import json
import re


def family(obj):
    for key, prefix in (("ss_feature_json", "SS"),
                        ("sgw_feature_json", "SGW"),
                        ("tl_feature_json", "TL")):
        if obj.get(key):
            data = json.loads(obj.get(key))
            return prefix + ":" + ("set" if prefix == "TL" else str(data.get("kind", "set")))
    name = obj.name
    if obj.get("tbtf02_batch") or name.startswith("TREEFIX_LOW_DETAIL"):
        return "BLOCKED_BATCH"
    if name.startswith("TREE_AERIAL_CANDIDATE"):
        return "ORIGINAL_TREE"
    # Only trailing instance numbers are stripped: tree5763 -> tree.
    # Internal digits remain significant; no fuzzy/substring matches.
    name = re.sub(r"\.\d{3,}$", "", name)
    return "NAME:" + re.sub(r"[\s_.-]*\d+$", "", name).casefold()


def feature_root(obj):
    current = obj
    while current is not None:
        if any(current.get(k) for k in
               ("ss_feature_json", "sgw_feature_json", "tl_feature_json")):
            return current
        current = current.parent
    return obj


def topmost(objects):
    objects = list(objects)
    identities = {id(o) for o in objects}
    result = []
    for obj in objects:
        parent = obj.parent
        while parent is not None and id(parent) not in identities:
            parent = parent.parent
        if parent is None:
            result.append(obj)
    return result


def scaled(base, uniform, x, y, z):
    return tuple(a * uniform * b for a, b in zip(base, (x, y, z)))