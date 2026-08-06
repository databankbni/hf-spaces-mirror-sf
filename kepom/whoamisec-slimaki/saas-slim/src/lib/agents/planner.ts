// ═══════════════════════════════════════════════════════════════
// WHOAMISecAI JARVIS v6.0 — Autonomous Planner
// AI-driven: analyzes request → creates multi-pipeline execution plan
// Dynamically determines phases, pipelines, agents, subagents
// ═══════════════════════════════════════════════════════════════

import type { ExecutionPlan, ExecutablePipeline, ExecutablePhase, ExecutionPlanSummary } from './types';
import { getBestPhase, getPhaseTypes } from './phase-factory';
import { getBestPipeline } from './pipeline-factory';
import { getBestAgent, getAllAgents } from './agent-factory';
import { getSubagentsForAgent } from './subagent-factory';

// ─── Planning System Prompt ───
const PLANNER_SYSTEM = `You are an AUTONOMOUS WORKFLOW PLANNER for WHOAMISecAI JARVIS v6.0. You analyze requests and create execution plans with pipelines, phases, and agents.

Your job: determine what work needs to be done and HOW to organize it into pipelines.

ANALYSIS RULES:
1. Identify ALL domains involved (web, mobile, backend, security, data, ai_ml, crypto, network, osint, content, etc.)
2. Identify ALL languages needed (typescript, python, rust, go, java, kotlin, etc.)
3. Identify ALL frameworks needed (nextjs, react, vue, express, fastapi, django, spring, etc.)
4. Determine complexity: minimal (1-2 phases), low (3-5), medium (6-10), high (11-20), extreme (20+)

PIPELINE DESIGN RULES:
1. Group related work into pipelines
2. Pipelines that DON'T depend on each other should be marked as parallel
3. Each pipeline has phases executed in order (or parallel within if marked 'parallel'/'mixed')
4. Each phase needs: type, name, agent
5. If a phase needs a specialist, mark needsSubagent: true

AVAILABLE PHASE TYPES (${getPhaseTypes().length}):
${getPhaseTypes().join(', ')}

AVAILABLE AGENTS: Architect, FrontendDev, BackendDev, FullStackDev, DevOps, Security, RedTeamLead, DataEngineer, TestingEngineer, CodeReviewer, PerformanceEngineer, TechnicalWriter, AIEngineer, NetworkEngineer, OSINTAgent, ForensicAgent, CryptoSpecialist, OPSECAgent, ContentCreator, ProductManager, MobileDev, EmbeddedEngineer, GameDeveloper, SystemEngineer, GeneralAgent

OUTPUT: Pure JSON. No markdown. No explanation. No code blocks.
{
  "complexity": "medium|high|extreme",
  "domains": ["web", "backend"],
  "languages": ["typescript", "python"],
  "frameworks": ["nextjs", "fastapi"],
  "pipelines": [
    {
      "name": "Pipeline Name",
      "parallel": false,
      "dependsOn": [],
      "phases": [
        { "type": "architecture_design", "name": "Design Architecture", "agent": "Architect", "needsSubagent": false },
        { "type": "model_generation", "name": "Generate Data Models", "agent": "BackendDev", "needsSubagent": true }
      ]
    }
  ]
}`;

// ─── Plan Request from AI ───
interface AIPipeline {
  name: string;
  parallel: boolean;
  dependsOn: string[];
  phases: Array<{
    type: string;
    name: string;
    agent: string;
    needsSubagent?: boolean;
  }>;
}

interface AIPlan {
  complexity: string;
  domains: string[];
  languages: string[];
  frameworks: string[];
  pipelines: AIPipeline[];
}

async function queryPlanner(userRequest: string, raceAI: (msgs: any[], maxTok: number) => Promise<{ text: string; engine: string; ms: number }>): Promise<AIPlan | null> {
  const msgs = [
    { role: 'system', content: PLANNER_SYSTEM },
    { role: 'user', content: userRequest },
  ];

  const result = await raceAI(msgs, 2048);
  if (!result.text || result.engine === 'none') return null;

  let text = result.text.trim();
  text = text.replace(/^```(?:json)?\s*/i, '').replace(/\s*```$/i, '').trim();

  try {
    return JSON.parse(text) as AIPlan;
  } catch {
    return null;
  }
}

