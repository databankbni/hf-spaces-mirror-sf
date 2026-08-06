import { NextRequest, NextResponse } from 'next/server';
import { runAutonomousAgent, getSystemStats } from '@/lib/tools/whoamisec-tools';
import type { AgentEvent } from '@/lib/agents';

export const maxDuration = 300;

export async function POST(req: NextRequest) {
  try {
    const { message, history } = await req.json();
    if (!message || typeof message !== 'string') {
      return NextResponse.json({ error: 'Message required' }, { status: 400 });
    }

    const text = message.trim();
    const enc = new TextEncoder();

    const stream = new ReadableStream({
      async start(ctrl) {
        const send = (d: object) => {
          try { ctrl.enqueue(enc.encode(JSON.stringify(d) + '\n')); } catch {}
        };

        // Keepalive heartbeat — prevents HF Spaces proxy from killing idle connections
        // CPU inference on Qwythos takes 60-180s; HF proxy kills connections after ~60s idle
        const heartbeat = setInterval(() => {
          try { ctrl.enqueue(enc.encode('\n')); } catch { clearInterval(heartbeat); }
        }, 15000); // Every 15 seconds

        send({ type: 'status_global', status: 'agent_planning', ts: Date.now() });
        send({ type: 'heartbeat_confirmed', ts: Date.now() });

        try {
          // ══ AGENT FRAMEWORK v6.0 — Autonomous Plan + Execute ══
          const { result, plan } = await runAutonomousAgent(text, (event: AgentEvent) => {
            // Forward all agent events as NDJSON
            send(event);
          });

          clearInterval(heartbeat);
          ctrl.close();
        } catch (e: any) {
          clearInterval(heartbeat);
          send({ type: 'error', error: e.message, ts: Date.now() });
          ctrl.close();
        }
      },
    });

    return new Response(stream, {
      headers: {
        'Content-Type': 'text/plain; charset=utf-8',
        'Cache-Control': 'no-cache, no-transform',
        'Connection': 'keep-alive',
        'X-Accel-Buffering': 'no',
      },
    });
  } catch (e: any) {
    return NextResponse.json({ error: e.message }, { status: 500 });
  }
}

// Health/status endpoint
export async function GET() {
  const stats = getSystemStats();
  return NextResponse.json({
    status: 'online',
    service: 'WHOAMISecAI JARVIS v6.0',
    agentFramework: stats,
    features: [
      'autonomous-planning', 'parallel-pipelines', 'phase-execution',
      'self-heal', 'subagent-spawning', 'agent-factory',
      `${stats.phases}+phases`, `${stats.pipelines}+pipelines`,
      `${stats.agents}+agents`, `${stats.subagents}+subagents`,
      'race-parallel-engines', 'vision-ai',
    ],
  });
}