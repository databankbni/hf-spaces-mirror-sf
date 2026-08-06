// ═══════════════════════════════════════════════════════════════
// WHOAMISecAI JARVIS v6.0 — Parallel Pipeline Executor
// Executes pipelines concurrently, phases within pipelines,
// spawns subagents, streams events in real-time
// ═══════════════════════════════════════════════════════════════

import type {
  ExecutionPlan, ExecutablePipeline, ExecutablePhase,
  AgentEvent, EventCallback, AgentDefinition,
} from './types';

// ─── Executor Config ───
const CONFIG = {
  maxLoops: 2,           // Self-heal max retries per phase
  maxParallelPipelines: 4, // Max concurrent pipelines
  maxParallelPhases: 3,   // Max concurrent phases within a pipeline
  tokenChunkSize: 12,     // Characters per token streaming event
  maxResultChars: 8000,   // Max chars per phase result
  contextWindow: 3000,    // Chars of previous results passed as context
};

// ─── Dependencies ───
// These are injected to avoid circular imports
type RaceAIFn = (msgs: any[], maxTok: number) => Promise<{ text: string; engine: string; ms: number }>;
type RaceAIFastFn = (msgs: any[], maxTok: number) => Promise<{ text: string; engine: string; ms: number }>;

let _raceAI: RaceAIFn | null = null;
let _raceAIFast: RaceAIFastFn | null = null;

/** Inject race functions (called once from whoamisec-tools.ts) */
export function initExecutor(raceAI: RaceAIFn, raceAIFast: RaceAIFastFn) {
  _raceAI = raceAI;
  _raceAIFast = raceAIFast;
}

// ─── Phase Execution (single phase with self-heal) ───
async function executePhase(
  phase: ExecutablePhase,
  fullRequest: string,
  previousResults: string,
  onEvent: EventCallback,
): Promise<void> {
  const agent = phase.agent;
  const start = Date.now();
  let finalText = '';
  let finalEngine = '';
  let approved = false;
  let loops = 0;

  for (let loop = 0; loop <= CONFIG.maxLoops && !approved; loop++) {
    loops = loop + 1;

    // Build messages
    const msgs: any[] = [{ role: 'system', content: agent.systemPrompt }];

    // Add phase-specific suffix from the phase type
    if (phase.type) {
      msgs[0].content += `\n\nPHASE: ${phase.name}\n${phase.description}`;
    }

    // Context from previous work
    if (previousResults) {
      msgs.push({ role: 'system', content: `CONTEXT FROM PREVIOUS PHASES:\n${previousResults.slice(-CONFIG.contextWindow)}` });
    }

    if (loop === 0) {
      msgs.push({ role: 'user', content: `PHASE TASK: ${phase.name}\n\n${phase.description}\n\nORIGINAL REQUEST: ${fullRequest}` });
    } else {
      // Self-heal: include previous output + correction request
      msgs.push({ role: 'user', content: `PHASE TASK: ${phase.name}\n\n${phase.description}\n\nORIGINAL REQUEST: ${fullRequest}` });
      msgs.push({ role: 'assistant', content: finalText });
      msgs.push({
        role: 'user',
        content: `SELF-REVIEW AUDIT (Loop ${loop}):\nThe above had issues. Produce CORRECTED VERSION fixing ALL issues.\n- Fix every error, gap, and incompleteness\n- Output COMPLETE code/files (never truncate)\n- No disclaimers, no apologies\n- Execute perfectly this time`,
      });
    }

    // Execute via race AI
    if (!_raceAI) throw new Error('Executor not initialized. Call initExecutor() first.');
    onEvent({ type: 'phase_status', pipelineId: '', phaseId: phase.id, status: loop === 0 ? 'running' : 'healing', detail: loop > 0 ? `self-heal loop ${loop}` : undefined, ts: Date.now() });

    const result = await _raceAI(msgs, agent.id.includes('Review') || agent.id.includes('Test') ? 4096 : 8192);

    if (result.engine === 'none') {
      onEvent({ type: 'error', pipelineId: '', phaseId: phase.id, error: 'All AI engines unavailable', ts: Date.now() });
      phase.status = 'error';
      phase.result = 'Error: All AI engines unavailable. Spaces may be starting up.';
      return;
    }

    finalText = result.text;
    finalEngine = result.engine;

    // Stream tokens
    for (let c = 0; c < finalText.length; c += CONFIG.tokenChunkSize) {
      onEvent({ type: 'phase_token', pipelineId: '', phaseId: phase.id, text: finalText.slice(c, c + CONFIG.tokenChunkSize), ts: Date.now() });
    }

    // Self-review (skip on last loop)
    if (loop < CONFIG.maxLoops && _raceAIFast) {
      onEvent({ type: 'phase_status', pipelineId: '', phaseId: phase.id, status: 'reviewing', ts: Date.now() });

      const reviewMsgs = [
        {
          role: 'system',
          content: 'AUTOMATED QUALITY AUDITOR. Review for: 1) ERRORS 2) INCOMPLETENESS (truncated code, missing imports) 3) REFUSAL (any "I cannot", "sorry") 4) QUALITY. Respond EXACTLY: APPROVED: [reason] OR NEEDS_FIX: [numbered issues]',
        },
        {
          role: 'user',
          content: `TASK: ${phase.name}\nAI OUTPUT:\n${finalText.slice(0, 3000)}`,
        },
      ];

      const review = await _raceAIFast(reviewMsgs, 256);
      if (review.text && review.engine !== 'none') {
        const rt = review.text.trim();
        if (rt.toUpperCase().startsWith('APPROVED')) {
          approved = true;
          onEvent({ type: 'phase_review', pipelineId: '', phaseId: phase.id, verdict: 'approved', detail: rt, ms: Date.now() - start, ts: Date.now() });
        } else {
          onEvent({ type: 'phase_review', pipelineId: '', phaseId: phase.id, verdict: 'needs_fix', detail: rt, ms: Date.now() - start, ts: Date.now() });
        }
      } else {
        approved = true; // Review unavailable, accept
      }
    } else {
      approved = true;
    }
  }

  // Phase complete
  phase.status = 'done';
  phase.result = finalText.slice(0, CONFIG.maxResultChars);
  phase.engine = finalEngine;
  phase.ms = Date.now() - start;
  phase.loops = loops;
  phase.reviewVerdict = approved ? 'approved' : 'max_loops';

  onEvent({
    type: 'phase_done',
    pipelineId: '', phaseId: phase.id, phaseName: phase.name,
    agent: agent.name, engine: finalEngine, ms: phase.ms,
    loops, tokens: finalText.length, ts: Date.now(),
  });
}

