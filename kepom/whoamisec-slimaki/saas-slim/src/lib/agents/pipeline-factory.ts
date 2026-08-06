// ═══════════════════════════════════════════════════════════════
// WHOAMISecAI JARVIS v6.0 — Pipeline Factory
// 30+ base pipeline templates × 15 languages × 15 frameworks × 15 domains = 1,500+ unique pipelines
// ═══════════════════════════════════════════════════════════════

import type { PipelineDefinition } from './types';
import { LANGUAGES, FRAMEWORKS, DOMAINS } from './phase-factory';

// ─── Code-gen related categories (eligible for language+framework combos) ───
const CODE_GEN_CATEGORIES = new Set([
  'web_dev', 'mobile_dev', 'backend_dev', 'microservice', 'realtime',
  'e_commerce', 'saas', 'cli_tool', 'library', 'plugin', 'game_dev',
  'desktop_dev', 'system_tool', 'chatbot', 'dashboard', 'admin_panel',
  'cms', 'blog', 'auth_system', 'payment_system', 'search_system',
  'notification_system', 'email_system', 'file_system', 'websocket_app',
  'graphql', 'rest_api',
]);

// ─── Base Pipeline Templates (35 templates) ───
const PIPELINE_TEMPLATES: Array<{
  type: string; name: string; category: string; description: string;
  phaseTypes: string[]; executionMode: 'sequential' | 'parallel' | 'mixed'; defaultAgent: string;
}> = [
  // ══ WEB DEVELOPMENT (6) ══
  { type: 'fullstack_build', name: 'Full-Stack Build', category: 'web_dev',
    description: 'Complete full-stack application build from requirements to deployment-ready code',
    phaseTypes: ['requirements_analysis','architecture_design','schema_design','model_generation','api_route_generation','component_generation','page_generation','test_generation','code_review'],
    executionMode: 'mixed', defaultAgent: 'FullStackDev' },
  { type: 'frontend_build', name: 'Frontend Build', category: 'web_dev',
    description: 'Frontend-only application build with components, pages, and hooks',
    phaseTypes: ['requirements_analysis','ui_design','component_generation','page_generation','hook_generation','test_generation','bundle_optimization'],
    executionMode: 'mixed', defaultAgent: 'FrontendDev' },
  { type: 'backend_api', name: 'Backend API Build', category: 'web_dev',
    description: 'Complete backend API with database, services, controllers, middleware, and security',
    phaseTypes: ['requirements_analysis','api_design','schema_design','model_generation','repository_generation','service_generation','controller_generation','middleware_generation','api_route_generation','test_generation','security_review'],
    executionMode: 'sequential', defaultAgent: 'BackendDev' },
  { type: 'api_only', name: 'API-Only Service', category: 'web_dev',
    description: 'Standalone API service with routes, services, validation, and documentation',
    phaseTypes: ['requirements_analysis','api_design','model_generation','service_generation','api_route_generation','test_generation','api_documentation'],
    executionMode: 'sequential', defaultAgent: 'BackendDev' },

  // ══ MOBILE (2) ══
  { type: 'mobile_build', name: 'Mobile App Build', category: 'mobile_dev',
    description: 'Full mobile application with screens, navigation, state management, and native features',
    phaseTypes: ['requirements_analysis','ui_design','component_generation','screen_generation','navigation_generation','state_generation','native_bridge_generation','test_generation','performance_optimization'],
    executionMode: 'mixed', defaultAgent: 'MobileDev' },
  { type: 'mobile_cross_platform', name: 'Cross-Platform Mobile Build', category: 'mobile_dev',
    description: 'Cross-platform mobile app targeting iOS and Android simultaneously',
    phaseTypes: ['requirements_analysis','ui_design','component_generation','screen_generation','platform_adapter_generation','state_generation','test_generation','platform_test_generation','bundle_optimization'],
    executionMode: 'mixed', defaultAgent: 'MobileDev' },

  // ══ SECURITY (4) ══
  { type: 'security_audit', name: 'Security Audit', category: 'security',
    description: 'Comprehensive security audit with vulnerability assessment and remediation',
    phaseTypes: ['security_analysis','vuln_assessment','code_review','security_review','api_consistency_review'],
    executionMode: 'parallel', defaultAgent: 'Security' },
  { type: 'pentest_operation', name: 'Penetration Test', category: 'security',
    description: 'Full penetration testing operation from recon to exploitation',
    phaseTypes: ['network_recon','vuln_assessment','exploit_development','red_team_ops'],
    executionMode: 'sequential', defaultAgent: 'RedTeamLead' },
  { type: 'red_team_full', name: 'Full Red Team Operation', category: 'security',
    description: 'Complete red team engagement with OSINT, recon, exploitation, and anti-forensics',
    phaseTypes: ['osint_profile','network_recon','vuln_assessment','exploit_development','red_team_ops','anti_forensic'],
    executionMode: 'sequential', defaultAgent: 'RedTeamLead' },
  { type: 'threat_modeling', name: 'Threat Modeling', category: 'security',
    description: 'Systematic threat modeling with attack trees, STRIDE analysis, and mitigation planning',
    phaseTypes: ['requirements_analysis','architecture_analysis','security_analysis','risk_assessment','security_review'],
    executionMode: 'sequential', defaultAgent: 'Security' },

  // ══ DEVOPS (2) ══
  { type: 'devops_setup', name: 'DevOps Infrastructure Setup', category: 'devops',
    description: 'Complete CI/CD pipeline, containerization, and infrastructure as code',
    phaseTypes: ['requirements_analysis','architecture_design','dockerfile_generation','ci_cd_generation','monitoring_generation','security_hardening','documentation_generation'],
    executionMode: 'mixed', defaultAgent: 'DevOps' },
  { type: 'monitoring_setup', name: 'Monitoring & Observability Setup', category: 'devops',
    description: 'Application monitoring, logging, alerting, and dashboard setup',
    phaseTypes: ['requirements_analysis','architecture_design','metric_generation','logging_generation','alerting_generation','dashboard_generation','documentation_generation'],
    executionMode: 'parallel', defaultAgent: 'DevOps' },

  // ══ DATA (2) ══
  { type: 'data_pipeline_build', name: 'Data Pipeline Build', category: 'data',
    description: 'End-to-end data pipeline with ingestion, transformation, and storage',
    phaseTypes: ['requirements_analysis','architecture_design','schema_design','model_generation','etl_generation','pipeline_generation','test_generation','documentation_generation'],
    executionMode: 'sequential', defaultAgent: 'DataEngineer' },
  { type: 'ml_project', name: 'ML Project Build', category: 'ai_ml',
    description: 'Full machine learning project with data preparation, training, and deployment',
    phaseTypes: ['requirements_analysis','data_preparation','feature_engineering','model_training','model_evaluation','model_deployment','api_route_generation','monitoring_generation','documentation_generation'],
    executionMode: 'sequential', defaultAgent: 'MLEngineer' },

  // ══ OSINT & CRYPTO (2) ══
  { type: 'osint_operation', name: 'OSINT Operation', category: 'osint',
    description: 'Open-source intelligence gathering, analysis, and reporting',
    phaseTypes: ['osint_profile','data_collection','data_analysis','report_generation','threat_assessment'],
    executionMode: 'sequential', defaultAgent: 'OSINTAnalyst' },
  { type: 'crypto_project', name: 'Cryptography Project', category: 'crypto',
    description: 'Cryptographic implementation, key management, and security review',
    phaseTypes: ['requirements_analysis','architecture_design','crypto_implementation','security_review','penetration_test','documentation_generation'],
    executionMode: 'sequential', defaultAgent: 'Security' },

  // ══ CONTENT & MIGRATION (2) ══
  { type: 'content_project', name: 'Content Project', category: 'content',
    description: 'Content management, generation, and publishing pipeline',
    phaseTypes: ['requirements_analysis','content_strategy','content_generation','content_review','seo_optimization','publishing_generation','monitoring_generation'],
    executionMode: 'mixed', defaultAgent: 'ContentWriter' },
  { type: 'migration_project', name: 'Migration Project', category: 'migration',
    description: 'Codebase or infrastructure migration with compatibility validation',
    phaseTypes: ['codebase_analysis','dependency_analysis','migration_plan','code_generation','compatibility_analysis','test_generation','performance_optimization','documentation_generation'],
    executionMode: 'sequential', defaultAgent: 'Architect' },

  // ══ OPTIMIZATION & TESTING (2) ══
  { type: 'optimization_pass', name: 'Optimization Pass', category: 'optimization',
    description: 'Performance optimization, bundle analysis, and efficiency improvements',
    phaseTypes: ['performance_analysis','codebase_analysis','dependency_analysis','code_generation','performance_optimization','bundle_optimization','test_generation'],
    executionMode: 'parallel', defaultAgent: 'PerformanceEngineer' },
  { type: 'testing_suite', name: 'Testing Suite Build', category: 'testing',
    description: 'Comprehensive test suite with unit, integration, and e2e tests',
    phaseTypes: ['requirements_analysis','codebase_analysis','test_plan','test_generation','test_generation','test_generation','test_review','ci_cd_generation'],
    executionMode: 'mixed', defaultAgent: 'QAEngineer' },

  // ══ DOCUMENTATION (1) ══
  { type: 'documentation_suite', name: 'Documentation Suite', category: 'documentation',
    description: 'Complete documentation with API docs, guides, and architecture docs',
    phaseTypes: ['codebase_analysis','api_analysis','architecture_analysis','api_documentation','documentation_generation','content_review','seo_optimization'],
    executionMode: 'parallel', defaultAgent: 'TechnicalWriter' },

  // ══ MICROSERVICE (1) ══
  { type: 'microservice_build', name: 'Microservice Build', category: 'microservice',
    description: 'Independent microservice with API, data layer, and containerization',
    phaseTypes: ['requirements_analysis','api_design','schema_design','model_generation','service_generation','api_route_generation','middleware_generation','dockerfile_generation','test_generation','security_review'],
    executionMode: 'sequential', defaultAgent: 'BackendDev' },

  // ══ REALTIME (1) ══
  { type: 'realtime_app', name: 'Realtime Application', category: 'realtime',
    description: 'Realtime application with WebSockets, live updates, and event-driven architecture',
    phaseTypes: ['requirements_analysis','architecture_design','model_generation','service_generation','api_route_generation','websocket_generation','component_generation','test_generation','performance_optimization'],
    executionMode: 'mixed', defaultAgent: 'FullStackDev' },

  // ══ E-COMMERCE & SAAS (2) ══
  { type: 'e_commerce', name: 'E-Commerce Platform', category: 'e_commerce',
    description: 'Full e-commerce platform with product catalog, cart, checkout, and payments',
    phaseTypes: ['requirements_analysis','architecture_design','schema_design','model_generation','service_generation','api_route_generation','component_generation','page_generation','payment_integration','test_generation','security_review','performance_optimization'],
    executionMode: 'mixed', defaultAgent: 'FullStackDev' },
  { type: 'saas_build', name: 'SaaS Platform Build', category: 'saas',
    description: 'Multi-tenant SaaS platform with auth, billing, and tenant isolation',
    phaseTypes: ['requirements_analysis','architecture_design','schema_design','model_generation','service_generation','api_route_generation','middleware_generation','component_generation','page_generation','auth_integration','billing_integration','test_generation','security_review'],
    executionMode: 'mixed', defaultAgent: 'FullStackDev' },

  // ══ TOOL & LIBRARY BUILDS (3) ══
  { type: 'cli_tool', name: 'CLI Tool Build', category: 'cli_tool',
    description: 'Command-line tool with argument parsing, validation, and output formatting',
    phaseTypes: ['requirements_analysis','architecture_design','component_generation','service_generation','test_generation','documentation_generation','bundle_optimization'],
    executionMode: 'sequential', defaultAgent: 'BackendDev' },
  { type: 'library_build', name: 'Library Build', category: 'library',
    description: 'Reusable library with API design, implementation, tests, and documentation',
    phaseTypes: ['requirements_analysis','api_design','component_generation','test_generation','api_documentation','documentation_generation','bundle_optimization'],
    executionMode: 'sequential', defaultAgent: 'FullStackDev' },
  { type: 'plugin_build', name: 'Plugin Build', category: 'plugin',
    description: 'Plugin or extension with lifecycle hooks, configuration, and compatibility layer',
    phaseTypes: ['requirements_analysis','architecture_design','component_generation','hook_generation','test_generation','documentation_generation','bundle_optimization'],
    executionMode: 'sequential', defaultAgent: 'FrontendDev' },

  // ══ GAME & DESKTOP (2) ══
  { type: 'game_build', name: 'Game Build', category: 'game_dev',
    description: 'Game application with game loop, entity system, physics, and rendering',
    phaseTypes: ['requirements_analysis','architecture_design','component_generation','entity_generation','physics_generation','rendering_generation','ui_generation','test_generation','performance_optimization'],
    executionMode: 'mixed', defaultAgent: 'GameDev' },
  { type: 'desktop_app', name: 'Desktop Application Build', category: 'desktop_dev',
    description: 'Native desktop application with window management, file system access, and system integration',
    phaseTypes: ['requirements_analysis','architecture_design','ui_design','component_generation','page_generation','system_bridge_generation','file_generation','test_generation','bundle_optimization'],
    executionMode: 'mixed', defaultAgent: 'DesktopDev' },

  // ══ SPECIALIZED SYSTEMS (5) ══
  { type: 'chatbot_build', name: 'Chatbot Build', category: 'chatbot',
    description: 'Conversational AI chatbot with NLU, dialogue management, and integrations',
    phaseTypes: ['requirements_analysis','architecture_design','nlu_generation','dialogue_generation','integration_generation','api_route_generation','component_generation','test_generation','documentation_generation'],
    executionMode: 'mixed', defaultAgent: 'FullStackDev' },
  { type: 'dashboard_build', name: 'Dashboard Build', category: 'dashboard',
    description: 'Data dashboard with charts, filters, real-time updates, and export capabilities',
    phaseTypes: ['requirements_analysis','architecture_design','schema_design','service_generation','api_route_generation','component_generation','page_generation','test_generation','performance_optimization'],
    executionMode: 'mixed', defaultAgent: 'FrontendDev' },
  { type: 'admin_panel', name: 'Admin Panel Build', category: 'admin_panel',
    description: 'Admin panel with CRUD operations, role-based access, and data management',
    phaseTypes: ['requirements_analysis','architecture_design','schema_design','model_generation','service_generation','api_route_generation','middleware_generation','component_generation','page_generation','test_generation','security_review'],
    executionMode: 'mixed', defaultAgent: 'FullStackDev' },
  { type: 'cms_build', name: 'CMS Build', category: 'cms',
    description: 'Content management system with content modeling, editing, and publishing',
    phaseTypes: ['requirements_analysis','architecture_design','schema_design','model_generation','service_generation','api_route_generation','component_generation','page_generation','media_generation','test_generation'],
    executionMode: 'mixed', defaultAgent: 'FullStackDev' },
  { type: 'blog_platform', name: 'Blog Platform Build', category: 'blog',
    description: 'Blog platform with posts, categories, comments, search, and SEO',
    phaseTypes: ['requirements_analysis','architecture_design','schema_design','model_generation','service_generation','api_route_generation','component_generation','page_generation','search_generation','seo_optimization','test_generation'],
    executionMode: 'mixed', defaultAgent: 'FullStackDev' },

  // ══ SUBSYSTEM BUILDS (6) ══
  { type: 'authentication_system', name: 'Authentication System', category: 'auth_system',
    description: 'Complete auth system with login, registration, OAuth, MFA, and session management',
    phaseTypes: ['requirements_analysis','architecture_design','schema_design','model_generation','service_generation','middleware_generation','api_route_generation','component_generation','test_generation','security_review'],
    executionMode: 'sequential', defaultAgent: 'Security' },
  { type: 'payment_system', name: 'Payment System', category: 'payment_system',
    description: 'Payment processing system with checkout, refunds, subscriptions, and webhook handling',
    phaseTypes: ['requirements_analysis','architecture_design','schema_design','model_generation','service_generation','api_route_generation','webhook_generation','test_generation','security_review'],
    executionMode: 'sequential', defaultAgent: 'BackendDev' },
  { type: 'search_system', name: 'Search System', category: 'search_system',
    description: 'Full-text search system with indexing, ranking, filtering, and suggestions',
    phaseTypes: ['requirements_analysis','architecture_design','schema_design','index_generation','service_generation','api_route_generation','component_generation','test_generation','performance_optimization'],
    executionMode: 'mixed', defaultAgent: 'BackendDev' },
  { type: 'notification_system', name: 'Notification System', category: 'notification_system',
    description: 'Multi-channel notification system with email, push, SMS, and in-app notifications',
    phaseTypes: ['requirements_analysis','architecture_design','schema_design','model_generation','service_generation','queue_generation','template_generation','api_route_generation','test_generation'],
    executionMode: 'mixed', defaultAgent: 'BackendDev' },
  { type: 'email_system', name: 'Email System', category: 'email_system',
    description: 'Email system with templates, sending, tracking, and automation',
    phaseTypes: ['requirements_analysis','architecture_design','template_generation','service_generation','queue_generation','api_route_generation','test_generation','documentation_generation'],
    executionMode: 'sequential', defaultAgent: 'BackendDev' },
  { type: 'file_upload_system', name: 'File Upload System', category: 'file_system',
    description: 'File upload system with storage, processing, thumbnails, and CDN integration',
    phaseTypes: ['requirements_analysis','architecture_design','schema_design','model_generation','service_generation','processing_generation','api_route_generation','component_generation','test_generation','security_review'],
    executionMode: 'mixed', defaultAgent: 'FullStackDev' },

  // ══ API STYLES (3) ══
  { type: 'websocket_realtime', name: 'WebSocket Realtime Service', category: 'websocket_app',
    description: 'WebSocket-based realtime service with rooms, events, and reconnection handling',
    phaseTypes: ['requirements_analysis','architecture_design','model_generation','service_generation','websocket_generation','test_generation','documentation_generation','performance_optimization'],
    executionMode: 'sequential', defaultAgent: 'BackendDev' },
  { type: 'graphql_api', name: 'GraphQL API Build', category: 'graphql',
    description: 'GraphQL API with schema, resolvers, subscriptions, and relay compliance',
    phaseTypes: ['requirements_analysis','schema_design','model_generation','resolver_generation','subscription_generation','api_route_generation','test_generation','api_documentation'],
    executionMode: 'sequential', defaultAgent: 'BackendDev' },
  { type: 'rest_api_optimization', name: 'REST API Optimization', category: 'rest_api',
    description: 'REST API optimization with caching, rate limiting, pagination, and HATEOAS',
    phaseTypes: ['api_analysis','performance_analysis','dependency_analysis','code_generation','middleware_generation','test_generation','api_documentation','performance_optimization'],
    executionMode: 'parallel', defaultAgent: 'BackendDev' },
];

