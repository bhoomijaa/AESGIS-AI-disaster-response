from math import radians, sin, cos, sqrt, atan2
from sqlalchemy.orm import Session
from sqlalchemy import select, func
from app.models.entities import Station, Resource, Inventory, Allocation, AllocationItem, Incident, IncidentEstimate
from app.services.resource_planning import requirement_quantity

ACTIVE = ("assigned", "accepted", "dispatched")

def _requirements(raw):
    import json
    if not raw:
        return {}
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
        return {str(k).casefold(): requirement_quantity(v) for k, v in data.items()}
    except (TypeError, ValueError):
        return {}

def _bankers_check(db, target_incident_id, proposed):
    """Return safety result for reusable/renewable resources across active incidents."""
    managed = db.scalars(select(Resource).where(Resource.allocation_mode.in_(["reusable", "renewable"]))).all()
    managed = [r for r in managed if (proposed.get(r.name.casefold(), 0) or r.allocation_mode in ("reusable", "renewable"))]
    if not managed:
        return {"safe": True, "safe_sequence": [], "managed_resources": [], "blocked_resources": []}
    resource_ids = [r.id for r in managed]
    names = [r.name.casefold() for r in managed]
    totals = {n: 0 for n in names}
    for rid, total in db.execute(select(Inventory.resource_id, func.sum(Inventory.quantity)).where(Inventory.resource_id.in_(resource_ids)).group_by(Inventory.resource_id)).all():
        resource = next(r for r in managed if r.id == rid)
        totals[resource.name.casefold()] = int(total or 0)

    incidents = db.scalars(select(Incident)).all()
    estimates = {e.incident_id: _requirements(e.required_resources) for e in db.scalars(select(IncidentEstimate)).all()}
    allocations = {i.id: {n: 0 for n in names} for i in incidents}
    q = select(Allocation.incident_id, Resource.name, func.sum(AllocationItem.quantity)).join(AllocationItem, AllocationItem.allocation_id == Allocation.id).join(Resource, Resource.id == AllocationItem.resource_id).where(AllocationItem.status.in_(ACTIVE), Resource.id.in_(resource_ids)).group_by(Allocation.incident_id, Resource.name)
    for iid, name, quantity in db.execute(q).all():
        allocations.setdefault(iid, {n: 0 for n in names})[name.casefold()] = int(quantity or 0)
    for name, qty in proposed.items():
        if name in names:
            allocations.setdefault(target_incident_id, {n: 0 for n in names})[name] = allocations.get(target_incident_id, {n: 0 for n in names}).get(name, 0) + qty

    work = {n: totals[n] - sum(a.get(n, 0) for a in allocations.values()) for n in names}
    if any(v < 0 for v in work.values()):
        return {"safe": False, "safe_sequence": [], "managed_resources": names, "blocked_resources": [n for n,v in work.items() if v < 0]}
    remaining = set(allocations)
    sequence = []
    while remaining:
        runnable = next((iid for iid in sorted(remaining) if all(max(0, estimates.get(iid, {}).get(n, allocations[iid].get(n, 0)) - allocations[iid].get(n, 0)) <= work[n] for n in names)), None)
        if runnable is None:
            blocked = [n for n in names if any(max(0, estimates.get(iid, {}).get(n, allocations[iid].get(n, 0)) - allocations[iid].get(n, 0)) > work[n] for iid in remaining)]
            return {"safe": False, "safe_sequence": sequence, "managed_resources": names, "blocked_resources": blocked}
        sequence.append(runnable)
        for n in names:
            work[n] += allocations[runnable].get(n, 0)
        remaining.remove(runnable)
    titles = {i.id: i.title for i in incidents}
    return {"safe": True, "safe_sequence": [titles.get(iid, f"Incident {iid}") for iid in sequence], "managed_resources": names, "blocked_resources": []}

def distance_km(lat1, lon1, lat2, lon2):
    r = 6371
    dlat, dlon = radians(lat2-lat1), radians(lon2-lon1)
    a = sin(dlat/2)**2 + cos(radians(lat1))*cos(radians(lat2))*sin(dlon/2)**2
    return 2*r*atan2(sqrt(a), sqrt(1-a))

