RESOURCE_UNITS = {
    "water": "litres",
    "food": "meal rations",
    "medical kits": "kits",
    "rescue equipment": "equipment units",
    "shelter supplies": "person packs",
    "helicopters": "aircraft",
    "rafts": "rafts",
    "lifeboats": "boats",
    "life jackets": "jackets",
    "volunteer teams": "teams per shift",
}
REUSABLE_RESOURCE_NAMES = {"rescue equipment", "helicopters", "rafts", "lifeboats", "life jackets"}
RENEWABLE_RESOURCE_NAMES = {"volunteer teams"}
POLICY_VERSION = "AEGIS-demo-policy-v1"


def requirement_quantity(value):
    if isinstance(value, dict):
        value = value.get("quantity", 0)
    quantity = int(value)
    if quantity < 0:
        raise ValueError("Resource demand cannot be negative")
    return quantity


def make_requirement(quantity, resource_name, basis):
    return {
        "quantity": requirement_quantity(quantity),
        "unit": RESOURCE_UNITS.get(resource_name.casefold(), "units"),
        "basis": basis,
        "policy_version": POLICY_VERSION,
    }


def calculate_requirements(impact):
    """Apply transparent planning rules; leave unspecified or clinically variable needs unset."""
    requirements = {}
    explicit = impact.get("explicit_resource_requests") or {}
    if impact.get("people_needing_water") is not None:
        people = int(impact["people_needing_water"])
        requirements["water"] = make_requirement(
            people * 15, "water",
            f"{people} people × 15 litres/person/day × 1 day; Sphere minimum rate; confirm who lacks safe water and duration",
        )
    if impact.get("meal_recipients") is not None:
        people = int(impact["meal_recipients"])
        requirements["food"] = make_requirement(
            people, "food", f"{people} meal recipients × 1 meal ration for the initial distribution (AEGIS demo assumption)"
        )
    if impact.get("estimated_displaced") is not None:
        people = int(impact["estimated_displaced"])
        requirements["shelter supplies"] = make_requirement(
            people, "shelter supplies", f"{people} displaced people × 1 person pack (AEGIS demo assumption; verify kit contents)"
        )
    for resource_name, quantity in explicit.items():
        key = resource_name.casefold()
        if key not in RESOURCE_UNITS:
            continue
        requirements[key] = make_requirement(
            quantity, key, "Quantity explicitly stated in report; manager verification required"
        )
    return requirements
