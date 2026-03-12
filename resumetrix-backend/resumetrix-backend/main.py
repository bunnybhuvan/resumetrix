from fastapi import FastAPI, HTTPException, UploadFile, File, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from typing import Optional, List
import google.generativeai as genai
import os, json, sqlite3, hashlib, jwt, fitz, io
from datetime import datetime, timedelta
from docx import Document as DocxDocument

app = FastAPI(title="Resumetrix API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Change to your Vercel URL in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── CONFIG ───────────────────────────────────────────────────────────────────
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
JWT_SECRET     = os.getenv("JWT_SECRET", "resumetrix-secret-change-in-prod")
MODEL_NAME     = "gemini-1.5-flash"   # Fixed from wrong model name

genai.configure(api_key=GEMINI_API_KEY)
model = genai.GenerativeModel(MODEL_NAME)

# ─── DATABASE ─────────────────────────────────────────────────────────────────
def get_db():
    conn = sqlite3.connect("resumetrix.db", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            name TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS analyses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            resume_text TEXT,
            jd_text TEXT,
            result_json TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS interview_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            questions_json TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );
    """)
    conn.commit()
    conn.close()

init_db()

# ─── AUTH HELPERS ─────────────────────────────────────────────────────────────
security = HTTPBearer(auto_error=False)

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

def create_token(user_id: int, email: str) -> str:
    payload = {
        "user_id": user_id,
        "email": email,
        "exp": datetime.utcnow() + timedelta(days=7)
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")

def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    if not credentials:
        return None
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=["HS256"])
        return payload
    except:
        return None

# ─── SCHEMAS ──────────────────────────────────────────────────────────────────
class RegisterRequest(BaseModel):
    email: str
    password: str
    name: Optional[str] = ""

class LoginRequest(BaseModel):
    email: str
    password: str

class AnalyzeRequest(BaseModel):
    resume_text: str
    jd_text: Optional[str] = ""

class InterviewRequest(BaseModel):
    resume_text: str
    jd_text: Optional[str] = ""

class JdRequest(BaseModel):
    jd_text: str

class ChatRequest(BaseModel):
    message: str
    context: Optional[str] = ""
    history: Optional[List[dict]] = []

# ─── AUTH ROUTES ──────────────────────────────────────────────────────────────
@app.post("/api/auth/register")
def register(req: RegisterRequest):
    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO users (email, password_hash, name) VALUES (?, ?, ?)",
            (req.email, hash_password(req.password), req.name)
        )
        conn.commit()
        user = conn.execute("SELECT * FROM users WHERE email=?", (req.email,)).fetchone()
        token = create_token(user["id"], user["email"])
        return {"token": token, "user": {"id": user["id"], "email": user["email"], "name": user["name"]}}
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=400, detail="Email already registered")
    finally:
        conn.close()

@app.post("/api/auth/login")
def login(req: LoginRequest):
    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE email=? AND password_hash=?",
        (req.email, hash_password(req.password))
    ).fetchone()
    conn.close()
    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = create_token(user["id"], user["email"])
    return {"token": token, "user": {"id": user["id"], "email": user["email"], "name": user["name"]}}

# ─── FILE PARSING ─────────────────────────────────────────────────────────────
@app.post("/api/resume/parse")
async def parse_resume(file: UploadFile = File(...)):
    content = await file.read()
    text = ""
    try:
        if file.filename.endswith(".pdf"):
            pdf = fitz.open(stream=content, filetype="pdf")
            for page in pdf:
                text += page.get_text()
        elif file.filename.endswith(".docx"):
            doc = DocxDocument(io.BytesIO(content))
            text = "\n".join([p.text for p in doc.paragraphs])
        else:
            text = content.decode("utf-8", errors="ignore")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse file: {str(e)}")
    
    if not text.strip():
        raise HTTPException(status_code=400, detail="Could not extract text from file")
    
    return {"text": text.strip()}

# ─── CORE ANALYSIS ────────────────────────────────────────────────────────────
@app.post("/api/analyze")
def analyze_resume(req: AnalyzeRequest, user=Depends(get_current_user)):
    if not req.resume_text.strip():
        raise HTTPException(status_code=400, detail="Resume text is required")

    if req.jd_text:
        prompt = f"""You are Resumetrix, an expert ATS and career coach AI.

Analyze this resume AGAINST the provided Job Description.

JOB DESCRIPTION:
{req.jd_text}

RESUME:
{req.resume_text}

Return ONLY valid JSON with this exact structure:
{{
  "jobReadinessScore": <integer 0-100, match percentage>,
  "atsScore": <integer 0-100, keyword optimization>,
  "summary": "<2-3 sentence gap analysis summary>",
  "suggestions": [
    {{"area": "<area>", "suggestion": "<actionable fix>"}}
  ],
  "jobRoles": ["<role1>", "<role2>", "<role3>"],
  "missingKeywords": ["<keyword1>", "<keyword2>", "...up to 10"],
  "matchedKeywords": ["<keyword1>", "<keyword2>", "...keywords found in both"],
  "suggestedTemplates": [
    {{"templateName": "<name>", "reasoning": "<why>"}}
  ],
  "strengthAreas": ["<strong area 1>", "<strong area 2>"],
  "verdict": "Strong" | "Moderate" | "Weak"
}}"""
    else:
        prompt = f"""You are Resumetrix, an expert ATS and career coach AI.

Analyze this resume for ATS compatibility, clarity, and job readiness.

RESUME:
{req.resume_text}

Return ONLY valid JSON with this exact structure:
{{
  "jobReadinessScore": <integer 0-100>,
  "atsScore": <integer 0-100>,
  "summary": "<2-3 sentence analysis>",
  "suggestions": [
    {{"area": "<area>", "suggestion": "<actionable fix>"}}
  ],
  "jobRoles": ["<role1>", "<role2>", "<role3>"],
  "missingKeywords": ["<missing skill 1>", "...up to 8"],
  "matchedKeywords": ["<strong keyword 1>", "...present skills"],
  "suggestedTemplates": [
    {{"templateName": "<name>", "reasoning": "<why>"}}
  ],
  "strengthAreas": ["<strong area 1>", "<strong area 2>"],
  "verdict": "Strong" | "Moderate" | "Weak"
}}"""

    try:
        response = model.generate_content(prompt)
        raw = response.text.strip()
        # Clean markdown code blocks if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        result = json.loads(raw.strip())
    except json.JSONDecodeError:
        raise HTTPException(status_code=500, detail="AI returned invalid response. Please retry.")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")

    # Save to history if user is logged in
    if user:
        conn = get_db()
        conn.execute(
            "INSERT INTO analyses (user_id, resume_text, jd_text, result_json) VALUES (?, ?, ?, ?)",
            (user["user_id"], req.resume_text[:2000], req.jd_text, json.dumps(result))
        )
        conn.commit()
        conn.close()

    return result

# ─── JD ANALYSIS ──────────────────────────────────────────────────────────────
@app.post("/api/jd/analyze")
def analyze_jd(req: JdRequest):
    prompt = f"""Extract structured data from this Job Description. Return ONLY valid JSON:

{{
  "job_title": "<title>",
  "seniority": "<Junior|Mid|Senior|Lead>",
  "role_type": "<Full-time|Contract|Internship>",
  "location_type": "<Remote|Hybrid|On-site>",
  "hard_skills": ["<skill1>", "..."],
  "soft_skills": ["<skill1>", "..."],
  "tools_technologies": ["<tool1>", "..."],
  "domains_or_industries": ["<domain1>", "..."],
  "certifications": ["<cert1>", "..."],
  "must_have_keywords": ["<keyword1>", "..."],
  "nice_to_have_keywords": ["<keyword1>", "..."],
  "all_keywords_flat": ["<all combined keywords>"]
}}

JOB DESCRIPTION:
{req.jd_text}"""

    try:
        response = model.generate_content(prompt)
        raw = response.text.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        return json.loads(raw.strip())
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"JD analysis failed: {str(e)}")

# ─── INTERVIEW PREP ───────────────────────────────────────────────────────────
@app.post("/api/interview/generate")
def generate_interview(req: InterviewRequest, user=Depends(get_current_user)):
    prompt = f"""Generate 12 interview questions for this candidate. Return ONLY valid JSON array:

[
  {{
    "question": "<question>",
    "shortAnswer": "<1-2 sentence answer>",
    "detailedAnswer": "<STAR method detailed answer>",
    "type": "technical" | "hr" | "project-based"
  }}
]

{"JD:\n" + req.jd_text if req.jd_text else ""}
RESUME:
{req.resume_text}

Mix technical, behavioral, and project-based questions. Make them specific to this resume."""

    try:
        response = model.generate_content(prompt)
        raw = response.text.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        result = json.loads(raw.strip())
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Interview prep failed: {str(e)}")

    if user:
        conn = get_db()
        conn.execute(
            "INSERT INTO interview_sessions (user_id, questions_json) VALUES (?, ?)",
            (user["user_id"], json.dumps(result))
        )
        conn.commit()
        conn.close()

    return result

# ─── REXA CHAT ────────────────────────────────────────────────────────────────
@app.post("/api/chat/rexa")
def rexa_chat(req: ChatRequest):
    history_text = ""
    for msg in req.history[-6:]:  # Last 6 messages for context
        role = "User" if msg.get("role") == "user" else "Rexa"
        history_text += f"{role}: {msg.get('text', '')}\n"

    prompt = f"""You are Rexa, Resumetrix's AI career coach. You are professional, concise, and genuinely helpful.

{f'Context about user: {req.context}' if req.context else ''}
{f'Previous conversation:{chr(10)}{history_text}' if history_text else ''}

User: {req.message}

Respond as Rexa. Be direct, helpful, max 3 paragraphs."""

    try:
        response = model.generate_content(prompt)
        return {"response": response.text.strip()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Chat failed: {str(e)}")

# ─── HISTORY ──────────────────────────────────────────────────────────────────
@app.get("/api/history")
def get_history(user=Depends(get_current_user)):
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required")
    conn = get_db()
    rows = conn.execute(
        "SELECT id, jd_text, result_json, created_at FROM analyses WHERE user_id=? ORDER BY created_at DESC LIMIT 10",
        (user["user_id"],)
    ).fetchall()
    conn.close()
    return [{"id": r["id"], "jd_text": r["jd_text"], "result": json.loads(r["result_json"]), "created_at": r["created_at"]} for r in rows]

# ─── HEALTH ───────────────────────────────────────────────────────────────────
@app.get("/")
def health():
    return {"status": "Resumetrix API is live", "version": "2.0.0"}
