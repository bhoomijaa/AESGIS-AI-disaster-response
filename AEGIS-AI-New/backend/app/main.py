import json, shutil, uuid
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import select, func
from app.database import Base, engine, get_db, ensure_resource_allocation_mode
from app.core.config import FRONTEND_ORIGIN, UPLOAD_DIR, MAX_UPLOAD_BYTES
from app.core.security import hash_password, verify_password, create_token, current_user, require_roles
from app.models.entities import User, Report, Incident, IncidentEstimate, Station, Resource, Inventory, AllocationItem, ActivityLog
from app.schemas import RegisterIn, LoginIn, UserOut, IncidentCreate
from app.services.ml import classify
from app.services.ai import transcribe_audio, analyze_image, assess_incident
from app.services.allocation import recommend, approve
from app.services.resource_planning import RESOURCE_UNITS, calculate_requirements, make_requirement, requirement_quantity

Base.metadata.create_all(bind=engine)
ensure_resource_allocation_mode()
app = FastAPI(title="AEGIS AI API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=[FRONTEND_ORIGIN, "http://127.0.0.1:5173"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

def log(db, user, action, details=""):
    db.add(ActivityLog(user_id=user.id if user else None, action=action, details=details))

@app.get("/api/health")
def health():
    return {"status":"ok", "database":"sqlite", "ai":{"gemini":bool(__import__("os").getenv("GEMINI_API_KEY")), "groq":bool(__import__("os").getenv("GROQ_API_KEY"))}}

@app.post("/api/auth/register")
def register(payload: RegisterIn, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == payload.email)):
        raise HTTPException(409, "Email already registered")
    user = User(name=payload.name, email=payload.email, password_hash=hash_password(payload.password), role="citizen")
    db.add(user); db.commit(); db.refresh(user)
    return {"access_token":create_token(user.id), "token_type":"bearer", "user":UserOut.model_validate(user)}

