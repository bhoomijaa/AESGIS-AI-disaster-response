import json
from pathlib import Path

from app.database import Base, engine, SessionLocal, ensure_resource_allocation_mode
from app.models.entities import User, Station, Resource, Inventory, Incident, IncidentEstimate, Report
from app.core.security import hash_password

STATION_DATA = [
    ("Central Response Hub", "Sector 18, Noida", "100", 28.5706, 77.3219),
    ("East Relief Station", "Indirapuram, Ghaziabad", "101", 28.6415, 77.3700),
    ("South Medical Unit", "Sector 62, Noida", "102", 28.6271, 77.3649),
]
RESOURCE_STOCK = {"water": 1200, "food": 100, "medical kits": 25, "rescue equipment": 12, "shelter supplies": 30}
RESOURCE_STOCK.update({"helicopters": 2, "rafts": 8, "lifeboats": 4, "life jackets": 60, "volunteer teams": 6})
CENTRAL_EXTRA_STOCK = {"water": 300, "food": 40, "shelter supplies": 12}
RESOURCE_MODES = {name: ("renewable" if name == "volunteer teams" else "reusable" if name in {"rescue equipment", "helicopters", "rafts", "lifeboats", "life jackets"} else "consumable") for name in RESOURCE_STOCK}
LEGACY_RESOURCE_STOCK = {"water": 60, "food": 40, "medical kits": 25, "rescue equipment": 12, "shelter supplies": 30}
DATASET_FILE = Path(__file__).resolve().parents[1] / "ml" / "synthetic_resource_cases.json"
with DATASET_FILE.open(encoding="utf-8") as dataset_file:
    SCENARIOS = []
    for case in json.load(dataset_file):
        impact = case["impact"]
        SCENARIOS.append({
            "title": case["title"], "summary": case["summary"], "severity": case["severity"],
            "latitude": case["latitude"], "longitude": case["longitude"],
            "affected": impact["estimated_affected"], "injured": impact["estimated_injured"],
            "displaced": impact["estimated_displaced"], "missing": impact["estimated_missing"],
            "report_text": case["report_text"],
            "resources": {
                need["resource"]: {
                    "quantity": need["quantity"], "unit": need["unit"], "basis": need["basis"],
                    "policy_version": "AEGIS-demo-policy-v1",
                }
                for need in case["requirements"]
            },
        })


def seed():
    Base.metadata.create_all(bind=engine)
    ensure_resource_allocation_mode()
    db = SessionLocal()
    try:
        stations = {}
        for name, address, contact, latitude, longitude in STATION_DATA:
            station = db.query(Station).filter_by(name=name).first()
            if not station:
                station = Station(name=name, address=address, contact=contact, latitude=latitude, longitude=longitude)
                db.add(station)
                db.flush()
            stations[name] = station

        demo_users = [
            ("Demo Citizen", "citizen@aegis.demo", "Citizen123!", "citizen", None),
            ("Demo Manager", "manager@aegis.demo", "Manager123!", "manager", None),
            ("Central Station", "station1@aegis.demo", "Station123!", "station", stations["Central Response Hub"].id),
            ("East Station", "station2@aegis.demo", "Station123!", "station", stations["East Relief Station"].id),
        ]
        for name, email, password, role, station_id in demo_users:
            if not db.query(User).filter_by(email=email).first():
                db.add(User(name=name, email=email, password_hash=hash_password(password), role=role, station_id=station_id))

        resources = {}
        for resource_name in RESOURCE_STOCK:
            resource = db.query(Resource).filter_by(name=resource_name).first()
            if not resource:
                resource = Resource(name=resource_name, allocation_mode=RESOURCE_MODES[resource_name])
                db.add(resource)
                db.flush()
            else:
                resource.allocation_mode = RESOURCE_MODES[resource_name]
            resources[resource_name] = resource

        for station in stations.values():
            for resource_name, quantity in RESOURCE_STOCK.items():
                station_quantity = quantity + (CENTRAL_EXTRA_STOCK.get(resource_name, 0) if station.name == "Central Response Hub" else 0)
                inventory = db.query(Inventory).filter_by(station_id=station.id, resource_id=resources[resource_name].id).first()
                if not inventory:
                    db.add(Inventory(station_id=station.id, resource_id=resources[resource_name].id, quantity=station_quantity))
                elif inventory.quantity == LEGACY_RESOURCE_STOCK.get(resource_name) and inventory.reserved == 0:
                    inventory.quantity = station_quantity

        db.flush()
        for index, scenario in enumerate(SCENARIOS):
            incident = db.query(Incident).filter_by(title=scenario["title"]).first()
            if index == 0 and not incident:
                incident = db.query(Incident).filter_by(title="Demo flood response").first()
            if not incident:
                incident = Incident(title=scenario["title"], summary=scenario["summary"], severity=scenario["severity"],
                                    latitude=scenario["latitude"], longitude=scenario["longitude"])
                db.add(incident)
                db.flush()
            else:
                incident.title = scenario["title"]
                incident.summary = scenario["summary"]
                incident.severity = scenario["severity"]
            estimate = db.get(IncidentEstimate, incident.id)
            if not estimate:
                estimate = IncidentEstimate(incident_id=incident.id)
                db.add(estimate)
            estimate.estimated_affected = scenario["affected"]
            estimate.estimated_injured = scenario["injured"]
            estimate.estimated_displaced = scenario["displaced"]
            estimate.estimated_missing = scenario["missing"]
            estimate.required_resources = json.dumps(scenario["resources"])
            estimate.is_synthetic = True

        citizen = db.query(User).filter_by(email="citizen@aegis.demo").first()
        flood = db.query(Incident).filter_by(title=SCENARIOS[0]["title"]).first()
        demo_report = db.query(Report).filter_by(user_id=citizen.id, assessment_status="demo").first() if citizen else None
        if citizen and not demo_report:
            db.add(Report(user_id=citizen.id,
                          description=SCENARIOS[0]["report_text"],
                          category="requests_or_urgent_needs", confidence=0.55, severity=7,
                          summary=SCENARIOS[0]["summary"], required_resources=json.dumps(SCENARIOS[0]["resources"]),
                          latitude=SCENARIOS[0]["latitude"], longitude=SCENARIOS[0]["longitude"],
                          incident_id=flood.id, status="verified", assessment_status="demo"))
        elif demo_report:
            demo_report.description = SCENARIOS[0]["report_text"]
            demo_report.summary = SCENARIOS[0]["summary"]
            demo_report.required_resources = json.dumps(SCENARIOS[0]["resources"])
            demo_report.severity = 7
            demo_report.incident_id = flood.id

        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    seed()