// ─── Language → Framework compatibility map (for code_gen combo expansion) ───
const LANG_FW_MAP: Record<string, string[]> = {
  typescript: ['nextjs', 'react', 'vue', 'angular', 'svelte', 'nestjs', 'express'],
  javascript: ['nextjs', 'react', 'vue', 'angular', 'svelte', 'express'],
  python: ['django', 'flask', 'fastapi', 'actix'],
  java: ['spring'],
  kotlin: ['spring', 'flutter', 'react_native'],
  swift: ['flutter', 'react_native'],
  dart: ['flutter'],
  rust: ['actix'],
  go: ['actix'],
  csharp: ['spring'],
  ruby: ['rails'],
  php: ['rails'],
  cpp: [],
  shell: [],
  sql: [],
};

// ─── Expansion & Caching ───
let allPipelines: PipelineDefinition[] | null = null;

function buildAllPipelines(): PipelineDefinition[] {
  if (allPipelines) return allPipelines;

  const pipelines: PipelineDefinition[] = [];
  const seen = new Set<string>();

  for (const t of PIPELINE_TEMPLATES) {
    // 1) Base pipeline (no params)
    const base: PipelineDefinition = {
      id: t.type,
      type: t.type,
      name: t.name,
      category: t.category,
      description: t.description,
      phaseTypes: t.phaseTypes,
      executionMode: t.executionMode,
      defaultAgent: t.defaultAgent,
    };
    if (!seen.has(base.id)) {
      seen.add(base.id);
      pipelines.push(base);
    }

    // 2) Language-specific variants
    for (const lang of LANGUAGES) {
      const id = `${t.type}_${lang}`;
      if (!seen.has(id)) {
        seen.add(id);
        pipelines.push({
          ...base, id,
          type: t.type,
          name: `${t.name} [${lang}]`,
          language: lang,
          description: `${t.description} using ${lang}`,
        });
      }
    }

    // 3) Framework-specific variants
    for (const fw of FRAMEWORKS) {
      const id = `${t.type}_${fw}`;
      if (!seen.has(id)) {
        seen.add(id);
        pipelines.push({
          ...base, id,
          type: t.type,
          name: `${t.name} [${fw}]`,
          framework: fw,
          description: `${t.description} with ${fw}`,
        });
      }
    }

    // 4) Domain-specific variants
    for (const dom of DOMAINS) {
      const id = `${t.type}_d_${dom}`;
      if (!seen.has(id)) {
        seen.add(id);
        pipelines.push({
          ...base, id,
          type: t.type,
          name: `${t.name} [${dom}]`,
          domain: dom,
          description: `${t.description} for ${dom} domain`,
        });
      }
    }

    // 5) Language + Framework combos (only for code_gen related categories)
    if (CODE_GEN_CATEGORIES.has(t.category)) {
      for (const [lang, fws] of Object.entries(LANG_FW_MAP)) {
        for (const fw of fws) {
          const id = `${t.type}_${lang}_${fw}`;
          if (!seen.has(id)) {
            seen.add(id);
            pipelines.push({
              ...base, id,
              type: t.type,
              name: `${t.name} [${lang} + ${fw}]`,
              language: lang,
              framework: fw,
              description: `${t.description} using ${lang} with ${fw}`,
            });
          }
        }
      }
    }

    // 6) Language + Domain combos
    for (const lang of LANGUAGES) {
      for (const dom of DOMAINS) {
        const id = `${t.type}_${lang}_d_${dom}`;
        if (!seen.has(id)) {
          seen.add(id);
          pipelines.push({
            ...base, id,
            type: t.type,
            name: `${t.name} [${lang} / ${dom}]`,
            language: lang,
            domain: dom,
            description: `${t.description} using ${lang} for ${dom} domain`,
          });
        }
      }
    }

    // 7) Framework + Domain combos
    for (const fw of FRAMEWORKS) {
      for (const dom of DOMAINS) {
        const id = `${t.type}_${fw}_d_${dom}`;
        if (!seen.has(id)) {
          seen.add(id);
          pipelines.push({
            ...base, id,
            type: t.type,
            name: `${t.name} [${fw} / ${dom}]`,
            framework: fw,
            domain: dom,
            description: `${t.description} with ${fw} for ${dom} domain`,
          });
        }
      }
    }
  }

  allPipelines = pipelines;
  return pipelines;
}

