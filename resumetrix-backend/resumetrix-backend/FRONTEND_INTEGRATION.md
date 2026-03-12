# Frontend Integration Guide
## How to connect your existing Resumetrix React app to the new backend

---

## Step 1 — Replace geminiService.ts

Copy `apiService.ts` (provided) to:
```
resumetrix/services/apiService.ts
```

Then in every file that imports from `geminiService.ts`, change:
```ts
// OLD
import { analyzeResume } from '../services/geminiService';

// NEW  
import { analyzeResume } from '../services/apiService';
```

---

## Step 2 — Add environment variable

Create `.env.local` in your React project root:
```
VITE_API_URL=http://localhost:8000
```

After deploying backend to Render, change to:
```
VITE_API_URL=https://your-app-name.onrender.com
```

---

## Step 3 — Fix Auth (AuthContext.tsx)

Replace Firebase auth with your new backend auth.
Find where you call Firebase signIn/signUp and replace with:

```ts
import { loginUser, registerUser, logoutUser } from '../services/apiService';

// Login
const handleLogin = async (email, password) => {
  const data = await loginUser(email, password);
  setUser(data.user);  // data = { token, user: { id, email, name } }
};

// Register
const handleRegister = async (email, password, name) => {
  const data = await registerUser(email, password, name);
  setUser(data.user);
};

// Logout
const handleLogout = () => {
  logoutUser();
  setUser(null);
};
```

---

## Step 4 — Fix File Upload

Your `fileParser.ts` does browser-side PDF parsing.
Replace with the backend parser for better reliability:

```ts
import { parseResumeFile } from '../services/apiService';

// In your upload handler:
const handleFileUpload = async (file: File) => {
  const text = await parseResumeFile(file);  // Backend parses PDF/DOCX
  setResumeText(text);
};
```

---

## Step 5 — Remove API Key from Frontend

Delete or empty `.env.local` entry:
```
# DELETE THIS LINE - no longer needed
VITE_GEMINI_API_KEY=...
```

The API key now lives ONLY in your Render backend environment variables.

---

## Step 6 — Fix HireFireDisplay.tsx

Change "Hire/Fire" to professional ATS language:

```tsx
// OLD
<div>Hire: {score}%</div>
<div>Fire: {100-score}%</div>

// NEW
<div>ATS Match Score: {score}%</div>
<div className="verdict">{result.verdict}</div>
```

---

## What Each File Maps To

| Your existing component | What it needs from backend |
|------------------------|---------------------------|
| AnalysisResultDisplay.tsx | /api/analyze → result JSON |
| InterviewPrepDisplay.tsx | /api/interview/generate |
| JdAnalysisDisplay.tsx | /api/jd/analyze |
| RexaChatModal.tsx | /api/chat/rexa |
| AuthModal.tsx | /api/auth/login + /api/auth/register |
| Dashboard.tsx | /api/history |

---

## Deployment Checklist

- [ ] Backend deployed on Render with GEMINI_API_KEY set
- [ ] Frontend .env.local updated with Render URL  
- [ ] Frontend deployed on Vercel
- [ ] Test full flow: Register → Upload Resume → Analyze → View Results
- [ ] Remove serviceAccountKey.json from repo (CRITICAL)
- [ ] Add serviceAccountKey.json to .gitignore
