import React, { useEffect, useRef, useState } from "react";

const API_URL = import.meta.env.VITE_API_URL || "http://localhost:5001/api/query";

export default function App() {
  const [transcript, setTranscript] = useState("");
  const [response, setResponse] = useState("");
  const [isListening, setIsListening] = useState(false);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("idle");
  const [sessionId, setSessionId] = useState(
    () => window.localStorage.getItem("talkmarket_session_id") || ""
  );
  const recognitionRef = useRef(null);

  useEffect(() => {
    const SpeechRecognition =
      window.SpeechRecognition || window.webkitSpeechRecognition;

    if (!SpeechRecognition) {
      setError("Speech recognition is not supported in this browser.");
      return;
    }

    const recognition = new SpeechRecognition();
    recognition.lang = "en-IN";
    recognition.interimResults = true;
    recognition.continuous = false;

    recognition.onresult = (event) => {
      const text = Array.from(event.results)
        .map((result) => result[0].transcript)
        .join(" ");
      setTranscript(text);
    };

    recognition.onerror = (event) => {
      setError(event.error || "Speech recognition error");
      setIsListening(false);
    };

    recognition.onend = () => {
      setIsListening(false);
    };

    recognitionRef.current = recognition;
  }, []);

  const toggleListening = () => {
    setError("");
    if (!recognitionRef.current) return;

    if (isListening) {
      recognitionRef.current.stop();
      setIsListening(false);
      return;
    }

    setTranscript("");
    recognitionRef.current.start();
    setIsListening(true);
  };

  const submitQuery = async () => {
    setError("");
    setResponse("");
    setStatus("received");

    if (!transcript.trim()) {
      setError("Say something about the market first.");
      setStatus("error");
      return;
    }

    try {
      setStatus("thinking");
      const res = await fetch(API_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          query: transcript,
          mode: "voice",
          locale: "en-IN",
          session_id: sessionId || undefined
        })
      });

      if (!res.ok) {
        const text = await res.text();
        throw new Error(text || "Request failed");
      }

      const data = await res.json();
      setResponse(data.answer || "No answer returned.");
      if (data.session_id) {
        setSessionId(data.session_id);
        window.localStorage.setItem("talkmarket_session_id", data.session_id);
      }
      setStatus("answered");
    } catch (err) {
      setError(err.message || "Request failed");
      setStatus("error");
    }
  };

  return (
    <div className="app">
      <header>
        <h1>TalkMarket</h1>
        <p>Voice-first stock market Q&A</p>
      </header>

      <section className="panel">
        <div className="controls">
          <button className={isListening ? "active" : ""} onClick={toggleListening}>
            {isListening ? "Stop" : "Speak"}
          </button>
          <button onClick={submitQuery}>Ask</button>
        </div>
        <div className="status">
          {status === "idle" && "Ready"}
          {status === "received" && "Question received"}
          {status === "thinking" && "Thinking of an answer"}
          {status === "answered" && "Answered"}
          {status === "error" && "Error"}
        </div>
        <textarea
          value={transcript}
          onChange={(e) => setTranscript(e.target.value)}
          placeholder="Your question will appear here. You can also type."
          rows={4}
        />
      </section>

      <section className="panel">
        <h2>Answer</h2>
        <div className="answer">{response || "Waiting for a question."}</div>
      </section>

      {error && <div className="error">{error}</div>}
    </div>
  );
}
