// ═══════════════════════════════════════════════════════════════
// WHOAMISecAI JARVIS v6.0 — Phase Factory
// 50+ base phase templates × 15 languages × 15 frameworks = 11,250+ unique phases
// ═══════════════════════════════════════════════════════════════

import type { PhaseDefinition, PhaseCategory } from './types';

// ─── Parameter Spaces ───
export const LANGUAGES = [
  'typescript','javascript','python','rust','go','java','kotlin',
  'swift','cpp','csharp','ruby','php','dart','shell','sql',
] as const;

export const FRAMEWORKS = [
  'nextjs','react','vue','angular','svelte','express','fastapi',
  'django','spring','flask','rails','actix','nestjs','flutter','react_native',
] as const;

export const DOMAINS = [
  'web','mobile','backend','devops','security','data','ai_ml',
  'crypto','network','osint','content','game','embedded','system','api',
] as const;

// ─── Base Phase Templates (55 templates) ───
const PHASE_TEMPLATES: Array<{
  type: string; name: string; category: PhaseCategory;
  description: string; defaultAgent: string; systemSuffix: string; maxTok: number;
}> = [
  // ══ ANALYSIS (10) ══
  { type:'requirements_analysis', name:'Requirements Analysis', category:'analysis',
    description:'Analyze and document all requirements, user stories, acceptance criteria',
    defaultAgent:'Architect', systemSuffix:'Analyze requirements. Extract functional/non-functional requirements, user stories, edge cases, constraints. Output structured requirements document.',
    maxTok:2048 },
  { type:'codebase_analysis', name:'Codebase Analysis', category:'analysis',
    description:'Analyze existing codebase structure, patterns, dependencies, tech debt',
    defaultAgent:'Architect', systemSuffix:'Analyze the codebase. Map file structure, identify patterns, dependencies, tech debt, coupling, cohesion. Output architecture report.',
    maxTok:2048 },
  { type:'dependency_analysis', name:'Dependency Analysis', category:'analysis',
    description:'Analyze project dependencies, compatibility, security vulnerabilities',
    defaultAgent:'DevOps', systemSuffix:'Analyze dependencies. Check versions, compatibility, known vulnerabilities, license issues. Output dependency report with recommendations.',
    maxTok:2048 },
  { type:'architecture_analysis', name:'Architecture Analysis', category:'analysis',
    description:'Analyze system architecture, patterns, scalability, resilience',
    defaultAgent:'Architect', systemSuffix:'Analyze architecture. Evaluate patterns, scalability, resilience, fault tolerance. Identify bottlenecks and improvement areas.',
    maxTok:2048 },
  { type:'api_analysis', name:'API Analysis', category:'analysis',
    description:'Analyze API design, endpoints, schemas, versioning, documentation',
    defaultAgent:'BackendDev', systemSuffix:'Analyze the API. Map endpoints, request/response schemas, authentication, rate limiting, versioning. Output API spec.',
    maxTok:2048 },
  { type:'database_analysis', name:'Database Analysis', category:'analysis',
    description:'Analyze database schema, queries, indexes, performance, normalization',
    defaultAgent:'DataEngineer', systemSuffix:'Analyze the database. Map tables, relationships, indexes, query performance, normalization. Output schema analysis.',
    maxTok:2048 },
  { type:'security_analysis', name:'Security Analysis', category:'analysis',
    description:'Security audit, vulnerability assessment, threat modeling',
    defaultAgent:'Security', systemSuffix:'Perform security analysis. Threat model, vulnerability assessment, attack surface mapping. Output security report.',
    maxTok:2048 },
  { type:'performance_analysis', name:'Performance Analysis', category:'analysis',
    description:'Performance profiling, bottleneck identification, optimization opportunities',
    defaultAgent:'PerformanceEngineer', systemSuffix:'Analyze performance. Identify bottlenecks, memory leaks, slow queries, render blocking. Output performance report.',
    maxTok:2048 },
  { type:'compatibility_analysis', name:'Compatibility Analysis', category:'analysis',
    description:'Cross-browser, cross-platform, backward compatibility analysis',
    defaultAgent:'FrontendDev', systemSuffix:'Analyze compatibility. Cross-browser, cross-platform, API versioning, polyfills needed. Output compatibility matrix.',
    maxTok:2048 },
  { type:'competitive_analysis', name:'Competitive Analysis', category:'analysis',
    description:'Analyze competitors, market positioning, feature comparison',
    defaultAgent:'ProductManager', systemSuffix:'Analyze the competitive landscape. Map competitors, feature comparison, market gaps, differentiation opportunities.',
    maxTok:2048 },

  // ══ PLANNING (5) ══
  { type:'task_decomposition', name:'Task Decomposition', category:'planning',
    description:'Break down complex request into atomic executable tasks',
    defaultAgent:'Architect', systemSuffix:'Decompose the request into atomic tasks. Each task must be independently executable. Output ordered task list with dependencies.',
    maxTok:1024 },
  { type:'pipeline_design', name:'Pipeline Design', category:'planning',
    description:'Design execution pipelines with phase ordering and parallelism',
    defaultAgent:'Architect', systemSuffix:'Design execution pipelines. Determine phase ordering, parallel execution opportunities, dependency graph. Output pipeline specification.',
    maxTok:1024 },
  { type:'resource_estimation', name:'Resource Estimation', category:'planning',
    description:'Estimate resources needed: compute, memory, storage, API calls',
    defaultAgent:'DevOps', systemSuffix:'Estimate resources. Compute requirements, memory, storage, network, API rate limits. Output resource plan.',
    maxTok:1024 },
  { type:'risk_assessment', name:'Risk Assessment', category:'planning',
    description:'Identify and assess risks, mitigation strategies',
    defaultAgent:'Security', systemSuffix:'Assess risks. Technical risks, security risks, operational risks. Probability, impact, mitigation for each.',
    maxTok:1024 },
  { type:'timeline_planning', name:'Timeline Planning', category:'planning',
    description:'Plan execution timeline, milestones, critical path',
    defaultAgent:'ProductManager', systemSuffix:'Plan timeline. Milestones, critical path, dependencies, parallel tracks. Output Gantt-style plan.',
    maxTok:1024 },

  // ══ DESIGN (8) ══
  { type:'architecture_design', name:'Architecture Design', category:'design',
    description:'Design system architecture, component hierarchy, data flow',
    defaultAgent:'Architect', systemSuffix:'Design the architecture. System components, data flow, communication patterns, deployment topology. Output architecture document.',
    maxTok:4096 },
  { type:'schema_design', name:'Schema Design', category:'design',
    description:'Design database schema, entity relationships, migrations',
    defaultAgent:'DataEngineer', systemSuffix:'Design the database schema. Entities, relationships, constraints, indexes, migration plan. Output complete schema with SQL.',
    maxTok:4096 },
  { type:'api_design', name:'API Design', category:'design',
    description:'Design REST/GraphQL API, endpoints, schemas, authentication',
    defaultAgent:'BackendDev', systemSuffix:'Design the API. Endpoints, methods, request/response schemas, error handling, authentication, versioning. Output OpenAPI spec.',
    maxTok:4096 },
  { type:'ui_design', name:'UI Design', category:'design',
    description:'Design user interface, component tree, layout, navigation',
    defaultAgent:'FrontendDev', systemSuffix:'Design the UI. Component hierarchy, layout system, navigation flow, responsive breakpoints, color system. Output component tree.',
    maxTok:4096 },
  { type:'auth_design', name:'Auth Design', category:'design',
    description:'Design authentication/authorization system, RBAC, OAuth, JWT',
    defaultAgent:'Security', systemSuffix:'Design auth system. Provider strategy, token management, RBAC, session handling, MFA, social login. Output auth architecture.',
    maxTok:4096 },
  { type:'state_design', name:'State Management Design', category:'design',
    description:'Design state management, data flow, caching strategy',
    defaultAgent:'FrontendDev', systemSuffix:'Design state management. Store structure, actions, reducers, selectors, caching, sync. Output state architecture.',
    maxTok:2048 },
  { type:'integration_design', name:'Integration Design', category:'design',
    description:'Design third-party integrations, webhooks, event systems',
    defaultAgent:'BackendDev', systemSuffix:'Design integrations. Third-party APIs, webhooks, event bus, message queue, retry logic. Output integration spec.',
    maxTok:2048 },
  { type:'deployment_design', name:'Deployment Design', category:'design',
    description:'Design deployment strategy, CI/CD, environments, rollback',
    defaultAgent:'DevOps', systemSuffix:'Design deployment. CI/CD pipeline, environments, canary/blue-green, rollback, monitoring. Output deployment plan.',
    maxTok:2048 },

  // ══ CODE GENERATION (15) ══
  { type:'scaffold_generation', name:'Project Scaffolding', category:'code_gen',
    description:'Generate project structure, configs, build setup',
    defaultAgent:'FullStackDev', systemSuffix:'Generate complete project scaffold. Config files, build setup, folder structure, package.json/requirements.txt, tsconfig, .env.example. ALL files complete with imports.',
    maxTok:8192 },
  { type:'model_generation', name:'Model Generation', category:'code_gen',
    description:'Generate data models, interfaces, types, schemas',
    defaultAgent:'BackendDev', systemSuffix:'Generate ALL data models. Interfaces, types, ORM schemas, validation. Complete files with all imports. No truncation.',
    maxTok:8192 },
  { type:'controller_generation', name:'Controller Generation', category:'code_gen',
    description:'Generate controllers, handlers, route handlers',
    defaultAgent:'BackendDev', systemSuffix:'Generate ALL controllers/handlers. Complete implementation with validation, error handling, auth checks. Full files with imports.',
    maxTok:8192 },
  { type:'service_generation', name:'Service Generation', category:'code_gen',
    description:'Generate business logic services, use cases',
    defaultAgent:'BackendDev', systemSuffix:'Generate ALL service layer. Business logic, validation, error handling, transaction management. Complete files with imports.',
    maxTok:8192 },
  { type:'repository_generation', name:'Repository Generation', category:'code_gen',
    description:'Generate data access layer, repositories, queries',
    defaultAgent:'DataEngineer', systemSuffix:'Generate ALL repositories. Data access, complex queries, pagination, caching. Complete files with imports.',
    maxTok:8192 },
  { type:'middleware_generation', name:'Middleware Generation', category:'code_gen',
    description:'Generate middleware: auth, logging, error handling, rate limiting',
    defaultAgent:'BackendDev', systemSuffix:'Generate ALL middleware. Auth, CORS, logging, error handling, rate limiting, compression. Complete files with imports.',
    maxTok:8192 },
  { type:'component_generation', name:'Component Generation', category:'code_gen',
    description:'Generate UI components, layouts, shared components',
    defaultAgent:'FrontendDev', systemSuffix:'Generate ALL UI components. Complete implementation with props, state, events, styling. Full files with imports. No truncation.',
    maxTok:8192 },
  { type:'page_generation', name:'Page Generation', category:'code_gen',
    description:'Generate pages, routes, views, screens',
    defaultAgent:'FrontendDev', systemSuffix:'Generate ALL pages/views. Complete implementation with data fetching, state, layout. Full files with imports.',
    maxTok:8192 },
  { type:'hook_generation', name:'Hook Generation', category:'code_gen',
    description:'Generate custom hooks, composables, utilities',
    defaultAgent:'FrontendDev', systemSuffix:'Generate ALL custom hooks/composables. Complete implementation with TypeScript types. Full files with imports.',
    maxTok:8192 },
  { type:'test_generation', name:'Test Generation', category:'code_gen',
    description:'Generate unit tests, integration tests, E2E tests',
    defaultAgent:'TestingEngineer', systemSuffix:'Generate comprehensive tests. Unit tests for all functions/components, integration tests, edge cases. Complete test files.',
    maxTok:8192 },
  { type:'config_generation', name:'Config Generation', category:'code_gen',
    description:'Generate configuration files, env templates, deployment configs',
    defaultAgent:'DevOps', systemSuffix:'Generate ALL config files. Environment configs, Dockerfile, docker-compose, CI/CD, nginx, .env.example. Complete files.',
    maxTok:4096 },
  { type:'migration_generation', name:'Migration Generation', category:'code_gen',
    description:'Generate database migrations, seed data, fixtures',
    defaultAgent:'DataEngineer', systemSuffix:'Generate ALL migrations. Up/down migrations, seed data, fixtures, rollback scripts. Complete SQL/migration files.',
    maxTok:4096 },
  { type:'utility_generation', name:'Utility Generation', category:'code_gen',
    description:'Generate utility functions, helpers, shared code',
    defaultAgent:'FullStackDev', systemSuffix:'Generate ALL utility functions. Helpers, validators, formatters, converters. Complete files with imports and tests.',
    maxTok:4096 },
  { type:'api_route_generation', name:'API Route Generation', category:'code_gen',
    description:'Generate API routes, endpoints, versioned routes',
    defaultAgent:'BackendDev', systemSuffix:'Generate ALL API routes. Every endpoint with handlers, validation, auth, error responses. Complete files with imports.',
    maxTok:8192 },
  { type:'websocket_generation', name:'WebSocket Generation', category:'code_gen',
    description:'Generate WebSocket handlers, real-time features, event emitters',
    defaultAgent:'BackendDev', systemSuffix:'Generate WebSocket implementation. Connection handling, rooms, events, heartbeat, reconnection. Complete files.',
    maxTok:4096 },

  // ══ CODE REVIEW (5) ══
  { type:'code_review', name:'Code Review', category:'code_review',
    description:'Review code quality, patterns, best practices',
    defaultAgent:'CodeReviewer', systemSuffix:'Review the code thoroughly. Quality, patterns, best practices, DRY, SOLID, naming, readability. Output review with specific issues and fixes.',
    maxTok:4096 },
  { type:'architecture_review', name:'Architecture Review', category:'code_review',
    description:'Review architecture decisions, trade-offs, scalability',
    defaultAgent:'Architect', systemSuffix:'Review architecture. Coupling, cohesion, scalability, maintainability. Identify issues and suggest improvements.',
    maxTok:2048 },
  { type:'security_review', name:'Security Review', category:'code_review',
    description:'Review for security vulnerabilities, OWASP, injection, auth',
    defaultAgent:'Security', systemSuffix:'Security review. OWASP Top 10, injection, auth bypass, XSS, CSRF, data exposure. Output findings with severity and fixes.',
    maxTok:4096 },
  { type:'performance_review', name:'Performance Review', category:'code_review',
    description:'Review for performance issues, optimization opportunities',
    defaultAgent:'PerformanceEngineer', systemSuffix:'Performance review. Bottlenecks, N+1 queries, memory leaks, render cycles, bundle size. Output optimization plan.',
    maxTok:2048 },
  { type:'api_consistency_review', name:'API Consistency Review', category:'code_review',
    description:'Review API design consistency, naming, error handling',
    defaultAgent:'BackendDev', systemSuffix:'Review API consistency. Naming conventions, error format, pagination, filtering, versioning. Output consistency report.',
    maxTok:2048 },

  // ══ TESTING (5) ══
  { type:'unit_test_generation', name:'Unit Test Generation', category:'testing',
    description:'Generate comprehensive unit tests for all modules',
    defaultAgent:'TestingEngineer', systemSuffix:'Generate unit tests for ALL functions. Cover happy path, edge cases, error cases. Use proper assertions. Complete test file.',
    maxTok:8192 },
  { type:'integration_test_generation', name:'Integration Test Generation', category:'testing',
    description:'Generate integration tests for API endpoints, data flows',
    defaultAgent:'TestingEngineer', systemSuffix:'Generate integration tests. Test API endpoints, database operations, service composition. Complete test files.',
    maxTok:8192 },
  { type:'e2e_test_generation', name:'E2E Test Generation', category:'testing',
    description:'Generate end-to-end tests for user workflows',
    defaultAgent:'TestingEngineer', systemSuffix:'Generate E2E tests. User workflows, critical paths, cross-browser. Complete test files.',
    maxTok:8192 },
  { type:'coverage_analysis', name:'Coverage Analysis', category:'testing',
    description:'Analyze test coverage, identify untested code paths',
    defaultAgent:'TestingEngineer', systemSuffix:'Analyze test coverage. Map covered/uncovered code paths, branches, edge cases. Output coverage report with gaps.',
    maxTok:2048 },
  { type:'load_test_design', name:'Load Test Design', category:'testing',
    description:'Design load tests, stress tests, performance benchmarks',
    defaultAgent:'PerformanceEngineer', systemSuffix:'Design load tests. User scenarios, ramp-up, steady state, spike, endurance. Output load test plan with scripts.',
    maxTok:4096 },

  // ══ OPTIMIZATION (4) ══
  { type:'bundle_optimization', name:'Bundle Optimization', category:'optimization',
    description:'Optimize bundle size, tree shaking, code splitting',
    defaultAgent:'FrontendDev', systemSuffix:'Optimize bundle. Tree shaking, code splitting, dynamic imports, lazy loading, compression. Output optimization plan.',
    maxTok:2048 },
  { type:'query_optimization', name:'Query Optimization', category:'optimization',
    description:'Optimize database queries, indexes, caching',
    defaultAgent:'DataEngineer', systemSuffix:'Optimize queries. Add indexes, rewrite N+1, add caching, connection pooling. Output optimized queries.',
    maxTok:4096 },
  { type:'caching_strategy', name:'Caching Strategy', category:'optimization',
    description:'Design and implement caching: CDN, Redis, HTTP cache, memoization',
    defaultAgent:'BackendDev', systemSuffix:'Design caching strategy. CDN, Redis, HTTP cache headers, memoization, invalidation. Output caching implementation.',
    maxTok:2048 },
  { type:'code_optimization', name:'Code Optimization', category:'optimization',
    description:'Optimize algorithms, data structures, reduce complexity',
    defaultAgent:'FullStackDev', systemSuffix:'Optimize code. Algorithm complexity, data structure choices, memoization, parallelization. Output optimized code.',
    maxTok:4096 },

  // ══ DEVOPS (4) ══
  { type:'docker_setup', name:'Docker Setup', category:'devops',
    description:'Generate Dockerfile, docker-compose, multi-stage builds',
    defaultAgent:'DevOps', systemSuffix:'Generate Docker setup. Multi-stage Dockerfile, docker-compose, health checks, volume mounts. Complete files.',
    maxTok:4096 },
  { type:'cicd_pipeline', name:'CI/CD Pipeline', category:'devops',
    description:'Generate CI/CD pipeline: GitHub Actions, testing, deploy',
    defaultAgent:'DevOps', systemSuffix:'Generate CI/CD pipeline. Build, test, lint, deploy stages. Environment management, secrets, notifications. Complete workflow files.',
    maxTok:4096 },
  { type:'monitoring_setup', name:'Monitoring Setup', category:'devops',
    description:'Set up monitoring, logging, alerting, health checks',
    defaultAgent:'DevOps', systemSuffix:'Generate monitoring setup. Health endpoints, logging, metrics, alerting rules, dashboards. Complete config files.',
    maxTok:4096 },
  { type:'environment_config', name:'Environment Config', category:'devops',
    description:'Generate environment configs, secrets management, feature flags',
    defaultAgent:'DevOps', systemSuffix:'Generate environment configs. .env templates, config per environment, secrets management, feature flags. Complete files.',
    maxTok:2048 },

  // ══ DOCUMENTATION (3) ══
  { type:'readme_generation', name:'README Generation', category:'documentation',
    description:'Generate comprehensive README, setup guide, API docs',
    defaultAgent:'TechnicalWriter', systemSuffix:'Generate comprehensive README. Project overview, setup, usage, API reference, architecture, contributing. Complete markdown.',
    maxTok:4096 },
  { type:'api_documentation', name:'API Documentation', category:'documentation',
    description:'Generate API documentation with examples, schemas, errors',
    defaultAgent:'TechnicalWriter', systemSuffix:'Generate API documentation. All endpoints with examples, request/response schemas, error codes, authentication. Complete docs.',
    maxTok:4096 },
  { type:'code_comments', name:'Code Comments', category:'documentation',
    description:'Add comprehensive code comments, JSDoc, docstrings',
    defaultAgent:'TechnicalWriter', systemSuffix:'Add comprehensive documentation. JSDoc/docstrings for all public APIs, inline comments for complex logic. Complete annotated code.',
    maxTok:4096 },

  // ══ INTEGRATION (6) ══
  { type:'auth_integration', name:'Auth Integration', category:'integration',
    description:'Integrate authentication: OAuth, JWT, social login, MFA',
    defaultAgent:'Security', systemSuffix:'Implement authentication. OAuth providers, JWT management, social login, MFA, session handling. Complete working code.',
    maxTok:8192 },
  { type:'payment_integration', name:'Payment Integration', category:'integration',
    description:'Integrate payment: Stripe, PayPal, webhooks, subscriptions',
    defaultAgent:'BackendDev', systemSuffix:'Implement payment integration. Stripe/PayPal SDK, checkout, webhooks, subscription management. Complete working code.',
    maxTok:8192 },
  { type:'storage_integration', name:'Storage Integration', category:'integration',
    description:'Integrate file storage: S3, CDN, uploads, processing',
    defaultAgent:'BackendDev', systemSuffix:'Implement file storage. S3/Cloud storage, upload handling, CDN, image processing, cleanup. Complete working code.',
    maxTok:8192 },
  { type:'email_integration', name:'Email Integration', category:'integration',
    description:'Integrate email: SMTP, templates, queue, analytics',
    defaultAgent:'BackendDev', systemSuffix:'Implement email. SMTP/SES, templates, queue, analytics, unsubscribe. Complete working code.',
    maxTok:4096 },
  { type:'search_integration', name:'Search Integration', category:'integration',
    description:'Integrate search: Elasticsearch, Algolia, full-text search',
    defaultAgent:'BackendDev', systemSuffix:'Implement search. Full-text search, indexing, filtering, ranking, autocomplete. Complete working code.',
    maxTok:4096 },
  { type:'webhook_setup', name:'Webhook Setup', category:'integration',
    description:'Set up webhooks: incoming, outgoing, retry, signature verification',
    defaultAgent:'BackendDev', systemSuffix:'Implement webhooks. Incoming/outgoing, signature verification, retry logic, event processing. Complete working code.',
    maxTok:4096 },

  // ══ DATA (3) ══
  { type:'data_pipeline', name:'Data Pipeline', category:'data',
    description:'Build data pipeline: ETL, transforms, validation, loading',
    defaultAgent:'DataEngineer', systemSuffix:'Build data pipeline. ETL steps, transformations, validation, error handling, scheduling. Complete working code.',
    maxTok:8192 },
  { type:'data_validation', name:'Data Validation', category:'data',
    description:'Implement data validation: schemas, sanitization, type guards',
    defaultAgent:'FullStackDev', systemSuffix:'Implement data validation. Schema validation, sanitization, type guards, custom validators. Complete working code.',
    maxTok:4096 },
  { type:'data_migration', name:'Data Migration', category:'data',
    description:'Plan and implement data migration: mapping, transform, verify',
    defaultAgent:'DataEngineer', systemSuffix:'Plan data migration. Source-target mapping, transformation scripts, verification queries, rollback. Complete migration.',
    maxTok:4096 },

  // ══ AI/ML (4) ══
  { type:'ml_model_design', name:'ML Model Design', category:'ai_ml',
    description:'Design ML model architecture, training pipeline, evaluation',
    defaultAgent:'AIEngineer', systemSuffix:'Design ML model. Architecture, layers, hyperparameters, training pipeline, evaluation metrics. Output model design.',
    maxTok:4096 },
  { type:'llm_integration', name:'LLM Integration', category:'ai_ml',
    description:'Integrate LLM: API calls, prompt engineering, RAG, embeddings',
    defaultAgent:'AIEngineer', systemSuffix:'Implement LLM integration. API client, prompt management, RAG pipeline, embeddings, vector store. Complete working code.',
    maxTok:8192 },
  { type:'prompt_engineering', name:'Prompt Engineering', category:'ai_ml',
    description:'Design and optimize prompts, few-shot, chain-of-thought',
    defaultAgent:'AIEngineer', systemSuffix:'Design prompts. System prompts, few-shot examples, chain-of-thought, output formatting, guardrails. Complete prompt library.',
    maxTok:4096 },
  { type:'ai_agent_design', name:'AI Agent Design', category:'ai_ml',
    description:'Design AI agent: tools, memory, planning, execution loop',
    defaultAgent:'AIEngineer', systemSuffix:'Design AI agent. Tool definitions, memory management, planning, execution loop, error recovery. Complete agent architecture.',
    maxTok:4096 },

  // ══ NETWORK (2) ══
  { type:'network_recon', name:'Network Reconnaissance', category:'network',
    description:'Network scanning, port enumeration, service detection',
    defaultAgent:'NetworkEngineer', systemSuffix:'Perform network recon. Port scanning, service detection, OS fingerprinting, network mapping. Complete working tool.',
    maxTok:8192 },
  { type:'traffic_analysis', name:'Traffic Analysis', category:'network',
    description:'Network traffic capture, analysis, protocol decoding',
    defaultAgent:'NetworkEngineer', systemSuffix:'Analyze network traffic. Protocol decoding, pattern detection, anomaly identification. Complete analysis script.',
    maxTok:4096 },

  // ══ OSINT (3) ══
  { type:'osint_profile', name:'OSINT Profile', category:'osint',
    description:'Multi-platform OSINT: social media, public records, connections',
    defaultAgent:'OSINTAgent', systemSuffix:'Perform OSINT. Multi-platform search, profile correlation, network mapping, geolocation. Complete dossier.',
    maxTok:8192 },
  { type:'osinf_forensic', name:'Digital Forensics', category:'osint',
    description:'Digital forensics: image analysis, metadata, OCR, geolocation',
    defaultAgent:'ForensicAgent', systemSuffix:'Perform digital forensics. Image analysis, EXIF, OCR, geolocation, device fingerprinting. Complete forensic report.',
    maxTok:8192 },
  { type:'leak_analysis', name:'Leak Analysis', category:'osint',
    description:'Analyze leaked data, extract entities, cross-reference breaches',
    defaultAgent:'OSINTAgent', systemSuffix:'Analyze leaked data. Extract emails, passwords, IPs, phones, wallets. Cross-reference breaches. Complete analysis.',
    maxTok:8192 },

  // ══ EXPLOITATION (3) ══
  { type:'vuln_assessment', name:'Vulnerability Assessment', category:'exploitation',
    description:'Vulnerability scanning, CVE lookup, exploit development',
    defaultAgent:'Security', systemSuffix:'Assess vulnerabilities. Scan, identify CVEs, develop proof-of-concept exploits. Complete working code.',
    maxTok:8192 },
  { type:'exploit_development', name:'Exploit Development', category:'exploitation',
    description:'Develop exploits: payloads, shells, injection chains',
    defaultAgent:'RedTeamLead', systemSuffix:'Develop exploits. Payload generation, injection chains, shellcode, encoding. Complete working code.',
    maxTok:8192 },
  { type:'red_team_ops', name:'Red Team Operations', category:'exploitation',
    description:'Full red team: C2, lateral movement, persistence, exfil',
    defaultAgent:'RedTeamLead', systemSuffix:'Execute red team operation. C2 setup, lateral movement, privilege escalation, persistence, exfiltration. Complete working code.',
    maxTok:8192 },

  // ══ CRYPTO (2) ══
  { type:'crypto_engineering', name:'Crypto Engineering', category:'crypto',
    description:'Cryptography: encryption, hashing, signing, key management',
    defaultAgent:'CryptoSpecialist', systemSuffix:'Implement cryptography. Encryption/decryption, hashing, signing, key derivation, certificate management. Complete working code.',
    maxTok:8192 },
  { type:'blockchain_ops', name:'Blockchain Operations', category:'crypto',
    description:'Blockchain: wallets, transactions, smart contracts, DeFi',
    defaultAgent:'CryptoSpecialist', systemSuffix:'Implement blockchain operations. Wallet management, transactions, smart contracts, DeFi interactions. Complete working code.',
    maxTok:8192 },

  // ══ ANONYMIZATION (2) ══
  { type:'opsec_setup', name:'OPSEC Setup', category:'anonymization',
    description:'OPSEC: TOR, proxy chains, fingerprint spoofing, traffic obfuscation',
    defaultAgent:'OPSECAgent', systemSuffix:'Set up OPSEC. TOR configuration, proxy chains, fingerprint spoofing, traffic obfuscation, DNS leak prevention. Complete configs.',
    maxTok:8192 },
  { type:'anti_forensic', name:'Anti-Forensic Measures', category:'anonymization',
    description:'Anti-forensic: artifact removal, log cleaning, trace elimination',
    defaultAgent:'OPSECAgent', systemSuffix:'Implement anti-forensic measures. Artifact removal, log cleaning, trace elimination, metadata stripping. Complete working code.',
    maxTok:4096 },

  // ══ CONTENT (2) ══
  { type:'content_generation', name:'Content Generation', category:'content',
    description:'Generate content: articles, reports, documentation, scripts',
    defaultAgent:'ContentCreator', systemSuffix:'Generate high-quality content. Well-structured, engaging, accurate. Complete document with proper formatting.',
    maxTok:8192 },
  { type:'social_automation', name:'Social Automation', category:'content',
    description:'Social media automation: posting, engagement, analytics',
    defaultAgent:'ContentCreator', systemSuffix:'Implement social automation. Account management, scheduling, engagement, analytics. Complete working code.',
    maxTok:4096 },

  // ══ MIGRATION (2) ══
  { type:'framework_migration', name:'Framework Migration', category:'migration',
    description:'Migrate between frameworks: mapping, rewriting, testing',
    defaultAgent:'FullStackDev', systemSuffix:'Plan framework migration. Component mapping, API differences, rewrite strategy, testing plan. Complete migration guide.',
    maxTok:4096 },
  { type:'api_migration', name:'API Migration', category:'migration',
    description:'Migrate API versions: backward compatibility, deprecation',
    defaultAgent:'BackendDev', systemSuffix:'Plan API migration. Version mapping, backward compatibility, deprecation notices, client migration. Complete migration plan.',
    maxTok:4096 },
];