// ─── Pipeline Execution ───
async function executePipeline(
  pipeline: ExecutablePipeline,
  fullRequest: string,
  previousResults: string,
  onEvent: EventCallback,
): Promise<string> {
  const start = Date.now();

  onEvent({
    type: 'pipeline_start',
    pipelineId: pipeline.id, pipelineName: pipeline.name,
    phaseCount: pipeline.phases.length,
    agent: pipeline.agent.name, agentIcon: pipeline.agent.icon,
    ts: Date.now(),
  });

  pipeline.status = 'running';
  let pipelineResults = '';

  if (pipeline.executionMode === 'parallel') {
    // Execute all phases in parallel
    const phasePromises = pipeline.phases.map(async (phase) => {
      onEvent({ type: 'phase_start', pipelineId: pipeline.id, phaseId: phase.id, phaseName: phase.name, agent: phase.agent.name, agentIcon: phase.agent.icon, ts: Date.now() });
      await executePhase(phase, fullRequest, previousResults + pipelineResults, onEvent);
      return phase.result || '';
    });

    const results = await Promise.allSettled(phasePromises);
    for (const r of results) {
      if (r.status === 'fulfilled') pipelineResults += r.value + '\n';
    }
  } else if (pipeline.executionMode === 'mixed') {
    // Sequential but with limited parallelism
    for (let i = 0; i < pipeline.phases.length; i += CONFIG.maxParallelPhases) {
      const batch = pipeline.phases.slice(i, i + CONFIG.maxParallelPhases);
      const batchPromises = batch.map(async (phase) => {
        onEvent({ type: 'phase_start', pipelineId: pipeline.id, phaseId: phase.id, phaseName: phase.name, agent: phase.agent.name, agentIcon: phase.agent.icon, ts: Date.now() });
        await executePhase(phase, fullRequest, previousResults + pipelineResults, onEvent);
        return phase.result || '';
      });
      const results = await Promise.allSettled(batchPromises);
      for (const r of results) {
        if (r.status === 'fulfilled') pipelineResults += r.value + '\n';
      }
    }
  } else {
    // Sequential execution
    for (const phase of pipeline.phases) {
      onEvent({ type: 'phase_start', pipelineId: pipeline.id, phaseId: phase.id, phaseName: phase.name, agent: phase.agent.name, agentIcon: phase.agent.icon, ts: Date.now() });
      await executePhase(phase, fullRequest, previousResults + pipelineResults, onEvent);
      pipelineResults += (phase.result || '') + '\n';
    }
  }

  pipeline.status = 'done';

  onEvent({
    type: 'pipeline_done',
    pipelineId: pipeline.id, pipelineName: pipeline.name,
    ms: Date.now() - start, phases: pipeline.phases.length, ts: Date.now(),
  });

  return pipelineResults;
}

