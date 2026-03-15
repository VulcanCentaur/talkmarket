import express from "express";
import cors from "cors";
import dotenv from "dotenv";
import crypto from "crypto";

dotenv.config({ path: "../../.env" });

const app = express();
const port = Number(process.env.API_PORT || 5000);
const llmUrl = process.env.LLM_SERVICE_URL || "http://127.0.0.1:8000";
const sessions = new Map();
const MAX_HISTORY = 12;

app.use(cors());
app.use(express.json({ limit: "1mb" }));

app.get("/health", (req, res) => {
  res.json({ ok: true });
});

app.post("/api/query", async (req, res) => {
  try {
    const {
      query,
      mode = "voice",
      locale = "en-IN",
      session_id: providedSessionId
    } = req.body || {};

    if (!query || typeof query !== "string") {
      return res.status(400).json({ error: "Missing query" });
    }

    const sessionId = providedSessionId || crypto.randomUUID();
    const history = sessions.get(sessionId) || [];

    const response = await fetch(`${llmUrl}/query`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, mode, locale, session_id: sessionId, history })
    });

    if (!response.ok) {
      return res.status(502).json({ error: "LLM service error" });
    }

    const data = await response.json();
    const updatedHistory = history.concat([
      { role: "user", content: query },
      { role: "assistant", content: data.answer || "" }
    ]);
    const trimmed = updatedHistory.slice(-MAX_HISTORY);
    sessions.set(sessionId, trimmed);
    res.json({ ...data, session_id: sessionId });
  } catch (err) {
    res.status(500).json({ error: "Server error" });
  }
});

app.post("/api/session/reset", (req, res) => {
  const { session_id: providedSessionId } = req.body || {};
  if (providedSessionId) {
    sessions.delete(providedSessionId);
  }
  const newSessionId = crypto.randomUUID();
  sessions.set(newSessionId, []);
  res.json({ ok: true, session_id: newSessionId });
});

app.listen(port, () => {
  console.log(`API listening on ${port}`);
});