// ═══════════════════════════════════════════════════════════════
// EXPANSION ENGINE — Generates 500+ unique phases from templates
// ═══════════════════════════════════════════════════════════════

const phaseCache: Map<string, PhaseDefinition[]> | null = null;
let allPhases: PhaseDefinition[] | null = null;

function buildAllPhases(): PhaseDefinition[] {
  if (allPhases) return allPhases;

  const phases: PhaseDefinition[] = [];
  const seen = new Set<string>();

  for (const t of PHASE_TEMPLATES) {
    // 1) Base phase (no parameters)
    const base: PhaseDefinition = {
      id: t.type, type: t.type, name: t.name, category: t.category,
      description: t.description, defaultAgent: t.defaultAgent,
      systemPromptSuffix: t.systemSuffix, maxTokens: t.maxTok,
    };
    if (!seen.has(base.id)) { seen.add(base.id); phases.push(base); }

    // 2) Language-specific variants
    for (const lang of LANGUAGES) {
      const id = `${t.type}_${lang}`;
      if (!seen.has(id)) {
        seen.add(id);
        phases.push({
          ...base, id, name: `${t.name} [${lang}]`,
          language: lang,
          systemPromptSuffix: t.systemSuffix + ` Language: ${lang}. Use ${lang} idioms and best practices.`,
        });
      }
    }

    // 3) Framework-specific variants
    for (const fw of FRAMEWORKS) {
      const id = `${t.type}_${fw}`;
      if (!seen.has(id)) {
        seen.add(id);
        phases.push({
          ...base, id, name: `${t.name} [${fw}]`,
          framework: fw,
          systemPromptSuffix: t.systemSuffix + ` Framework: ${fw}. Use ${fw} conventions, patterns, and APIs.`,
        });
      }
    }

    // 4) Domain-specific variants
    for (const dom of DOMAINS) {
      const id = `${t.type}_d_${dom}`;
      if (!seen.has(id)) {
        seen.add(id);
        phases.push({
          ...base, id, name: `${t.name} [${dom}]`,
          domain: dom,
          systemPromptSuffix: t.systemSuffix + ` Domain: ${dom}. Apply ${dom}-specific patterns and requirements.`,
        });
      }
    }

    // 5) Language + Framework combos (code_gen phases only)
    if (t.category === 'code_gen') {
      const langFwMap: Record<string, string[]> = {
        typescript: ['nextjs','react','vue','angular','svelte','nestjs','express'],
        javascript: ['nextjs','react','vue','angular','svelte','express'],
        python: ['django','flask','fastapi','actix'],
        java: ['spring','spring'],
        kotlin: ['spring','flutter','react_native'],
        swift: ['flutter','react_native'],
        dart: ['flutter'],
        rust: ['actix'],
        go: ['actix','gin'],
        ruby: ['rails'],
        php: ['laravel'],
      };
      for (const [lang, fws] of Object.entries(langFwMap)) {
        for (const fw of fws) {
          const id = `${t.type}_${lang}_${fw}`;
          if (!seen.has(id)) {
            seen.add(id);
            phases.push({
              ...base, id,
              name: `${t.name} [${lang} + ${fw}]`,
              language: lang, framework: fw,
              systemPromptSuffix: t.systemSuffix + ` Language: ${lang}. Framework: ${fw}. Use ${fw} conventions with ${lang} best practices. Output COMPLETE files with all imports.`,
            });
          }
        }
      }
    }
  }

  allPhases = phases;
  return phases;
}