// ─── Public API ───

/** Get ALL expanded pipelines (1,000+) */
export function getAllPipelines(): PipelineDefinition[] {
  return buildAllPipelines();
}

/** Get pipeline count */
export function getPipelineCount(): number {
  return buildAllPipelines().length;
}

/** Find pipeline by ID */
export function getPipelineById(id: string): PipelineDefinition | undefined {
  return buildAllPipelines().find(p => p.id === id);
}

/** Get pipelines by category */
export function getPipelinesByCategory(category: string): PipelineDefinition[] {
  return buildAllPipelines().filter(p => p.category === category);
}

/** Search pipelines by keyword across name, type, description, category */
export function searchPipelines(query: string): PipelineDefinition[] {
  const q = query.toLowerCase();
  return buildAllPipelines().filter(p =>
    p.name.toLowerCase().includes(q) ||
    p.type.toLowerCase().includes(q) ||
    p.description.toLowerCase().includes(q) ||
    p.category.includes(q) ||
    (p.language && p.language.includes(q)) ||
    (p.framework && p.framework.includes(q)) ||
    (p.domain && p.domain.includes(q))
  );
}

/**
 * Get best matching pipeline for a request context.
 * Priority: exact language+framework match > language match > framework match > domain match > base.
 */
export function getBestPipeline(
  type: string,
  language?: string,
  framework?: string,
  domain?: string,
): PipelineDefinition {
  const all = buildAllPipelines();

  // Try exact match with language + framework
  if (language && framework) {
    const exact = all.find(
      p => p.type === type && p.language === language && p.framework === framework,
    );
    if (exact) return exact;
  }

  // Try exact match with language + domain
  if (language && domain) {
    const langDom = all.find(
      p => p.type === type && p.language === language && p.domain === domain,
    );
    if (langDom) return langDom;
  }

  // Try exact match with framework + domain
  if (framework && domain) {
    const fwDom = all.find(
      p => p.type === type && p.framework === framework && p.domain === domain,
    );
    if (fwDom) return fwDom;
  }

  // Try language match
  if (language) {
    const langMatch = all.find(
      p => p.type === type && p.language === language && !p.framework && !p.domain,
    );
    if (langMatch) return langMatch;
  }

  // Try framework match
  if (framework) {
    const fwMatch = all.find(
      p => p.type === type && p.framework === framework && !p.language && !p.domain,
    );
    if (fwMatch) return fwMatch;
  }

  // Try domain match
  if (domain) {
    const domMatch = all.find(
      p => p.type === type && p.domain === domain && !p.language && !p.framework,
    );
    if (domMatch) return domMatch;
  }

  // Fallback: any language match regardless of domain
  if (language) {
    const anyLang = all.find(p => p.type === type && p.language === language);
    if (anyLang) return anyLang;
  }

  // Fallback: any framework match
  if (framework) {
    const anyFw = all.find(p => p.type === type && p.framework === framework);
    if (anyFw) return anyFw;
  }

  // Fallback: base pipeline
  const base = all.find(p => p.id === type);
  if (base) return base;

  // Ultimate fallback: first pipeline
  return all[0];
}