def recommend(db: Session, incident, requirements: dict):
    suggestions, unmet = [], {}
    stations = db.scalars(select(Station)).all()
    for resource_name, needed in requirements.items():
        try:
            needed = requirement_quantity(needed)
        except (TypeError, ValueError):
            unmet[resource_name] = "invalid demand"
            continue
        resource = db.scalar(select(Resource).where(Resource.name.ilike(resource_name)))
        if not resource:
            unmet[resource_name] = needed
            continue
        candidates = []
        for station in stations:
            inv = db.scalar(select(Inventory).where(
                Inventory.station_id == station.id, Inventory.resource_id == resource.id))
            available = (inv.quantity - inv.reserved) if inv else 0
            if available > 0:
                candidates.append((distance_km(incident.latitude, incident.longitude, station.latitude, station.longitude), station, inv, available))
        candidates.sort(key=lambda x: x[0])
        remaining = int(needed)
        if resource.allocation_mode in ("reusable", "renewable"):
            active = db.scalar(select(func.coalesce(func.sum(AllocationItem.quantity), 0)).join(Allocation, Allocation.id == AllocationItem.allocation_id).where(Allocation.incident_id == incident.id, AllocationItem.resource_id == resource.id, AllocationItem.status.in_(ACTIVE))) or 0
            remaining = max(0, remaining - int(active))
        for dist, station, inv, available in candidates:
            take = min(remaining, available)
            if take:
                suggestions.append({"station_id": station.id, "station": station.name,
                                    "resource_id": resource.id, "resource": resource.name,
                                    "quantity": take, "distance_km": round(dist, 2)})
                remaining -= take
            if remaining == 0: break
        if remaining: unmet[resource_name] = remaining
    reusable_proposal = {}
    for item in suggestions:
        resource = db.get(Resource, item["resource_id"])
        if resource and resource.allocation_mode in ("reusable", "renewable"):
            name = resource.name.casefold()
            reusable_proposal[name] = reusable_proposal.get(name, 0) + item["quantity"]
    bankers = _bankers_check(db, incident.id, reusable_proposal)
    if not bankers["safe"]:
        blocked = set(bankers["blocked_resources"])
        kept = []
        for item in suggestions:
            resource = db.get(Resource, item["resource_id"])
            if resource and resource.name.casefold() in blocked and resource.allocation_mode in ("reusable", "renewable"):
                unmet[resource.name] = f"Withheld by Banker safety check; no safe sequence for {', '.join(sorted(blocked))}"
            else:
                kept.append(item)
        suggestions = kept
        remaining_proposal = {}
        for item in suggestions:
            resource = db.get(Resource, item["resource_id"])
            if resource and resource.allocation_mode in ("reusable", "renewable"):
                remaining_proposal[resource.name.casefold()] = remaining_proposal.get(resource.name.casefold(), 0) + item["quantity"]
        bankers = _bankers_check(db, incident.id, remaining_proposal)
        bankers["withheld_resources"] = sorted(blocked)
    else:
        bankers["withheld_resources"] = []
    return {"suggestions": suggestions, "unmet": unmet, "bankers": bankers}

def approve(db: Session, incident_id: int, suggestions: list, required_resources: dict):
    demand_by_name = {name.casefold(): requirement_quantity(value) for name, value in required_resources.items()}
    proposed_by_name = {}
    for item in suggestions:
        resource = db.get(Resource, item.get("resource_id"))
        quantity = int(item.get("quantity", 0))
        if not resource or quantity <= 0:
            raise ValueError("Recommendation contains an invalid resource or quantity")
        key = resource.name.casefold()
        proposed_by_name[key] = proposed_by_name.get(key, 0) + quantity
    counted_q = select(Resource.name, Resource.allocation_mode, func.sum(AllocationItem.quantity)).join(AllocationItem, AllocationItem.resource_id == Resource.id).join(Allocation, Allocation.id == AllocationItem.allocation_id).where(Allocation.incident_id == incident_id, AllocationItem.status.in_((*ACTIVE, "fulfilled"))).group_by(Resource.name, Resource.allocation_mode)
    already = {name.casefold(): int(quantity or 0) for name, mode, quantity in db.execute(counted_q).all() if mode == "consumable"}
    # Active reusable allocations count against a simultaneous maximum; fulfilled ones are returned.
    active_q = select(Resource.name, func.sum(AllocationItem.quantity)).join(AllocationItem, AllocationItem.resource_id == Resource.id).join(Allocation, Allocation.id == AllocationItem.allocation_id).where(Allocation.incident_id == incident_id, AllocationItem.status.in_(ACTIVE)).group_by(Resource.name)
    for name, quantity in db.execute(active_q).all():
        if (db.scalar(select(Resource.allocation_mode).where(Resource.name.ilike(name))) in ("reusable", "renewable")):
            already[name.casefold()] = int(quantity or 0)
    for name, quantity in proposed_by_name.items():
        if name not in demand_by_name:
            raise ValueError(f"No saved demand for {name}")
        resource = db.scalar(select(Resource).where(Resource.name.ilike(name)))
        if (already.get(name, 0) + quantity) > demand_by_name[name]:
            raise ValueError(f"Requested {quantity} {name}; saved demand is {demand_by_name[name]} and {already.get(name, 0)} is already active")
    reusable_proposal = {name: qty for name, qty in proposed_by_name.items() if (db.scalar(select(Resource.allocation_mode).where(Resource.name.ilike(name))) in ("reusable", "renewable"))}
    safety = _bankers_check(db, incident_id, reusable_proposal)
    if not safety["safe"]:
        raise ValueError(f"Banker's safety check blocked this allocation; no safe sequence for {', '.join(safety['blocked_resources'])}")

    allocation = Allocation(incident_id=incident_id, status="approved")
    db.add(allocation); db.flush()
    for item in suggestions:
        inv = db.scalar(select(Inventory).where(
            Inventory.station_id == item["station_id"],
            Inventory.resource_id == item["resource_id"]).with_for_update())
        if not inv or inv.quantity - inv.reserved < item["quantity"]:
            raise ValueError("Inventory changed; regenerate recommendation")
        inv.reserved += item["quantity"]
        db.add(AllocationItem(allocation_id=allocation.id, station_id=item["station_id"],
                              resource_id=item["resource_id"], quantity=item["quantity"]))
    db.commit()
    return allocation