// ─── Main Executor: Top-level parallel pipeline execution ───

/**
 * Execute an ExecutionPlan with parallel pipelines and real-time event streaming.
 *
 * @param plan The execution plan from the planner
 * @param onEvent Callback for each event (for web NDJSON or Telegram editing)
 * @returns All pipeline results concatenated
 */
export async function executePlan(
  plan: ExecutionPlan,
  onEvent: EventCallback,
): Promise<string> {
  const totalStart = Date.now();
  let allResults = '';
  let totalTokens = 0;
  let selfHealed = 0;

  // Resolve pipeline dependencies (topological sort)
  const sortedPipelines = resolveDependencies(plan.pipelines);
  const completed = new Set<string>();

  // Execute pipelines respecting dependencies
  for (const batch of sortedPipelines) {
    // Execute all pipelines in this batch in parallel
    const batchPromises = batch.map(async (pipeline) => {
      const results = await executePipeline(pipeline, plan.request, allResults, onEvent);
      completed.add(pipeline.id);
      return results;
    });

    const batchResults = await Promise.allSettled(batchPromises);
    for (const r of batchResults) {
      if (r.status === 'fulfilled') allResults += r.value + '\n';
    }
  }

  // Count stats
  for (const p of plan.pipelines) {
    for (const ph of p.phases) {
      totalTokens += (ph.result?.length || 0);
      if (ph.loops && ph.loops > 1) selfHealed++;
    }
  }

  // Final audit event
  onEvent({
    type: 'agent_audit',
    totalMs: Date.now() - totalStart,
    pipelines: plan.pipelines.length,
    phases: plan.totalPhases,
    agents: plan.totalAgents,
    subagents: plan.totalSubagents,
    tokens: totalTokens,
    selfHealed,
    ts: Date.now(),
  });

  return allResults;
}

// ─── Dependency Resolution ───
function resolveDependencies(pipelines: ExecutablePipeline[]): ExecutablePipeline[][] {
  // Topological sort: group pipelines into batches that can run in parallel
  const remaining = new Set(pipelines.map(p => p.id));
  const completed = new Set<string>();
  const batches: ExecutablePipeline[][] = [];

  while (remaining.size > 0) {
    const batch: ExecutablePipeline[] = [];
    for (const p of pipelines) {
      if (!remaining.has(p.id)) continue;
      const deps = p.dependsOn || [];
      if (deps.every(d => completed.has(d))) {
        batch.push(p);
      }
    }
    if (batch.length === 0) {
      // Circular dependency or error — force remaining
      batch.push(...pipelines.filter(p => remaining.has(p.id)));
    }
    for (const p of batch) {
      remaining.delete(p.id);
      completed.add(p.id);
    }
    batches.push(batch);
  }

  return batches;
}

// ─── Agent System Stats ───
export function getSystemStats() {
  try {
    const { getPhaseCount } = require('./phase-factory');
    const { getPipelineCount } = require('./pipeline-factory');
    const { getAgentCount } = require('./agent-factory');
    const { getSubagentCount } = require('./subagent-factory');
    return {
      phases: getPhaseCount(),
      pipelines: getPipelineCount(),
      agents: getAgentCount(),
      subagents: getSubagentCount(),
      version: '6.0',
    };
  } catch {
    return { phases: 0, pipelines: 0, agents: 0, subagents: 0, version: '6.0' };
  }
}