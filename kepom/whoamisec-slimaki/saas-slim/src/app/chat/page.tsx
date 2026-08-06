'use client';
import { useState, useRef, useEffect, useCallback } from 'react';
import NeuralMesh from '@/components/NeuralMesh';

/* ═══ TYPES ═══ */
interface PlanTask {
  id: number;
  name: string;
  agent: string;
  icon: string;
}

interface TaskState {
  id: number;
  name: string;
  agent: string;
  agentIcon: string;
  engine: string;
  status: 'waiting' | 'executing' | 'reviewing' | 'self_heal' | 'approved' | 'done' | 'error';
  loop: number;
  totalMs: number;
  tokens: number;
  ms?: number;
  review?: { verdict: string; detail: string };
  text: string;
}

interface AuditInfo {
  totalMs: number;
  totalTasks: number;
  totalTokens: number;
  totalChars: number;
  selfHealed: number;
  log: any[];
}

interface Msg {
  id: number;
  role: 'user' | 'assistant';
  text: string;
  globalStatus?: 'planning' | 'executing' | 'done' | 'error';
  plan?: PlanTask[];
  tasks?: TaskState[];
  audit?: AuditInfo;
}

const SUGGESTIONS = [
  { title: 'OSINT Dossier', desc: 'Deep multi-platform intelligence', msg: '/deeposint Analyze @username on all platforms, build full dossier with connections' },
  { title: 'Exploit Chain', desc: 'Full web exploitation', msg: '/aidiface https://target.com — complete exploitation chain from recon to shell' },
  { title: 'Build Tool', desc: 'Full-stack code generation', msg: 'Build a Python multi-threaded port scanner with service detection, output to file' },
  { title: 'Red Team Op', desc: 'Kill chain assessment', msg: '/redteam Full attack scenario for 192.168.1.0/24 with C2 and exfiltration' },
];

/* ═══ HELPERS ═══ */
let _id = 0;
const uid = () => ++_id;


function statusLabel(s: TaskState['status']): { text: string; cls: string; icon: string } {
  switch (s) {
    case 'waiting': return { text: 'QUEUED', cls: 'waiting', icon: '○' };
    case 'executing': return { text: 'EXECUTING', cls: 'executing', icon: '⚡' };
    case 'reviewing': return { text: 'REVIEWING', cls: 'reviewing', icon: '🔍' };
    case 'self_heal': return { text: 'SELF-HEAL', cls: 'self_heal', icon: '🔄' };
    case 'approved': return { text: 'APPROVED', cls: 'approved', icon: '✓' };
    case 'done': return { text: 'DONE', cls: 'approved', icon: '✓' };
    case 'error': return { text: 'ERROR', cls: 'error', icon: '✕' };
  }
}

/* ═══ PLAN DISPLAY ═══ */
function PlanDisplay({ plan, currentTask }: { plan: PlanTask[]; currentTask: number }) {
  return (
    <div className="plan-display">
      <div className="plan-header">
        <span className="plan-icon">⚡</span>
        <span className="plan-title">EXECUTION PLAN</span>
        <span className="plan-count">{plan.length} task{plan.length !== 1 ? 's' : ''}</span>
      </div>
      <div className="plan-tasks">
        {plan.map((t, i) => (
          <div key={t.id} className={`plan-item ${i === currentTask ? 'active' : ''} ${i < currentTask ? 'done' : ''}`}>
            <span className="plan-item-num">{i + 1}</span>
            <span className="plan-item-icon">{t.icon}</span>
            <span className="plan-item-name">{t.name}</span>
            <span className="plan-item-agent">{t.agent}</span>
            {i < currentTask && <span className="plan-item-check">✓</span>}
            {i === currentTask && <span className="plan-item-active spin">⟳</span>}
            {i > currentTask && <span className="plan-item-wait">○</span>}
          </div>
        ))}
      </div>
    </div>
  );
}

