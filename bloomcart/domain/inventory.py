"""Shared component definitions and stock arithmetic; persistence lives in Store."""
from collections import Counter
from bloomcart.domain.errors import ValidationError
from typing import TypedDict
from bloomcart.domain.art_catalog import FLOWERS, COLORS, WRAPS, RIBBON_COLORS, ARRANGEMENTS, arrangement_kind


COMPONENTS = {
    **{f"flower__{flower}__{color}": {"name": design["name"] + " · " + shade["name"],
        "group": "flowers", "flower": flower, "color": shade["hex"], "unit": "stems"}
       for flower, design in FLOWERS.items() for color, shade in COLORS.items()},
    **{f"wrap__{key}": {"name": value["name"], "group": "wraps", "flower": "", "color": "",
        "unit": "pieces"} for key, value in WRAPS.items()},
    **{f"ribbon__{key}": {"name": value["name"] + " ribbon", "group": "ribbons", "flower": "",
        "color": value["hex"], "unit": "pieces"} for key, value in RIBBON_COLORS.items()},
}


class ComponentField(TypedDict):
    key: str
    name: str
    unit: str
    color: str
    value: str


def requirements(art, category, petal, wrap, ribbon):
    return {f"flower__{art}__{petal}": ARRANGEMENTS[arrangement_kind(category)]["stems"],
            f"wrap__{wrap}": 1, f"ribbon__{ribbon}": 1}


def line_requirements(line):
    return requirements(line["flower_design"], line["category"], line["petal_color"],
                        line["wrap_style"], line["ribbon_color"])


def demand(lines):
    result = Counter()
    for line in lines:
        for key, count in line_requirements(line).items():
            result[key] += count * line["quantity"]
    return result


def apply_availability(lines, inventory):
    if not inventory["enabled"]:
        return
    requested, stock = demand(lines), inventory["quantities"]
    for line in lines:
        needs = line_requirements(line)
        shortage = next((key for key in needs if requested[key] > stock.get(key, 0)), None)
        line["available"] = line["available"] and shortage is None
        line["can_increase"] = line["can_increase"] and all(
            requested[key] + amount <= stock.get(key, 0) for key, amount in needs.items())
        if shortage:
            line["availability"] = COMPONENTS[shortage]["name"] + " needs restocking. Update your arrangement."


def validate_quantities(quantities):
    if not isinstance(quantities, dict) or len(quantities) > len(COMPONENTS):
        raise ValidationError({"components": "Enter valid customization quantities."})
    result, errors = {}, {}
    for key, value in quantities.items():
        if key not in COMPONENTS or isinstance(value, bool) or len(str(value)) > 6 or not str(value).isascii() or not str(value).isdigit():
            errors[key if key in COMPONENTS else "components"] = "Enter a whole number from 0 to 100,000."
        elif not 0 <= int(value) <= 100000:
            errors[key] = "Enter a whole number from 0 to 100,000."
        else:
            result[key] = int(value)
    if errors:
        raise ValidationError(errors)
    return result
