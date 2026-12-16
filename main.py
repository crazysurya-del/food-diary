import json, csv, io, datetime, calendar, os
from fastapi import FastAPI, Request, Depends
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse, JSONResponse
from sqlalchemy import create_engine, Column, Integer, String, Text, Date, DateTime, ForeignKey, Boolean, Float, text
from sqlalchemy.orm import sessionmaker, declarative_base, relationship
from passlib.context import CryptContext

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_URL = f"sqlite:///{os.path.join(BASE_DIR, 'food_diary.db')}"
engine = create_engine(DB_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
def hash_pw(p): return pwd_context.hash(p)
def verify_pw(plain, hashed): return pwd_context.verify(plain, hashed)
def get_db():
    db = SessionLocal()
    try: yield db
    finally: db.close()

# ---------- MODELS - NO NAME / NO EMAIL ----------
class Participant(Base):
    __tablename__ = "participants"
    id = Column(Integer, primary_key=True, index=True)
    participant_code = Column(String(20), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    age = Column(Integer, default=19)
    college_year = Column(String(20), default="1st Year")
    group = Column(String(20), default="Intervention")
    baseline_hb = Column(Float, nullable=True)
    post_hb = Column(Float, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    diaries = relationship("Diary", back_populates="participant", cascade="all, delete-orphan")

class Admin(Base):
    __tablename__ = "admins"
    id = Column(Integer, primary_key=True)
    username = Column(String(50), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)

class Diary(Base):
    __tablename__ = "diaries"
    id = Column(Integer, primary_key=True)
    participant_id = Column(Integer, ForeignKey("participants.id"))
    diary_date = Column(Date, nullable=False)
    day_of_week = Column(String(15), nullable=False)
    status = Column(String(20), default="draft")
    water_glasses = Column(Integer, default=0)
    iron_mg = Column(Float, default=0.0)
    iron_score = Column(Integer, default=0)
    section1_details = Column(Text, default="{}")
    section2_early_morning = Column(Text, default="{}")
    section3_breakfast = Column(Text, default="{}")
    section4_mid_morning = Column(Text, default="{}")
    section5_lunch = Column(Text, default="{}")
    section6_evening = Column(Text, default="{}")
    section7_dinner = Column(Text, default="{}")
    section8_additional = Column(Text, default="{}")
    section9_habits = Column(Text, default="{}")
    section10_comments = Column(Text, default="{}")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)
    participant = relationship("Participant", back_populates="diaries")

Base.metadata.create_all(bind=engine)

# ---------- AUTO-MIGRATE OLD DB (FIXES baseline_hb ERROR) ----------
def migrate_db():
    with engine.connect() as conn:
        try:
            cols = [r[1] for r in conn.execute(text("PRAGMA table_info(participants)")).fetchall()]
            if "baseline_hb" not in cols:
                conn.execute(text("ALTER TABLE participants ADD COLUMN baseline_hb FLOAT"))
                print("Migrated: added participants.baseline_hb")
            if "post_hb" not in cols:
                conn.execute(text("ALTER TABLE participants ADD COLUMN post_hb FLOAT"))
                print("Migrated: added participants.post_hb")
            conn.commit()
        except Exception as e:
            print("Migrate participants:", e)
        try:
            cols = [r[1] for r in conn.execute(text("PRAGMA table_info(diaries)")).fetchall()]
            if "water_glasses" not in cols:
                conn.execute(text("ALTER TABLE diaries ADD COLUMN water_glasses INTEGER DEFAULT 0"))
                print("Migrated: added diaries.water_glasses")
            if "iron_mg" not in cols:
                conn.execute(text("ALTER TABLE diaries ADD COLUMN iron_mg FLOAT DEFAULT 0"))
                print("Migrated: added diaries.iron_mg")
            if "iron_score" not in cols:
                conn.execute(text("ALTER TABLE diaries ADD COLUMN iron_score INTEGER DEFAULT 0"))
                print("Migrated: added diaries.iron_score")
            conn.commit()
        except Exception as e:
            print("Migrate diaries:", e)

migrate_db()

def seed():
    db = SessionLocal()
    try:
        if not db.query(Admin).first():
            db.add(Admin(username="researcher", password_hash=hash_pw("admin123")))
        if not db.query(Participant).filter(Participant.participant_code=="ANM001").first():
            db.add(Participant(participant_code="ANM001", password_hash=hash_pw("pass123"), age=19, college_year="2nd Year", group="Intervention", baseline_hb=10.2))
        if not db.query(Participant).filter(Participant.participant_code=="ANM002").first():
            db.add(Participant(participant_code="ANM002", password_hash=hash_pw("pass123"), age=20, college_year="2nd Year", group="Control", baseline_hb=11.5))
        db.commit()
    except Exception as e:
        print("Seed error:", e)
        db.rollback()
    finally:
        db.close()
seed()

app = FastAPI(title="NCP Food Intake Diary - V2 Real Data")

def get_participant(request: Request, db):
    code = request.cookies.get("participant_code")
    if not code: return None
    return db.query(Participant).filter(Participant.participant_code==code).first()
def get_admin(request: Request, db):
    u = request.cookies.get("admin_user")
    if not u: return None
    return db.query(Admin).filter(Admin.username==u).first()

COLS = ["section1_details","section2_early_morning","section3_breakfast","section4_mid_morning","section5_lunch","section6_evening","section7_dinner","section8_additional","section9_habits","section10_comments"]

# ---------- REAL FOOD DATABASE - IRON VALUES ----------
FOOD_IRON = {
    "palak": 3.2, "keerai": 3.2, "spinach": 3.2, "greens": 2.8, "murungai": 3.0,
    "dates": 1.8, "ragi": 2.1, "egg": 1.8, "chana": 2.4, "sundal": 2.4,
    "jaggery": 1.2, "guava": 0.8, "dal": 2.0, "sambar": 1.5, "chicken": 1.6,
    "fish": 1.2, "pomegranate": 1.5, "amla": 0.9, "lemon": 0.4, "orange": 0.5,
    "beetroot": 1.8, "soya": 2.5, "paneer": 1.0, "millet": 2.0, "sesame": 2.0,
    "peanut": 1.4, "banana": 0.6, "apple": 0.4, "milk": 0.3, "curd": 0.4
}
def calc_iron(sections: dict):
    text_data = json.dumps(sections).lower()
    total = 0.0
    for food, val in FOOD_IRON.items():
        if food in text_data: total += val
    s9 = sections.get("9", {}) if isinstance(sections.get("9", {}), dict) else {}
    if str(s9.get("s9_vitc","")).lower() == "yes": total += 0.5
    if str(s9.get("s9_greens","")).lower() == "yes": total += 0.5
    if "yes" in str(s9.get("s9_tea_meal","")).lower(): total = max(0, total - 1.0)
    score = min(100, int((total / 18.0) * 100))
    return round(total, 1), score

@app.get("/", response_class=HTMLResponse)
def home():
    with open(os.path.join(BASE_DIR, "index.html"), encoding="utf-8") as f:
        return f.read()

# ---------- AUTH ----------
@app.post("/api/login")
async def api_login(request: Request, db=Depends(get_db)):
    data = await request.json()
    p = db.query(Participant).filter(Participant.participant_code==data.get("code","").strip().upper()).first()
    if not p or not verify_pw(data.get("password",""), p.password_hash) or not p.is_active:
        return JSONResponse({"ok": False, "msg": "Invalid Code or Password"}, status_code=401)
    r = JSONResponse({"ok": True, "code": p.participant_code, "role": "participant"})
    r.set_cookie("participant_code", p.participant_code, httponly=True, max_age=86400)
    return r

@app.post("/api/admin-login")
async def api_admin_login(request: Request, db=Depends(get_db)):
    data = await request.json()
    a = db.query(Admin).filter(Admin.username==data.get("username","")).first()
    if not a or not verify_pw(data.get("password",""), a.password_hash):
        return JSONResponse({"ok": False, "msg": "Invalid admin credentials"}, status_code=401)
    r = JSONResponse({"ok": True, "role": "admin"})
    r.set_cookie("admin_user", a.username, httponly=True, max_age=86400)
    return r

@app.post("/api/logout")
def api_logout():
    r = JSONResponse({"ok": True}); r.delete_cookie("participant_code"); r.delete_cookie("admin_user"); return r

# ---------- PARTICIPANT ----------
@app.get("/api/me")
def api_me(request: Request, db=Depends(get_db)):
    p = get_participant(request, db)
    if not p: return JSONResponse({"ok": False}, status_code=401)
    today = datetime.date.today()
    td = db.query(Diary).filter(Diary.participant_id==p.id, Diary.diary_date==today).first()
    hist = db.query(Diary).filter(Diary.participant_id==p.id).order_by(Diary.diary_date.desc()).limit(30).all()
    return {"ok": True, "code": p.participant_code, "age": p.age, "year": p.college_year, "group": p.group, "baseline_hb": p.baseline_hb, "post_hb": p.post_hb,
            "today": str(today), "weekday": calendar.day_name[today.weekday()],
            "today_status": td.status if td else None, "today_id": td.id if td else None,
            "total_submitted": db.query(Diary).filter(Diary.participant_id==p.id, Diary.status=="submitted").count(),
            "history": [{"id": d.id, "date": str(d.diary_date), "day": d.day_of_week, "status": d.status, "iron_mg": d.iron_mg or 0, "iron_score": d.iron_score or 0} for d in hist]}

@app.get("/api/analytics/me")
def analytics_me(request: Request, db=Depends(get_db)):
    p = get_participant(request, db)
    if not p: return JSONResponse({"ok": False}, status_code=401)
    diaries = db.query(Diary).filter(Diary.participant_id==p.id, Diary.status=="submitted").order_by(Diary.diary_date).all()
    weekly = [{"date": str(d.diary_date), "day": d.day_of_week[:3], "iron": d.iron_mg or 0, "score": d.iron_score or 0} for d in diaries[-7:]]
    avg_iron = round(sum(x["iron"] for x in weekly)/len(weekly),1) if weekly else 0
    badges = []
    if len(diaries) >= 3: badges.append("🌱 Iron Starter")
    if len(diaries) >= 7: badges.append("🏆 Iron Hero")
    if avg_iron >= 12: badges.append("💪 Balanced Eater")
    if any(x["iron"] >= 15 for x in weekly): badges.append("🥬 Green Champion")
    return {"ok": True, "weekly": weekly, "streak": len(diaries), "avg_iron": avg_iron, "today_iron": weekly[-1]["iron"] if weekly else 0, "today_score": weekly[-1]["score"] if weekly else 0, "badges": badges,
            "water": diaries[-1].water_glasses if diaries else 6}

@app.get("/api/diary/{diary_id}")
def api_get_diary(diary_id: int, request: Request, db=Depends(get_db)):
    p = get_participant(request, db); a = get_admin(request, db)
    q = db.query(Diary).filter(Diary.id==diary_id)
    if p: q = q.filter(Diary.participant_id==p.id)
    elif not a: return JSONResponse({"ok": False}, status_code=401)
    d = q.first()
    if not d: return JSONResponse({"ok": False}, status_code=404)
    data = {}
    for i, c in enumerate(COLS, 1):
        try: data[i] = json.loads(getattr(d, c) or "{}")
        except: data[i] = {}
    return {"ok": True, "id": d.id, "date": str(d.diary_date), "day": d.day_of_week, "status": d.status, "code": d.participant.participant_code, "iron_mg": d.iron_mg or 0, "iron_score": d.iron_score or 0, "water": d.water_glasses or 0, "data": data}

@app.post("/api/diary/new")
async def api_new_diary(request: Request, db=Depends(get_db)):
    p = get_participant(request, db)
    if not p: return JSONResponse({"ok": False}, status_code=401)
    body = await request.json() if await request.body() else {}
    d = datetime.date.fromisoformat(body.get("date")) if body.get("date") else datetime.date.today()
    diary = db.query(Diary).filter(Diary.participant_id==p.id, Diary.diary_date==d).first()
    if not diary:
        diary = Diary(participant_id=p.id, diary_date=d, day_of_week=calendar.day_name[d.weekday()])
        db.add(diary); db.commit(); db.refresh(diary)
    return {"ok": True, "id": diary.id, "date": str(diary.diary_date), "day": diary.day_of_week, "status": diary.status}

@app.post("/api/diary/save/{diary_id}")
async def api_save_diary(diary_id: int, request: Request, db=Depends(get_db)):
    p = get_participant(request, db)
    if not p: return JSONResponse({"ok": False}, status_code=401)
    diary = db.query(Diary).filter(Diary.id==diary_id, Diary.participant_id==p.id).first()
    if not diary: return JSONResponse({"ok": False}, status_code=404)
    if diary.status == "submitted":
        return JSONResponse({"ok": False, "msg": "Already submitted"}, status_code=400)
    body = await request.json()
    sections = body.get("sections", {})
    for i, c in enumerate(COLS, 1):
        if str(i) in sections or i in sections:
            setattr(diary, c, json.dumps(sections.get(str(i), sections.get(i, {}))))
    iron_mg, score = calc_iron(sections)
    diary.iron_mg = iron_mg; diary.iron_score = score
    try: diary.water_glasses = int(sections.get("8", {}).get("s8_water", 6))
    except: diary.water_glasses = 6
    diary.status = "submitted" if body.get("action") == "submit" else "draft"
    db.commit()
    return {"ok": True, "status": diary.status, "iron_mg": iron_mg, "iron_score": score}

@app.post("/api/water/add")
def water_add(request: Request, db=Depends(get_db)):
    p = get_participant(request, db)
    if not p: return JSONResponse({"ok": False}, status_code=401)
    today = datetime.date.today()
    d = db.query(Diary).filter(Diary.participant_id==p.id, Diary.diary_date==today).first()
    if not d:
        d = Diary(participant_id=p.id, diary_date=today, day_of_week=calendar.day_name[today.weekday()], water_glasses=1)
        db.add(d); db.commit(); return {"ok": True, "water": 1}
    d.water_glasses = (d.water_glasses or 0) + 1; db.commit()
    return {"ok": True, "water": d.water_glasses}

# ---------- ADMIN ----------
@app.get("/api/admin/data")
def api_admin_data(request: Request, search: str = "", group: str = "", db=Depends(get_db)):
    if not get_admin(request, db): return JSONResponse({"ok": False}, status_code=401)
    q = db.query(Participant)
    if search: q = q.filter(Participant.participant_code.contains(search.upper()))
    if group: q = q.filter(Participant.group == group)
    parts = q.all()
    recent = db.query(Diary).order_by(Diary.created_at.desc()).limit(30).all()
    all_diaries = db.query(Diary).filter(Diary.status=="submitted").all()
    avg_iron = round(sum(d.iron_mg or 0 for d in all_diaries)/len(all_diaries),1) if all_diaries else 0
    return {"ok": True,
            "stats": {"total_participants": db.query(Participant).count(), "total_diaries": db.query(Diary).count(),
                      "submitted": db.query(Diary).filter(Diary.status=="submitted").count(), "drafts": db.query(Diary).filter(Diary.status=="draft").count(),
                      "avg_iron": avg_iron, "adherence": round((db.query(Diary).filter(Diary.status=="submitted").count()/max(1,db.query(Diary).count()))*100,1)},
            "participants": [{"id": x.id, "code": x.participant_code, "age": x.age, "year": x.college_year, "group": x.group, "active": x.is_active, "baseline_hb": x.baseline_hb, "post_hb": x.post_hb,
                              "diaries": db.query(Diary).filter(Diary.participant_id==x.id).count(),
                              "submitted": db.query(Diary).filter(Diary.participant_id==x.id, Diary.status=="submitted").count(),
                              "avg_iron": round(sum(d.iron_mg or 0 for d in db.query(Diary).filter(Diary.participant_id==x.id, Diary.status=="submitted").all())/max(1, db.query(Diary).filter(Diary.participant_id==x.id, Diary.status=="submitted").count()),1)} for x in parts],
            "recent": [{"id": d.id, "code": d.participant.participant_code, "date": str(d.diary_date), "day": d.day_of_week, "status": d.status, "iron_mg": d.iron_mg or 0, "iron_score": d.iron_score or 0} for d in recent]}

@app.post("/api/admin/participant/add")
async def admin_add(request: Request, db=Depends(get_db)):
    if not get_admin(request, db): return JSONResponse({"ok": False}, status_code=401)
    b = await request.json(); code = b.get("code","").strip().upper()
    if db.query(Participant).filter(Participant.participant_code==code).first():
        return JSONResponse({"ok": False, "msg": "Code exists"}, status_code=400)
    db.add(Participant(participant_code=code, password_hash=hash_pw(b.get("password","pass123")), age=int(b.get("age",19)), college_year=b.get("year","1st Year"), group=b.get("group","Intervention"), baseline_hb=float(b.get("baseline_hb")) if b.get("baseline_hb") else None))
    db.commit(); return {"ok": True}

@app.post("/api/admin/participant/edit/{pid}")
async def admin_edit(pid: int, request: Request, db=Depends(get_db)):
    if not get_admin(request, db): return JSONResponse({"ok": False}, status_code=401)
    b = await request.json(); p = db.query(Participant).filter(Participant.id==pid).first()
    if p:
        p.age=int(b.get("age",p.age)); p.college_year=b.get("year",p.college_year); p.group=b.get("group",p.group); p.is_active=bool(b.get("active",True))
        if b.get("baseline_hb"): p.baseline_hb=float(b.get("baseline_hb"))
        if b.get("post_hb"): p.post_hb=float(b.get("post_hb"))
        db.commit()
    return {"ok": True}

@app.post("/api/admin/participant/delete/{pid}")
def admin_delete(pid: int, request: Request, db=Depends(get_db)):
    if not get_admin(request, db): return JSONResponse({"ok": False}, status_code=401)
    p = db.query(Participant).filter(Participant.id==pid).first()
    if p: db.delete(p); db.commit()
    return {"ok": True}

@app.post("/api/admin/participant/reset/{pid}")
async def admin_reset(pid: int, request: Request, db=Depends(get_db)):
    if not get_admin(request, db): return JSONResponse({"ok": False}, status_code=401)
    b = await request.json(); p = db.query(Participant).filter(Participant.id==pid).first()
    if p: p.password_hash=hash_pw(b.get("new_password","pass123")); db.commit()
    return {"ok": True}

@app.post("/api/admin/diary/delete/{did}")
def admin_diary_delete(did: int, request: Request, db=Depends(get_db)):
    if not get_admin(request, db): return JSONResponse({"ok": False}, status_code=401)
    d = db.query(Diary).filter(Diary.id==did).first()
    if d: db.delete(d); db.commit()
    return {"ok": True}

@app.post("/api/admin/import-csv")
async def import_csv(request: Request, db=Depends(get_db)):
    if not get_admin(request, db): return JSONResponse({"ok": False}, status_code=401)
    form = await request.form()
    file = form["file"]
    content = (await file.read()).decode("utf-8").splitlines()
    reader = csv.DictReader(content)
    added = 0
    for row in reader:
        code = row.get("ParticipantCode","").strip().upper()
        if not code: continue
        if not db.query(Participant).filter(Participant.participant_code==code).first():
            try: hb = float(row.get("Baseline_Hb","") or 0) or None
            except: hb = None
            db.add(Participant(participant_code=code, password_hash=hash_pw("pass123"), age=int(float(row.get("Age",19) or 19)), college_year=row.get("Year","1st Year"), group=row.get("Group","Intervention"), baseline_hb=hb))
            added += 1
    db.commit()
    return {"ok": True, "added": added}

# ---------- EXPORT - NO PANDAS, ONLY openpyxl ----------
@app.get("/api/admin/export/csv")
def export_csv(request: Request, db=Depends(get_db)):
    if not get_admin(request, db): return RedirectResponse("/")
    out = io.StringIO(); w = csv.writer(out)
    w.writerow(["ParticipantCode","Date","DayOfWeek","Status","Age","Year","Group","Baseline_Hb","Post_Hb","Iron_mg","Iron_Score","Water_Glasses"]+[f"S{i}" for i in range(1,11)])
    for d in db.query(Diary).all():
        p=d.participant; w.writerow([p.participant_code, d.diary_date, d.day_of_week, d.status, p.age, p.college_year, p.group, p.baseline_hb, p.post_hb, d.iron_mg, d.iron_score, d.water_glasses]+[getattr(d,c) for c in COLS])
    return StreamingResponse(iter([out.getvalue()]), media_type="text/csv", headers={"Content-Disposition":"attachment; filename=food_diary_export.csv"})

@app.get("/api/admin/export/excel")
def export_excel(request: Request, db=Depends(get_db)):
    if not get_admin(request, db): return RedirectResponse("/")
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "DiaryData"
    headers = ["ParticipantCode","Date","Day","Status","Age","Year","Group","Baseline_Hb","Post_Hb","Iron_mg","Iron_Score","Water"]+[f"S{i}" for i in range(1,11)]
    ws.append(headers)
    for d in db.query(Diary).all():
        p = d.participant
        ws.append([p.participant_code, str(d.diary_date), d.day_of_week, d.status, p.age, p.college_year, p.group, p.baseline_hb, p.post_hb, d.iron_mg, d.iron_score, d.water_glasses]+[getattr(d,c) for c in COLS])
    ws2 = wb.create_sheet("Summary")
    ws2.append(["Metric","Value"])
    ws2.append(["Total Participants", db.query(Participant).count()])
    ws2.append(["Total Diaries", db.query(Diary).count()])
    ws2.append(["Submitted", db.query(Diary).filter(Diary.status=="submitted").count()])
    all_d = db.query(Diary).all()
    avg = round(sum(x.iron_mg or 0 for x in all_d)/max(1,len(all_d)),1) if all_d else 0
    ws2.append(["Avg Iron mg", avg])
    for ws_ in [ws, ws2]:
        for cell in ws_[1]:
            cell.font = Font(bold=True)
        ws_.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition":"attachment; filename=food_diary_export.xlsx"})
if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)