/**
 * RESUMETRIX - API Service v2.0
 * Drop-in replacement for geminiService.ts
 * All AI calls now go through your secure FastAPI backend
 * API key is NEVER exposed to the browser
 */

import type { AnalysisResult, InterviewPrepResult, ChatMessage, JdAnalysisResult } from '../types';

// ── CHANGE THIS TO YOUR RENDER URL AFTER DEPLOYMENT ──────────────────────────
const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

// ── AUTH TOKEN HELPER ─────────────────────────────────────────────────────────
const getToken = (): string | null => localStorage.getItem("resumetrix_token");

const authHeaders = (): Record<string, string> => {
  const token = getToken();
  return token
    ? { "Content-Type": "application/json", Authorization: `Bearer ${token}` }
    : { "Content-Type": "application/json" };
};

// ── AUTH ──────────────────────────────────────────────────────────────────────
export const registerUser = async (email: string, password: string, name?: string) => {
  const res = await fetch(`${API_BASE}/api/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password, name }),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "Registration failed");
  }
  const data = await res.json();
  localStorage.setItem("resumetrix_token", data.token);
  return data;
};

export const loginUser = async (email: string, password: string) => {
  const res = await fetch(`${API_BASE}/api/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "Login failed");
  }
  const data = await res.json();
  localStorage.setItem("resumetrix_token", data.token);
  return data;
};

export const logoutUser = () => {
  localStorage.removeItem("resumetrix_token");
};

// ── FILE PARSING ──────────────────────────────────────────────────────────────
export const parseResumeFile = async (file: File): Promise<string> => {
  const formData = new FormData();
  formData.append("file", file);
  const res = await fetch(`${API_BASE}/api/resume/parse`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) throw new Error("Failed to parse resume file");
  const data = await res.json();
  return data.text;
};

// ── CORE ANALYSIS ─────────────────────────────────────────────────────────────
export const analyzeResume = async (
  resumeText: string,
  jdText?: string
): Promise<AnalysisResult> => {
  if (!resumeText.trim()) throw new Error("Resume text cannot be empty.");

  const res = await fetch(`${API_BASE}/api/analyze`, {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify({ resume_text: resumeText, jd_text: jdText || "" }),
  });

  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "Analysis failed. Please try again.");
  }

  return res.json() as Promise<AnalysisResult>;
};

// ── JD EXTRACTION ─────────────────────────────────────────────────────────────
export const extractJdKeywords = async (jdText: string): Promise<JdAnalysisResult> => {
  if (!jdText.trim()) throw new Error("JD text cannot be empty.");

  const res = await fetch(`${API_BASE}/api/jd/analyze`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ jd_text: jdText }),
  });

  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "JD analysis failed.");
  }

  return res.json() as Promise<JdAnalysisResult>;
};

// ── INTERVIEW PREP ────────────────────────────────────────────────────────────
export const generateInterviewQuestions = async (
  resumeText: string,
  jdText?: string
): Promise<InterviewPrepResult> => {
  const res = await fetch(`${API_BASE}/api/interview/generate`, {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify({ resume_text: resumeText, jd_text: jdText || "" }),
  });

  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "Failed to generate interview questions.");
  }

  return res.json() as Promise<InterviewPrepResult>;
};

// ── REXA CHAT ─────────────────────────────────────────────────────────────────
export const getRexaResponse = async (
  history: ChatMessage[],
  newMessage: string,
  context?: string
): Promise<string> => {
  const res = await fetch(`${API_BASE}/api/chat/rexa`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      message: newMessage,
      context: context || "",
      history: history.map((m) => ({ role: m.role, text: m.text })),
    }),
  });

  if (!res.ok) throw new Error("Rexa is unavailable. Please try again.");

  const data = await res.json();
  return data.response;
};

// ── CONTENT SUGGESTION ────────────────────────────────────────────────────────
export const generateContentSuggestion = async (
  field: string,
  context: string
): Promise<string[]> => {
  try {
    const res = await fetch(`${API_BASE}/api/chat/rexa`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: `Generate 3 concise suggestions for the '${field}' section of a resume. Context: "${context}". Return as numbered list.`,
        context: "",
        history: [],
      }),
    });
    const data = await res.json();
    // Parse numbered list into array
    const lines = data.response.split("\n").filter((l: string) => l.trim());
    return lines.slice(0, 3);
  } catch {
    return [
      "Focus on your measurable achievements.",
      "Quantify your impact using percentages or numbers.",
      "Include relevant industry keywords.",
    ];
  }
};

// ── HISTORY ───────────────────────────────────────────────────────────────────
export const getAnalysisHistory = async () => {
  const res = await fetch(`${API_BASE}/api/history`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Failed to fetch history");
  return res.json();
};