@app.post("/api/auth/login")
def login(payload: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    return {"access_token":create_token(user.id), "token_type":"bearer", "user":UserOut.model_validate(user)}

@app.get("/api/auth/me", response_model=UserOut)
def me(user=Depends(current_user)): return user

@app.post("/api/reports")
async def create_report(description: str = Form(...), latitude: float = Form(...), longitude: float = Form(...),
                        image: UploadFile | None = File(None), audio: UploadFile | None = File(None),
                        user=Depends(current_user), db: Session = Depends(get_db)):
    if len(description.strip()) < 8: raise HTTPException(400, "Please provide a more detailed report")
    paths = {}
    for kind, upload in [("image", image), ("audio", audio)]:
        if upload:
            allowed = ({"image/jpeg","image/png","image/webp"} if kind=="image" else {"audio/mpeg", "audio/wav", "audio/mp4", "audio/webm", "audio/x-wav", "audio/x-m4a", "audio/m4a"})
            if upload.content_type not in allowed: raise HTTPException(400, f"Unsupported {kind} type")
            data = await upload.read()
            if len(data) > MAX_UPLOAD_BYTES: raise HTTPException(413, "File exceeds 8 MB")
            ext = Path(upload.filename or "").suffix[:10] or (".jpg" if kind=="image" else ".webm")
            filename = f"{uuid.uuid4().hex}{ext}"
            dest = UPLOAD_DIR / filename
            dest.write_bytes(data); paths[kind] = str(dest)
    report = Report(user_id=user.id, description=description, latitude=latitude, longitude=longitude,
                    image_path=paths.get("image"), audio_path=paths.get("audio"))
    db.add(report); db.commit(); db.refresh(report)
    combined = description
    if report.audio_path:
        transcript, error = await transcribe_audio(report.audio_path)
        report.transcription = transcript
        if transcript: combined += " " + transcript
    if report.image_path:
        image_text, error = await analyze_image(report.image_path)
        report.image_analysis = image_text
    report.category, report.confidence, classifier_mode = classify(combined)
    assessment, error = await assess_incident(combined, report.image_analysis)
    if assessment:
        report.severity = assessment["severity"]; report.summary = assessment["summary"]
        report.required_resources = json.dumps(calculate_requirements(assessment))
        report.ai_assessment = json.dumps(assessment); report.assessment_status = "completed"
    else:
        report.assessment_status = "unavailable"
        report.ai_assessment = error
    db.commit()
    return {"id":report.id, "category":report.category, "confidence":report.confidence,
            "classifier_mode":classifier_mode, "transcription":report.transcription,
            "image_analysis":report.image_analysis, "assessment_status":report.assessment_status,
            "ai_assessment":report.ai_assessment, "status":report.status}

@app.get("/api/reports")
def list_reports(user=Depends(current_user), db: Session=Depends(get_db)):
    q = select(Report)
    if user.role == "citizen": q = q.where(Report.user_id == user.id)
    return [{"id":r.id,"description":r.description,"category":r.category,"confidence":r.confidence,
             "severity":r.severity,"status":r.status,"assessment_status":r.assessment_status,
             "latitude":r.latitude,"longitude":r.longitude,"created_at":r.created_at.isoformat(),
             "incident_id":r.incident_id,"summary":r.summary,"required_resources":r.required_resources,
             "transcription":r.transcription,"image_analysis":r.image_analysis} for r in db.scalars(q.order_by(Report.created_at.desc())).all()]

@app.post("/api/reports/{report_id}/reassess")
async def reassess_report(report_id: int, user=Depends(require_roles("manager")), db: Session=Depends(get_db)):
    report = db.get(Report, report_id)
    if not report:
        raise HTTPException(404, "Report not found")
    combined = report.description
    if report.transcription:
        combined += " " + report.transcription
    assessment, error = await assess_incident(combined, report.image_analysis)
    if assessment:
        report.severity = assessment["severity"]
        report.summary = assessment["summary"]
        report.required_resources = json.dumps(calculate_requirements(assessment))
        report.ai_assessment = json.dumps(assessment)
        report.assessment_status = "completed"
    else:
        report.assessment_status = "unavailable"
        report.ai_assessment = error
    db.commit()
    return {"id": report.id, "severity": report.severity, "assessment_status": report.assessment_status}

@app.patch("/api/reports/{report_id}/status")
def update_report(report_id: int, status: str, user=Depends(require_roles("manager")), db: Session=Depends(get_db)):
    if status not in ["verified","rejected","in_progress","resolved"]: raise HTTPException(400,"Invalid status")
    report=db.get(Report,report_id)
    if not report: raise HTTPException(404,"Report not found")
    report.status=status; log(db,user,"report_status",f"{report_id}:{status}"); db.commit()
    return {"ok":True,"status":status}

@app.post("/api/incidents")
def create_incident(
    payload: IncidentCreate,
    user=Depends(require_roles("manager")),
    db: Session = Depends(get_db)
):
    report_ids = payload.report_ids
    title = payload.title

    reports = db.scalars(
        select(Report).where(Report.id.in_(report_ids))
    ).all()

    if len(reports) != len(set(report_ids)) or not reports:
        raise HTTPException(400, "Invalid report selection")

    existing_incident_ids = {report.incident_id for report in reports if report.incident_id is not None}
    if existing_incident_ids:
        if len(existing_incident_ids) == 1 and all(report.incident_id is not None for report in reports):
            existing_incident = db.get(Incident, next(iter(existing_incident_ids)))
            if existing_incident:
                return {"id": existing_incident.id, "title": existing_incident.title, "already_grouped": True}
        grouped = [f"#{report.id} (incident #{report.incident_id})" for report in reports if report.incident_id is not None]
        raise HTTPException(409, f"Some reports are already grouped: {', '.join(grouped)}")

    incident = Incident(
        title=title,
        summary="Manager-created incident grouping",
        severity=max([r.severity or 1 for r in reports]),
        latitude=sum(r.latitude for r in reports) / len(reports),
        longitude=sum(r.longitude for r in reports) / len(reports)
    )

    db.add(incident)
    db.flush()

    required_resources = {}
    impact_fields = {"estimated_affected": [], "estimated_injured": [], "estimated_displaced": [], "estimated_missing": []}
    for report in reports:
        if report.ai_assessment:
            try:
                report_assessment = json.loads(report.ai_assessment)
                for field in impact_fields:
                    value = report_assessment.get(field)
                    if value is not None:
                        impact_fields[field].append(int(value))
            except (ValueError, TypeError):
                pass
        if report.required_resources:
            try:
                for resource, quantity in json.loads(report.required_resources).items():
                    amount = requirement_quantity(quantity)
                    current = required_resources.get(resource, {}).get("quantity", 0)
                    if amount > current:
                        basis = quantity.get("basis", "") if isinstance(quantity, dict) else ""
                        required_resources[resource] = make_requirement(
                            amount, resource,
                            f"Highest report estimate in this group; verify duplicate reports. {basis}".strip()
                        )
            except (ValueError, TypeError):
                continue
    impact = {field: max(values) if values else None for field, values in impact_fields.items()}
    if required_resources or any(value is not None for value in impact.values()):
        db.add(IncidentEstimate(incident_id=incident.id, **impact, required_resources=json.dumps(required_resources)))

    for report in reports:
        report.incident_id = incident.id

    log(db, user, "incident_created", title)
    db.commit()

    return {"id": incident.id, "title": incident.title}

@app.get("/api/incidents")
def incidents(user=Depends(current_user), db: Session=Depends(get_db)):
    rows = db.execute(select(Incident, IncidentEstimate).outerjoin(IncidentEstimate, Incident.id == IncidentEstimate.incident_id)).all()
    return [{"id":i.id,"title":i.title,"summary":i.summary,"severity":i.severity,"status":i.status,
             "latitude":i.latitude,"longitude":i.longitude,
             "estimated_affected":estimate.estimated_affected if estimate else None,
             "estimated_injured":estimate.estimated_injured if estimate else None,
             "estimated_displaced":estimate.estimated_displaced if estimate else None,
             "estimated_missing":estimate.estimated_missing if estimate else None,
             "required_resources":json.loads(estimate.required_resources) if estimate and estimate.required_resources else {},
             "is_synthetic":estimate.is_synthetic if estimate else False} for i,estimate in rows]

@app.put("/api/incidents/{incident_id}/demand")
def update_incident_demand(incident_id: int, requirements: dict, user=Depends(require_roles("manager")), db: Session=Depends(get_db)):
    incident = db.get(Incident, incident_id)
    if not incident:
        raise HTTPException(404, "Incident not found")
    if not requirements:
        raise HTTPException(400, "Enter at least one resource quantity")

    saved_requirements = {}
    for raw_name, raw_quantity in requirements.items():
        name = str(raw_name).strip().casefold()
        if name not in RESOURCE_UNITS:
            raise HTTPException(400, f"Unsupported resource: {raw_name}")
        if isinstance(raw_quantity, bool):
            raise HTTPException(400, f"Quantity for {name} must be a whole number")
        try:
            quantity = int(raw_quantity)
        except (TypeError, ValueError):
            raise HTTPException(400, f"Quantity for {name} must be a whole number")
        if str(quantity) != str(raw_quantity).strip() or quantity < 1:
            raise HTTPException(400, f"Quantity for {name} must be a positive whole number")
        saved_requirements[name] = make_requirement(
            quantity, name, "Manager-confirmed demand based on field assessment; verify before dispatch"
        )

    estimate = db.get(IncidentEstimate, incident_id)
    if estimate is None:
        estimate = IncidentEstimate(incident_id=incident_id)
        db.add(estimate)
    estimate.required_resources = json.dumps(saved_requirements)
    demand_summary = ", ".join(f"{name} {entry['quantity']}" for name, entry in saved_requirements.items())
    log(db, user, "incident_demand_updated", f"Incident #{incident_id}: {demand_summary}")
    db.commit()
    return {"incident_id": incident_id, "required_resources": saved_requirements}

@app.get("/api/stations")
def stations(user=Depends(current_user), db: Session=Depends(get_db)):
    return [{"id":s.id,"name":s.name,"address":s.address,"contact":s.contact,"latitude":s.latitude,"longitude":s.longitude}
            for s in db.scalars(select(Station)).all()]

@app.get("/api/inventory")
def inventory(user=Depends(current_user), db: Session=Depends(get_db)):
    if user.role not in ["manager", "station"]:
        raise HTTPException(403, "Insufficient permissions")
    q=select(Inventory,Station,Resource).join(Station,Inventory.station_id==Station.id).join(Resource,Inventory.resource_id==Resource.id)
    if user.role=="station": q=q.where(Station.id==user.station_id)
    return [{"id":inv.id,"station_id":s.id,"station":s.name,"resource_id":r.id,"resource":r.name,
             "unit":RESOURCE_UNITS.get(r.name.casefold(), "units"),"allocation_mode":r.allocation_mode,"quantity":inv.quantity,"reserved":inv.reserved,"available":inv.quantity-inv.reserved}
            for inv,s,r in db.execute(q).all()]

@app.patch("/api/inventory/{inventory_id}")
def update_inventory(inventory_id:int, quantity:int, user=Depends(current_user), db:Session=Depends(get_db)):
    inv=db.get(Inventory,inventory_id)
    if not inv: raise HTTPException(404,"Inventory not found")
    if user.role=="station" and user.station_id!=inv.station_id: raise HTTPException(403,"Not your station")
    if user.role not in ["manager","station"]: raise HTTPException(403,"Forbidden")
    if quantity < inv.reserved: raise HTTPException(400,"Quantity cannot be lower than reserved stock")
    inv.quantity=quantity; db.commit()
    return {"ok":True,"quantity":quantity}

@app.post("/api/incidents/{incident_id}/recommend")
def recommend_resources(incident_id:int, requirements:dict, user=Depends(require_roles("manager")), db:Session=Depends(get_db)):
    incident=db.get(Incident,incident_id)
    if not incident: raise HTTPException(404,"Incident not found")
    estimate=db.get(IncidentEstimate,incident_id)
    saved_requirements=json.loads(estimate.required_resources) if estimate and estimate.required_resources else {}
    if not saved_requirements:
        raise HTTPException(409,"No saved resource demand is available for this incident")
    plan=recommend(db,incident,saved_requirements)
    plan["demand"]=saved_requirements
    return plan

@app.post("/api/incidents/{incident_id}/approve-allocation")
def approve_resources(incident_id:int, suggestions:list[dict], user=Depends(require_roles("manager")), db:Session=Depends(get_db)):
    estimate=db.get(IncidentEstimate,incident_id)
    required_resources=json.loads(estimate.required_resources) if estimate and estimate.required_resources else {}
    if not required_resources:
        raise HTTPException(409,"No saved resource demand is available for this incident")
    try:
        allocation=approve(db,incident_id,suggestions,required_resources)
    except ValueError as exc: db.rollback(); raise HTTPException(409,str(exc))
    return {"allocation_id":allocation.id,"status":allocation.status}

@app.get("/api/assignments")
def assignments(user=Depends(current_user), db:Session=Depends(get_db)):
    if user.role not in ["manager", "station"]:
        raise HTTPException(403, "Insufficient permissions")
    q=select(AllocationItem,Station,Resource).join(Station,AllocationItem.station_id==Station.id).join(Resource,AllocationItem.resource_id==Resource.id)
    if user.role=="station": q=q.where(Station.id==user.station_id)
    return [{"id":a.id,"station":s.name,"station_id":s.id,"resource":r.name,"quantity":a.quantity,"status":a.status,"response_note":a.response_note}
            for a,s,r in db.execute(q).all()]

@app.patch("/api/assignments/{item_id}")
def update_assignment(item_id:int,status:str,reason:str="",user=Depends(current_user),db:Session=Depends(get_db)):
    item=db.get(AllocationItem,item_id)
    if not item: raise HTTPException(404,"Assignment not found")
    if user.role=="station" and item.station_id!=user.station_id: raise HTTPException(403,"Not your assignment")
    if user.role not in ["station","manager"]: raise HTTPException(403,"Forbidden")
    if status not in ["accepted","rejected","dispatched","fulfilled","cancelled"]:
        raise HTTPException(400,"Invalid status")

    # Repeating the current status must never reserve or deduct stock again.
    if item.status == status:
        return {"ok":True,"status":status,"unchanged":True}

    allowed_transitions = {
        "assigned": {"accepted", "rejected", "cancelled"},
        "accepted": {"dispatched", "rejected", "cancelled"},
        "dispatched": {"fulfilled", "cancelled"},
        "rejected": set(),
        "fulfilled": set(),
        "cancelled": set(),
    }
    if status not in allowed_transitions.get(item.status, set()):
        raise HTTPException(409, f"Cannot change assignment from {item.status} to {status}")

    inv=db.scalar(select(Inventory).where(
        Inventory.station_id==item.station_id,
        Inventory.resource_id==item.resource_id
    ).with_for_update())
    if not inv:
        raise HTTPException(409,"Inventory record not found")
    if inv.reserved < item.quantity:
        raise HTTPException(409,"Reserved inventory is inconsistent; cannot update assignment")

    if status in ["rejected", "cancelled"]:
        # Release the reservation; stock itself remains untouched.
        inv.reserved -= item.quantity
    elif status == "fulfilled" and (db.get(Resource, item.resource_id).allocation_mode == "consumable"):
        if inv.quantity < item.quantity:
            raise HTTPException(409,"Insufficient stock to fulfil assignment")
        inv.quantity -= item.quantity
        inv.reserved -= item.quantity
    elif status == "fulfilled":
        # Reusable equipment is returned to the available pool after the mission.
        inv.reserved -= item.quantity

    item.status=status
    item.response_note=reason
    db.commit()
    return {"ok":True,"status":status}

@app.get("/api/analytics")
def analytics(user=Depends(require_roles("manager")),db:Session=Depends(get_db)):
    reports=db.scalar(select(func.count(Report.id))) or 0
    incidents=db.scalar(select(func.count(Incident.id))) or 0
    active=db.scalar(select(func.count(Incident.id)).where(Incident.status=="active")) or 0
    resolved=db.scalar(select(func.count(Incident.id)).where(Incident.status=="resolved")) or 0
    categories=db.execute(select(Report.category,func.count(Report.id)).group_by(Report.category)).all()
    severity=db.execute(select(Incident.severity,func.count(Incident.id)).group_by(Incident.severity)).all()
    return {"total_reports":reports,"total_incidents":incidents,"active_incidents":active,"resolved_incidents":resolved,
            "categories":[{"category":c,"count":n} for c,n in categories],
            "severity":[{"severity":s,"count":n} for s,n in severity]}

@app.get("/api/map")
def map_data(user=Depends(current_user),db:Session=Depends(get_db)):
    return {"incidents":[{"id":i.id,"title":i.title,"severity":i.severity,"latitude":i.latitude,"longitude":i.longitude,"status":i.status} for i in db.scalars(select(Incident)).all()],
            "stations":[{"id":s.id,"name":s.name,"latitude":s.latitude,"longitude":s.longitude} for s in db.scalars(select(Station)).all()]}

@app.get("/api/uploads/{filename}")
def get_upload(filename:str,user=Depends(current_user)):
    path=(UPLOAD_DIR/filename).resolve()
    if UPLOAD_DIR.resolve() not in path.parents or not path.exists(): raise HTTPException(404,"File not found")
    return FileResponse(path)