// ─── Public API ───

/** Get ALL expanded phases (500+) */
export function getAllPhases(): PhaseDefinition[] {
  return buildAllPhases();
}

/** Get phase count */
export function getPhaseCount(): number {
  return buildAllPhases().length;
}

/** Find phase by ID */
export function getPhaseById(id: string): PhaseDefinition | undefined {
  return buildAllPhases().find(p => p.id === id);
}

/** Find phases by type (returns base + all parameterized variants) */
export function getPhasesByType(type: string): PhaseDefinition[] {
  return buildAllPhases().filter(p => p.type === type);
}

/** Find phases by category */
export function getPhasesByCategory(category: PhaseCategory): PhaseDefinition[] {
  return buildAllPhases().filter(p => p.category === category);
}

/** Search phases by keyword */
export function searchPhases(query: string): PhaseDefinition[] {
  const q = query.toLowerCase();
  return buildAllPhases().filter(p =>
    p.name.toLowerCase().includes(q) ||
    p.type.toLowerCase().includes(q) ||
    p.description.toLowerCase().includes(q) ||
    p.category.includes(q)
  );
}

/** Get best matching phase for a request context */
export function getBestPhase(
  phaseType: string,
  language?: string,
  framework?: string,
  domain?: string,
): PhaseDefinition {
  const all = buildAllPhases();

  // Try exact match with language + framework
  if (language && framework) {
    const exact = all.find(p => p.type === phaseType && p.language === language && p.framework === framework);
    if (exact) return exact;
  }

  // Try language match
  if (language) {
    const langMatch = all.find(p => p.type === phaseType && p.language === language && !p.framework);
    if (langMatch) return langMatch;
  }

  // Try framework match
  if (framework) {
    const fwMatch = all.find(p => p.type === phaseType && p.framework === framework && !p.language);
    if (fwMatch) return fwMatch;
  }

  // Try domain match
  if (domain) {
    const domMatch = all.find(p => p.type === phaseType && p.domain === domain);
    if (domMatch) return domMatch;
  }

  // Fallback to base phase
  return all.find(p => p.id === phaseType) || all[0];
}

/** Get all phase types (55 base types) */
export function getPhaseTypes(): string[] {
  return PHASE_TEMPLATES.map(t => t.type);
}

/** Get phase categories with counts */
export function getPhaseCategories(): Record<string, number> {
  const all = buildAllPhases();
  const cats: Record<string, number> = {};
  for (const p of all) {
    cats[p.category] = (cats[p.category] || 0) + 1;
  }
  return cats;
}