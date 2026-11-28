import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";

export default function ChatPanel() {
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      content: "Ask me anything about your budget — balances, spending, or whether you can afford something.",
    },
  ]);
  const [history, setHistory] = useState([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const scrollRef = useRef(null);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages]);

  async function send() {
    const text = input.trim();
    if (!text || sending) return;
    setInput("");
    setMessages((m) => [...m, { role: "user", content: text }]);
    setSending(true);
    try {
      const res = await api.chat(text, history);
      setHistory(res.history);
      setMessages((m) => [...m, { role: "assistant", content: res.reply }]);
    } catch (err) {
      setMessages((m) => [
        ...m,
        { role: "assistant", content: `Couldn't reach the assistant: ${err.message}` },
      ]);
    } finally {
      setSending(false);
    }
  }

  function handleKeyDown(e) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  }

  return (
    <div
      className="gadget"
      style={{ display: "flex", flexDirection: "column", height: "100%" }}
    >
      <div className="gadget-titlebar">
        <span className="gadget-title">Ask budgetbrain</span>
      </div>

      <div
        ref={scrollRef}
        className="gadget-body"
        style={{
          flex: 1,
          overflowY: "auto",
          display: "flex",
          flexDirection: "column",
          gap: 10,
          minHeight: 0,
        }}
      >
        {messages.map((m, i) => (
          <div
            key={i}
            style={{
              alignSelf: m.role === "user" ? "flex-end" : "flex-start",
              maxWidth: "85%",
              fontSize: 13,
              lineHeight: 1.5,
              padding: "9px 12px",
              borderRadius: 12,
              background:
                m.role === "user"
                  ? "linear-gradient(to bottom, rgba(255,255,255,0.25), var(--aero-blue-dark))"
                  : "rgba(6, 20, 40, 0.4)",
              border: "1px solid var(--glass-border-soft)",
              color: "var(--text-bright)",
            }}
          >
            {m.content}
          </div>
        ))}
        {sending && (
          <div className="text-muted" style={{ fontSize: 12, fontStyle: "italic" }}>
            thinking…
          </div>
        )}
      </div>

      <div
        style={{
          display: "flex",
          gap: 8,
          padding: 12,
          borderTop: "1px solid var(--glass-border-soft)",
        }}
      >
        <input
          className="aero-input"
          style={{ flex: 1 }}
          placeholder="Can I afford…?"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
        />
        <button className="aero-btn" onClick={send} disabled={sending}>
          Send
        </button>
      </div>
    </div>
  );
}
