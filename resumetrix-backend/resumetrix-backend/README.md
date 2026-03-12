# Resumetrix Backend API v2.0

FastAPI backend — secure, persistent, production-ready.

## Setup (Local)

```bash
cd resumetrix-backend
pip install -r requirements.txt
cp .env.example .env
# Add your GEMINI_API_KEY to .env
uvicorn main:app --reload --port 8000
```

API docs available at: http://localhost:8000/docs

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | /api/auth/register | Register new user |
| POST | /api/auth/login | Login, get JWT token |
| POST | /api/resume/parse | Upload PDF/DOCX → get text |
| POST | /api/analyze | Analyze resume (+ optional JD) |
| POST | /api/jd/analyze | Extract JD keywords |
| POST | /api/interview/generate | Generate interview questions |
| POST | /api/chat/rexa | Chat with Rexa AI |
| GET  | /api/history | Get user's analysis history |

## Deploy to Render

1. Push this folder to GitHub
2. Go to render.com → New Web Service
3. Connect your repo
4. Add environment variables: GEMINI_API_KEY, JWT_SECRET
5. Deploy — get your live URL

## Frontend Integration

Replace your geminiService.ts calls with:
```
const API_BASE = "https://your-render-url.onrender.com"
```

See `FRONTEND_INTEGRATION.md` for exact changes needed.
