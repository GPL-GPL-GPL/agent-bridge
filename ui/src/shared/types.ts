// Types shared between main, preload, and renderer.
// Nothing here imports from `electron`.

export interface ThreadMessage {
  index: number
  speaker: string
  timestamp: string
  replies_to: number | null
  body: string
  filename: string
}

export type CollaborationMode = 'pair' | 'adversarial' | 'relay' | 'swarm'

export interface TraitDefinition {
  id: string
  label: string
  description: string
}

export const TRAIT_OPTIONS: TraitDefinition[] = [
  { id: 'architecture_skeptic', label: 'Architecture Skeptic', description: 'Agents scrutinize every structural and scaling decision' },
  { id: 'security_paranoid', label: 'Security Paranoid', description: 'Agents treat every proposal as potentially insecure' },
  { id: 'ux_critic', label: 'UX Critic', description: 'Agents push hard on user experience and accessibility' },
  { id: 'code_quality_hawk', label: 'Code Quality Hawk', description: 'Agents hold every line to production-grade standards' },
  { id: 'testing_zealot', label: 'Testing Zealot', description: 'Agents insist on test strategies for non-trivial logic' },
  { id: 'performance_hawk', label: 'Performance Hawk', description: 'Agents challenge any operation that could be slow at scale' },
]

export const MODE_OPTIONS: { id: CollaborationMode; label: string; description: string }[] = [
  { id: 'pair', label: 'Pair', description: 'Claude proposes, Codex comments, they converge. Standard mode.' },
  { id: 'adversarial', label: 'Adversarial', description: 'Both agents actively challenge every decision. Deeper analysis.' },
  { id: 'relay', label: 'Relay', description: 'Claude designs architecture, Codex implements, Claude reviews.' },
  { id: 'swarm', label: 'Swarm', description: 'Specialized agent passes: architect, frontend, backend, QA.' },
]

export interface Blocker {
  service: string
  reason: string
  blocking: string
}

export interface BridgeState {
  topic: string
  project_path: string
  turn: number
  next_speaker: string
  message_count: number
  phase: 'discuss' | 'implement' | 'review' | 'done'
  status: string
  max_turns: number
  started_at: string | null
  last_updated: string | null
  mode: CollaborationMode
  traits: string[]
}

export interface SessionInfo {
  state: BridgeState
  thread: ThreadMessage[]
  blockers: Blocker[]
}

export interface ProjectEntry {
  name: string
  path: string
  hasBridge: boolean
}

export interface RunResult {
  ok: boolean
  error?: string
  state?: BridgeState
}

export interface HistoryEntry {
  id: string
  projectName: string
  projectPath: string
  topic: string
  mode: CollaborationMode
  traits: string[]
  completedAt: string
  turns: number
  phase: string
}

export interface Api {
  bridge: {
    listProjects: () => Promise<ProjectEntry[]>
    createProject: (name: string) => Promise<RunResult & { path?: string }>
    init: (projectPath: string, topic: string, mode?: CollaborationMode, traits?: string[]) => Promise<RunResult>
    run: (projectPath: string) => Promise<RunResult>
    nudge: (projectPath: string) => Promise<RunResult>
    interject: (projectPath: string, message: string) => Promise<RunResult>
    getSession: (projectPath: string) => Promise<SessionInfo | null>
    endSession: (projectPath: string) => Promise<RunResult>
    openFolder: (projectPath: string) => Promise<void>
    launchProject: (projectPath: string) => Promise<{ ok: boolean; launched: string }>
    saveHistory: (projectPath: string) => Promise<RunResult>
    listHistory: () => Promise<HistoryEntry[]>
  }
  log: {
    error: (msg: string, meta?: Record<string, unknown>) => void
    info: (msg: string, meta?: Record<string, unknown>) => void
  }
  onLogLine: (callback: (line: string) => void) => () => void
}

declare global {
  interface Window {
    api: Api
  }
}