/* ═══ TASK BAR ═══ */
function TaskBar({ task, showLabel }: { task: TaskState; showLabel?: boolean }) {
  const st = statusLabel(task.status);
  const isWorking = task.status === 'executing' || task.status === 'reviewing' || task.status === 'self_heal';
  return (
    <div className="task-bar">
      {showLabel !== false && <span className="task-bar-num">#{task.id}</span>}
      <span className="task-bar-icon">{task.agentIcon}</span>
      <span className="task-bar-agent">{task.agent}</span>
      <span className="task-bar-sep">›</span>
      <span className="task-bar-name">{task.name}</span>
      {task.engine && (
        <>
          <span className="task-bar-sep2" />
          <span className="task-bar-engine">{task.engine}</span>
        </>
      )}
      {isWorking && (
        <span className={`status-pill ${st.cls}`}>
          <span className="spin">{st.icon}</span> {st.text}
          {task.loop > 0 && <span style={{ opacity: 0.6 }}> L{task.loop}</span>}
        </span>
      )}
      {!isWorking && task.status !== 'waiting' && (
        <span className={`status-pill ${st.cls}`}>{st.icon} {st.text}</span>
      )}
      {task.totalMs > 0 && !isWorking && (
        <span style={{ fontSize: 10, color: 'var(--text-3)' }}>{task.totalMs}ms</span>
      )}
    </div>
  );
}

/* ═══ REVIEW PANEL ═══ */
function ReviewPanel({ review, loop }: { review: TaskState['review']; loop: number }) {
  if (!review) return null;
  const isOk = review.verdict === 'approved';
  return (
    <div className={`review-panel ${isOk ? 'approved' : 'needs_fix'}`}>
      <div className="review-label">
        {isOk ? '✓ AUTO-APPROVED' : `🔄 SELF-HEAL TRIGGERED (Loop ${loop})`}
      </div>
      <div className="review-text">{review.detail}</div>
    </div>
  );
}

/* ═══ AUDIT BAR ═══ */
function AuditBar({ audit }: { audit: AuditInfo }) {
  if (!audit) return null;
  return (
    <div className="audit-bar">
      <span className="audit-tag tasks">{audit.totalTasks} task{audit.totalTasks !== 1 ? 's' : ''}</span>
      <span className="audit-tag ms">{audit.totalMs}ms</span>
      <span className="audit-tag tokens">{audit.totalTokens} chars</span>
      {audit.selfHealed > 0 && <span style={{ color: 'var(--magenta)' }}>{audit.selfHealed} self-healed</span>}
    </div>
  );
}

/* ═══ RENDER MARKDOWN-LITE ═══ */
function RenderContent({ text }: { text: string }) {
  const parts = text.split(/(```[\s\S]*?```)/g);
  return (
    <div className="msg-content">
      {parts.map((part, i) => {
        if (part.startsWith('```') && part.endsWith('```')) {
          const lines = part.slice(3, -3);
          const firstNl = lines.indexOf('\n');
          const lang = firstNl > 0 ? lines.slice(0, firstNl).trim() : '';
          const code = firstNl > 0 ? lines.slice(firstNl + 1) : lines;
          return <pre key={i}><code>{code}</code></pre>;
        }
        const inlineParts = part.split(/(`[^`]+`)/g);
        return (
          <span key={i}>
            {inlineParts.map((ip, j) => {
              if (ip.startsWith('`') && ip.endsWith('`')) {
                return <code key={j}>{ip.slice(1, -1)}</code>;
              }
              return <span key={j}>{ip}</span>;
            })}
          </span>
        );
      })}
    </div>
  );
}

/* ═══ PROGRESS INDICATOR ═══ */
function GlobalProgress({ status, plan, currentTask }: { status: string; plan?: PlanTask[]; currentTask: number }) {
  if (!plan || plan.length <= 1) return null;
  const pct = Math.round((currentTask / plan.length) * 100);
  return (
    <div className="global-progress">
      <div className="global-progress-bar">
        <div className="global-progress-fill" style={{ width: `${pct}%` }} />
      </div>
      <span className="global-progress-text">
        {status === 'planning' ? 'Planning...' : `Task ${Math.min(currentTask + 1, plan.length)}/${plan.length}`}
      </span>
    </div>
  );
}

/* ═══ MAIN PAGE ═══ */
export default function ChatPage() {
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [meshActive, setMeshActive] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  const taRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }); }, [messages]);

  const onInput = () => {
    const ta = taRef.current;
    if (ta) { ta.style.height = 'auto'; ta.style.height = Math.min(ta.scrollHeight, 120) + 'px'; }
  };

  const send = useCallback(async (textOverride?: string) => {
    const msg = (textOverride || input).trim();
    if (!msg || busy) return;
    setInput('');
    if (taRef.current) taRef.current.style.height = 'auto';
    setBusy(true);
    setMeshActive(true);

    const userMsg: Msg = { id: uid(), role: 'user', text: msg };
    const assistMsg: Msg = { id: uid(), role: 'assistant', text: '', globalStatus: 'planning', plan: undefined, tasks: [] };
    setMessages(prev => [...prev, userMsg, assistMsg]);

    try {
      const res = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: msg,
          history: messages.filter(m => m.role === 'user' || (m.role === 'assistant' && m.text)).slice(-10).map(m => ({ role: m.role, content: m.text })),
        }),
      });

      if (!res.ok || !res.body) throw new Error('Connection failed');
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buf = '';
      let currentTaskIdx = -1;

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });

        const lines = buf.split('\n');
        buf = lines.pop() || '';

        for (const line of lines) {
          if (!line.trim()) continue;
          let event: any;
          try { event = JSON.parse(line); } catch { continue; }

          setMessages(prev => {
            const copy = [...prev];
            const last = { ...copy[copy.length - 1] };
            copy[copy.length - 1] = last;

            // Ensure tasks array
            if (!last.tasks) last.tasks = [];

            switch (event.type) {
              case 'status_global':
                last.globalStatus = event.status;
                break;

              case 'plan': {
                last.plan = event.tasks;
                last.globalStatus = 'executing';
                // Initialize task states as "waiting"
                last.tasks = event.tasks.map((t: PlanTask) => ({
                  id: t.id,
                  name: t.name,
                  agent: t.agent,
                  agentIcon: t.icon,
                  engine: '',
                  status: 'waiting' as const,
                  loop: 0,
                  totalMs: 0,
                  tokens: 0,
                  text: '',
                }));
                currentTaskIdx = -1;
                break;
              }

              case 'task_start': {
                currentTaskIdx = event.taskIdx;
                if (last.tasks && last.tasks[event.taskIdx]) {
                  last.tasks = [...last.tasks];
                  last.tasks[event.taskIdx] = {
                    ...last.tasks[event.taskIdx],
                    status: 'executing',
                    loop: 0,
                    engine: '',
                    text: '',
                  };
                }
                break;
              }

              case 'status': {
                if (last.tasks && last.tasks[event.taskIdx]) {
                  last.tasks = [...last.tasks];
                  last.tasks[event.taskIdx] = {
                    ...last.tasks[event.taskIdx],
                    status: event.status,
                    loop: event.loop,
                  };
                  if (event.status === 'self_heal') {
                    last.tasks[event.taskIdx].text = '';
                  }
                }
                break;
              }

              case 'engine': {
                if (last.tasks && last.tasks[event.taskIdx]) {
                  last.tasks = [...last.tasks];
                  last.tasks[event.taskIdx] = {
                    ...last.tasks[event.taskIdx],
                    engine: event.engine,
                    ms: event.ms,
                  };
                }
                break;
              }

              case 'token': {
                if (last.tasks && last.tasks[event.taskIdx]) {
                  last.tasks = [...last.tasks];
                  const t = last.tasks[event.taskIdx];
                  last.tasks[event.taskIdx] = { ...t, text: t.text + event.text };
                }
                break;
              }

              case 'review': {
                if (last.tasks && last.tasks[event.taskIdx]) {
                  last.tasks = [...last.tasks];
                  last.tasks[event.taskIdx] = {
                    ...last.tasks[event.taskIdx],
                    status: event.verdict === 'approved' ? 'approved' : 'reviewing',
                    review: { verdict: event.verdict, detail: event.detail },
                  };
                }
                break;
              }

              case 'self_heal': {
                if (last.tasks && last.tasks[event.taskIdx]) {
                  last.tasks = [...last.tasks];
                  last.tasks[event.taskIdx] = {
                    ...last.tasks[event.taskIdx],
                    status: 'self_heal',
                    review: { verdict: 'needs_fix', detail: event.issues },
                  };
                }
                break;
              }

              case 'task_done': {
                if (last.tasks && last.tasks[event.taskIdx]) {
                  last.tasks = [...last.tasks];
                  last.tasks[event.taskIdx] = {
                    ...last.tasks[event.taskIdx],
                    status: 'done',
                    totalMs: event.ms,
                    tokens: event.tokens,
                  };
                }
                // Mark next task as current if exists
                if (last.plan && event.taskIdx + 1 < last.plan.length) {
                  currentTaskIdx = event.taskIdx + 1;
                }
                break;
              }

              case 'audit': {
                last.globalStatus = 'done';
                last.audit = event;
                // Combine all task texts into final text
                if (last.tasks) {
                  last.text = last.tasks.map(t => t.text).join('\n\n');
                }
                break;
              }

              case 'error': {
                if (event.taskIdx !== undefined && last.tasks && last.tasks[event.taskIdx]) {
                  last.tasks = [...last.tasks];
                  last.tasks[event.taskIdx] = {
                    ...last.tasks[event.taskIdx],
                    status: 'error',
                    text: `Error: ${event.error}`,
                  };
                } else {
                  last.text = `Error: ${event.error}`;
                  last.globalStatus = 'error';
                }
                break;
              }
            }

            return copy;
          });
        }
      }
    } catch (e: any) {
      setMessages(prev => {
        const copy = [...prev];
        copy[copy.length - 1] = { ...copy[copy.length - 1], text: `Connection error: ${e.message}`, globalStatus: 'error' };
        return copy;
      });
    }

    setBusy(false);
    setMeshActive(false);
  }, [input, busy, messages]);

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); }
  };

  // Get current task index for progress
  const lastMsg = messages[messages.length - 1];
  const currentTaskIdx = lastMsg?.tasks?.findIndex(t => t.status === 'executing' || t.status === 'reviewing' || t.status === 'self_heal') ?? -1;

  return (
    <>
      <NeuralMesh active={meshActive} />
      <div className="agent-shell">
        {/* Top bar */}
        <div className="agent-top">
          <div className="agent-logo">W</div>
          <div className="agent-info">
            <div className="agent-name">WHOAMISec <span>JARVIS</span></div>
            <div className="agent-status">
              <span className="agent-dot" />
              Autonomous Agent — 56 tools, 6 kepom engines, dynamic N-task, closed-loop
            </div>
          </div>
        </div>

        {/* Messages */}
        <div className="msgs">
          {messages.length === 0 && (
            <div className="welcome">
              <div className="welcome-icon">⚡</div>
              <h2>AUTONOMOUS AGENT</h2>
              <p>Plan → Execute N Tasks → Self-Review → Self-Heal → Deliver. Dynamic task decomposition — AI decides how many sub-tasks are needed. Closed-loop control with full audit trail. 56 security tools, 9 neural subagents, 6 kepom AI engines.</p>
              <div className="suggestions">
                {SUGGESTIONS.map((s, i) => (
                  <div className="sug-card" key={i} onClick={() => send(s.msg)}>
                    <div className="sug-title">{s.title}</div>
                    <div className="sug-desc">{s.desc}</div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {messages.map(m => (
            <div className={`msg ${m.role}`} key={m.id}>
              <div className="msg-avatar">{m.role === 'user' ? '👤' : '⚡'}</div>
              <div className="msg-body">
                {m.role === 'user' ? (
                  <div className="msg-bubble">{m.text}</div>
                ) : (
                  <>
                    {/* Global progress */}
                    {m.globalStatus === 'planning' && !m.plan && (
                      <div className="plan-loading">
                        <span className="spin">⟳</span> Analyzing request, decomposing into tasks...
                      </div>
                    )}

                    {/* Plan display */}
                    {m.plan && m.plan.length > 1 && (
                      <PlanDisplay plan={m.plan} currentTask={currentTaskIdx >= 0 ? currentTaskIdx : m.tasks?.filter(t => t.status === 'done').length || 0} />
                    )}

                    {/* Global progress bar */}
                    {m.plan && m.plan.length > 1 && (
                      <GlobalProgress status={m.globalStatus || 'done'} plan={m.plan} currentTask={currentTaskIdx >= 0 ? currentTaskIdx : m.tasks?.filter(t => t.status === 'done').length || 0} />
                    )}

                    {/* Task bars */}
                    {m.tasks && m.tasks.map((task, idx) => (
                      <div key={task.id} className="task-block">
                        <TaskBar task={task} showLabel={m.tasks && m.tasks.length > 1} />
                        {task.review && task.status !== 'self_heal' && (
                          <ReviewPanel review={task.review} loop={task.loop} />
                        )}
                        {task.text ? (
                          <RenderContent text={task.text} />
                        ) : (task.status === 'executing' || task.status === 'reviewing' || task.status === 'self_heal') ? (
                          <div className="typing-dots"><span /><span /><span /></div>
                        ) : null}
                      </div>
                    ))}

                    {/* Single task (no plan) or fallback text */}
                    {!m.tasks?.length && m.text && m.globalStatus !== 'planning' && (
                      <RenderContent text={m.text} />
                    )}

                    {/* Audit */}
                    {m.audit && <AuditBar audit={m.audit} />}
                  </>
                )}
              </div>
            </div>
          ))}
          <div ref={endRef} />
        </div>

        {/* Input */}
        <div className="input-area">
          <div className="input-wrap">
            <textarea
              ref={taRef}
              value={input}
              onChange={e => { setInput(e.target.value); onInput(); }}
              onKeyDown={onKey}
              placeholder="Describe any task — AI decomposes into N sub-tasks automatically..."
              rows={1}
              disabled={busy}
            />
            <button
              className={`send-btn ${input.trim() && !busy ? 'active' : ''}`}
              onClick={() => send()}
              disabled={busy || !input.trim()}
            >
              {busy ? <span className="spin">⟳</span> : '→'}
            </button>
          </div>
          <div className="input-hint">
            /deeposint · /aidiface · /codebuild · /redteam — or describe anything
          </div>
        </div>
      </div>
    </>
  );
}