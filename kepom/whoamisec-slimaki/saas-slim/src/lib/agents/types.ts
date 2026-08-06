// ═══════════════════════════════════════════════════════════════
// WHOAMISecAI JARVIS v6.0 — Autonomous Agent Framework Types
// Composable: 500+ phases, 1000+ pipelines, 500+ agents, 300+ subagents
// ═══════════════════════════════════════════════════════════════

// ─── Phase ───
export interface PhaseDefinition {
  id: string;
  type: string;
  name: string;
  category: PhaseCategory;
  description: string;
  defaultAgent: string;
  systemPromptSuffix: string;
  maxTokens: number;
  language?: string;
  framework?: string;
  domain?: string;
}

export type PhaseCategory =
  | 'analysis' | 'planning' | 'design' | 'code_gen' | 'code_review'
  | 'testing' | 'optimization' | 'security_review' | 'devops'
  | 'documentation' | 'integration' | 'data' | 'ai_ml'
  | 'network' | 'osint' | 'exploitation' | 'crypto' | 'anonymization'
  | 'content' | 'forensic' | 'migration' | 'monitoring';

// ─── Pipeline ───
export interface PipelineDefinition {
  id: string;
  type: string;
  name: string;
  category: string;
  description: string;
  phaseTypes: string[];
  executionMode: 'sequential' | 'parallel' | 'mixed';
  defaultAgent: string;
  language?: string;
  framework?: string;
  domain?: string;
}

export interface ExecutablePipeline {
  id: string;
  name: string;
  executionMode: 'sequential' | 'parallel' | 'mixed';
  phases: ExecutablePhase[];
  agent: AgentDefinition;
  subagents: SubagentDefinition[];
  dependsOn: string[];
  status: 'pending' | 'running' | 'done' | 'error';
}

export interface ExecutablePhase {
  id: string;
  type: string;
  name: string;
  description: string;
  agent: AgentDefinition;
  subagents: SubagentDefinition[];
  dependsOn: string[];
  status: 'pending' | 'running' | 'reviewing' | 'healing' | 'done' | 'error';
  result?: string;
  engine?: string;
  ms?: number;
  loops?: number;
  reviewVerdict?: string;
}

// ─── Agent ───
export interface AgentArchetype {
  name: string;
  icon: string;
  role: string;
  category: string;
  baseSystemPrompt: string;
  domains: string[];
  canSpawnSubagents: boolean;
  maxSubagents: number;
}

export interface AgentDefinition {
  id: string;
  name: string;
  icon: string;
  role: string;
  category: string;
  domain: string;
  specialization: string;
  language?: string;
  framework?: string;
  systemPrompt: string;
  canSpawnSubagents: boolean;
  maxSubagents: number;
}

// ─── Subagent ───
export interface SubagentArchetype {
  name: string;
  icon: string;
  parentAgents: string[];
  role: string;
  baseSystemPrompt: string;
  domains: string[];
}

export interface SubagentDefinition {
  id: string;
  name: string;
  icon: string;
  parentAgentId: string;
  role: string;
  domain: string;
  context: string;
  systemPrompt: string;
}

// ─── Execution Plan ───
export interface ExecutionPlan {
  requestId: string;
  request: string;
  complexity: 'minimal' | 'low' | 'medium' | 'high' | 'extreme';
  domains: string[];
  languages: string[];
  frameworks: string[];
  pipelines: ExecutablePipeline[];
  totalPhases: number;
  totalAgents: number;
  totalSubagents: number;
  estimatedTasks: number;
  plannerEngine: string;
  plannerMs: number;
}

// ─── Streaming Events ───
export type AgentEvent =
  | { type: 'agent_plan'; plan: ExecutionPlanSummary; ts: number }
  | { type: 'pipeline_start'; pipelineId: string; pipelineName: string; phaseCount: number; agent: string; agentIcon: string; ts: number }
  | { type: 'phase_start'; pipelineId: string; phaseId: string; phaseName: string; agent: string; agentIcon: string; ts: number }
  | { type: 'phase_status'; pipelineId: string; phaseId: string; status: string; detail?: string; ts: number }
  | { type: 'subagent_spawn'; pipelineId: string; phaseId: string; subagentName: string; subagentIcon: string; ts: number }
  | { type: 'subagent_done'; pipelineId: string; phaseId: string; subagentName: string; ms: number; ts: number }
  | { type: 'phase_token'; pipelineId: string; phaseId: string; text: string; ts: number }
  | { type: 'phase_review'; pipelineId: string; phaseId: string; verdict: string; detail: string; ms: number; ts: number }
  | { type: 'phase_done'; pipelineId: string; phaseId: string; phaseName: string; agent: string; engine: string; ms: number; loops: number; tokens: number; ts: number }
  | { type: 'pipeline_done'; pipelineId: string; pipelineName: string; ms: number; phases: number; ts: number }
  | { type: 'agent_audit'; totalMs: number; pipelines: number; phases: number; agents: number; subagents: number; tokens: number; selfHealed: number; ts: number }
  | { type: 'error'; pipelineId?: string; phaseId?: string; error: string; ts: number };

export interface ExecutionPlanSummary {
  request: string;
  complexity: string;
  domains: string[];
  pipelines: { id: string; name: string; phases: string; agent: string; agentIcon: string }[];
  totalPhases: number;
  totalAgents: number;
  totalSubagents: number;
}

// ─── Executor Callback ───
export type EventCallback = (event: AgentEvent) => void;