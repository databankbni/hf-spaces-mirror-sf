// ═══════════════════════════════════════════════════════════════
// WHOAMISecAI JARVIS v6.0 — Autonomous Agent Framework
// Main entry point — runAutonomousAgent()
// ═══════════════════════════════════════════════════════════════

export type { ExecutionPlan, ExecutionPlanSummary, AgentEvent, EventCallback } from './types';
export { createExecutionPlan, planToSummary, getFrameworkStats } from './planner';
export { executePlan, initExecutor, getSystemStats } from './executor';
export { getAllPhases, getPhaseCount, getPhaseTypes, getPhaseCategories } from './phase-factory';
export { getAllPipelines, getPipelineCount } from './pipeline-factory';
export { getAllAgents, getAgentCount, getAgentByName } from './agent-factory';
export { getAllSubagents, getSubagentCount, getSubagentsForAgent } from './subagent-factory';

import type { ExecutionPlan, EventCallback } from './types';
import { createExecutionPlan, planToSummary } from './planner';
import { executePlan, initExecutor } from './executor';

// ─── State ───
let initialized = false;
let _raceAI: ((msgs: any[], maxTok: number) => Promise<{ text: string; engine: string; ms: number }>) | null = null;

/**
 * Initialize the autonomous agent framework.
 * Must be called once before using runAutonomousAgent.
 */
export function initAgentFramework(
  raceAI: (msgs: any[], maxTok: number) => Promise<{ text: string; engine: string; ms: number }>,
  raceAIFast: (msgs: any[], maxTok: number) => Promise<{ text: string; engine: string; ms: number }>,
) {
  _raceAI = raceAI;
  initExecutor(raceAI, raceAIFast);
  initialized = true;
}

/**
 * Main entry: plan + execute with real-time event streaming.
 * Works for both web (NDJSON) and Telegram (message editing).
 *
 * @param userRequest The raw user message
 * @param onEvent Callback for each execution event
 * @returns Final aggregated result text
 */
export async function runAutonomousAgent(
  userRequest: string,
  onEvent: EventCallback,
): Promise<{ result: string; plan: ExecutionPlan }> {
  if (!initialized || !_raceAI) {
    throw new Error('Agent framework not initialized. Call initAgentFramework() first.');
  }

  // Step 1: Plan (uses injected raceAI, no circular import)
  const plan = await createExecutionPlan(userRequest, _raceAI);

  // Step 2: Emit plan summary
  const summary = planToSummary(plan);
  onEvent({
    type: 'agent_plan',
    plan: summary,
    ts: Date.now(),
  });

  // Step 3: Execute
  const result = await executePlan(plan, onEvent);

  return { result, plan };
}