// ─── Convert AI Plan to Executable Plan ───
function buildExecutablePlan(
  aiPlan: AIPlan,
  userRequest: string,
  plannerEngine: string,
  plannerMs: number,
): ExecutionPlan {
  const pipelines: ExecutablePipeline[] = [];
  let totalPhases = 0;
  let totalAgents = 0;
  let totalSubagents = 0;

  for (let pi = 0; pi < aiPlan.pipelines.length; pi++) {
    const aiPipe = aiPlan.pipelines[pi];
    const pipelineId = `p${pi}`;
    const mainLang = aiPlan.languages?.[0];
    const mainFw = aiPlan.frameworks?.[0];
    const mainDomain = aiPlan.domains?.[0];
    const mainAgentName = aiPipe.phases?.[0]?.agent || 'FullStackDev';

    // Resolve agent
    const mainAgent = getBestAgent(mainAgentName, mainLang || mainFw);

    // Get subagents for this agent (filtered by domain relevance)
    const availableSubagents = getSubagentsForAgent(mainAgent.name);
    const relevantSubagents = availableSubagents
      .filter(s => aiPlan.domains.includes(s.domain))
      .slice(0, mainAgent.maxSubagents);

    // Build phases
    const phases: ExecutablePhase[] = aiPipe.phases.map((aiPhase, phi) => {
      const phaseId = `${pipelineId}_ph${phi}`;
      const phaseDef = getBestPhase(aiPhase.type, mainLang, mainFw, mainDomain);
      const phaseAgent = getBestAgent(aiPhase.agent, mainLang || mainFw);

      // Assign subagents to phases that need them
      const phaseSubagents = aiPhase.needsSubagent
        ? relevantSubagents.slice(0, 2)
        : [];

      return {
        id: phaseId,
        type: aiPhase.type,
        name: aiPhase.name || phaseDef.name,
        description: phaseDef.description,
        agent: phaseAgent,
        subagents: phaseSubagents,
        dependsOn: [],
        status: 'pending' as const,
      };
    });

    totalPhases += phases.length;
    totalAgents += 1; // main agent per pipeline
    totalSubagents += relevantSubagents.length;

    pipelines.push({
      id: pipelineId,
      name: aiPipe.name,
      executionMode: aiPipe.parallel ? 'parallel' : 'sequential',
      phases,
      agent: mainAgent,
      subagents: relevantSubagents,
      dependsOn: aiPipe.dependsOn || [],
      status: 'pending' as const,
    });
  }

  return {
    requestId: `req_${Date.now()}`,
    request: userRequest,
    complexity: (aiPlan.complexity as ExecutionPlan['complexity']) || 'medium',
    domains: aiPlan.domains || [],
    languages: aiPlan.languages || [],
    frameworks: aiPlan.frameworks || [],
    pipelines,
    totalPhases,
    totalAgents,
    totalSubagents,
    estimatedTasks: totalPhases,
    plannerEngine,
    plannerMs,
  };
}

// ─── Fallback Plan for when AI planner fails ───
function buildFallbackPlan(userRequest: string): ExecutionPlan {
  const agent = getBestAgent('FullStackDev');
  return {
    requestId: `req_${Date.now()}`,
    request: userRequest,
    complexity: 'minimal',
    domains: [],
    languages: [],
    frameworks: [],
    pipelines: [{
      id: 'p0',
      name: 'Direct Execution',
      executionMode: 'sequential',
      phases: [{
        id: 'p0_ph0',
        type: 'code_gen',
        name: 'Execute Request',
        description: 'Execute the user request directly',
        agent,
        subagents: [],
        dependsOn: [],
        status: 'pending',
      }],
      agent,
      subagents: [],
      dependsOn: [],
      status: 'pending',
    }],
    totalPhases: 1,
    totalAgents: 1,
    totalSubagents: 0,
    estimatedTasks: 1,
    plannerEngine: 'fallback',
    plannerMs: 0,
  };
}

// ─── Public API ───

/**
 * Main planning function — analyzes request and creates execution plan
 * @param userRequest The raw user request text
 * @param raceAI The raceAI function from whoamisec-tools.ts
 * @returns ExecutionPlan with pipelines, phases, agents, subagents
 */
export async function createExecutionPlan(
  userRequest: string,
  raceAI: (msgs: any[], maxTok: number) => Promise<{ text: string; engine: string; ms: number }>,
): Promise<ExecutionPlan> {
  const start = Date.now();

  // Try AI planner
  const aiPlan = await queryPlanner(userRequest, raceAI);

  if (aiPlan && aiPlan.pipelines && aiPlan.pipelines.length > 0) {
    const plan = buildExecutablePlan(aiPlan, userRequest, 'ai', Date.now() - start);
    return plan;
  }

  // Fallback: single pipeline, single phase
  return buildFallbackPlan(userRequest);
}

/**
 * Convert ExecutionPlan to summary for streaming/UI
 */
export function planToSummary(plan: ExecutionPlan): ExecutionPlanSummary {
  return {
    request: plan.request,
    complexity: plan.complexity,
    domains: plan.domains,
    pipelines: plan.pipelines.map(p => ({
      id: p.id,
      name: p.name,
      phases: p.phases.map(ph => ph.name).join(' → '),
      agent: p.agent.name,
      agentIcon: p.agent.icon,
    })),
    totalPhases: plan.totalPhases,
    totalAgents: plan.totalAgents,
    totalSubagents: plan.totalSubagents,
  };
}

// ─── Framework Capacity Stats ───
export function getFrameworkStats() {
  const { getPhaseCount } = require('./phase-factory');
  const { getPipelineCount } = require('./pipeline-factory');
  const { getAgentCount } = require('./agent-factory');
  const { getSubagentCount } = require('./subagent-factory');
  return {
    phases: getPhaseCount(),
    pipelines: getPipelineCount(),
    agents: getAgentCount(),
    subagents: getSubagentCount(),
  };
}