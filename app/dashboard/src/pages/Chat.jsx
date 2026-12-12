import React, { useState } from 'react';
import { sendChatMessage } from '../api/client';
import { Send, Bot, User, BookOpen, AlertCircle } from 'lucide-react';

export default function Chat() {
  const [messages, setMessages] = useState([
    {
      id: 1,
      sender: 'bot',
      text: "Hi! I'm the CholeraWatch assistant. Ask me about cholera in Bangladesh: when the busy seasons are, how floods and rain affect it, what the weekly model forecasts and whether its outbreak alarm is on, or how to prevent it.",
      sources: []
    }
  ]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSend = async (e) => {
    e.preventDefault();
    if (!input.trim() || loading) return;

    const userMsg = { id: Date.now(), sender: 'user', text: input.trim() };
    setMessages(prev => [...prev, userMsg]);
    const currentQuery = input.trim();
    setInput('');
    setLoading(true);

    try {
      const res = await sendChatMessage(currentQuery);
      const botMsg = {
        id: Date.now() + 1,
        sender: 'bot',
        text: res.answer || (res.error ? `Error: ${res.error}` : 'No response generated.'),
        sources: res.sources || []
      };
      setMessages(prev => [...prev, botMsg]);
    } catch (err) {
      setMessages(prev => [
        ...prev,
        {
          id: Date.now() + 1,
          sender: 'bot',
          text: `Error connecting to RAG service: ${err.message}. Ensure FastAPI and Ollama (qwen2.5) are running.`,
          sources: []
        }
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ maxWidth: '950px', margin: '0 auto' }}>
      <div style={{ marginBottom: '1.25rem' }}>
        <h2>Ask-the-Data Decision Support Chat (RAG)</h2>
        <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>
          Grounding queries over icddr,b publications, WHO guidelines, and World Bank project appraisal documents
        </p>
      </div>

      <div className="chat-container">
        <div className="chat-messages">
          {messages.map((m) => (
            <div
              key={m.id}
              className={`message ${m.sender === 'user' ? 'message-user' : 'message-bot'}`}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', marginBottom: '0.4rem', fontSize: '0.75rem', opacity: 0.8 }}>
                {m.sender === 'user' ? <User size={14} /> : <Bot size={14} />}
                <span>{m.sender === 'user' ? 'You (Planner)' : 'CholeraWatch (Qwen 2.5 RAG)'}</span>
              </div>
              <div style={{ whiteSpace: 'pre-wrap' }}>{m.text}</div>

              {m.sources && m.sources.length > 0 && (
                <div style={{ marginTop: '0.75rem', paddingTop: '0.5rem', borderTop: '1px solid var(--border)', fontSize: '0.75rem' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.3rem', color: 'var(--info)', fontWeight: 600, marginBottom: '0.25rem' }}>
                    <BookOpen size={13} /> Grounded Sources:
                  </div>
                  <ul style={{ paddingLeft: '1.2rem', margin: 0, color: 'var(--text-muted)' }}>
                    {m.sources.map((s, idx) => (
                      <li key={idx}>
                        {s.source} {s.score ? `(Relevance: ${(s.score * 100).toFixed(0)}%)` : ''}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          ))}
          {loading && (
            <div className="message message-bot" style={{ fontStyle: 'italic', color: 'var(--text-muted)' }}>
              Retrieving relevant passages and querying Qwen 2.5...
            </div>
          )}
        </div>

        <form className="chat-input-bar" onSubmit={handleSend}>
          <input
            type="text"
            className="chat-input"
            placeholder="Ask about flood thresholds, icddr,b findings, or high-risk district profiles..."
            value={input}
            onChange={(e) => setInput(e.target.value)}
            disabled={loading}
          />
          <button type="submit" className="btn-primary" disabled={loading || !input.trim()}>
            <Send size={16} /> Send
          </button>
        </form>
      </div>

      <div style={{ marginTop: '1rem', fontSize: '0.8rem', color: 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
        <AlertCircle size={14} /> Guardrails active: Medical diagnosis queries and speculative ungrounded claims are automatically filtered.
      </div>
    </div>
  );
}
