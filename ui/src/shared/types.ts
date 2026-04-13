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
}

export interface SessionInfo {
  state: BridgeState
  thread: ThreadMessage[]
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

export interface Api {
  bridge: {
    listProjects: () => Promise<ProjectEntry[]>
    createProject: (name: string) => Promise<RunResult & { path?: string }>
    init: (projectPath: string, topic: string) => Promise<RunResult>
    run: (projectPath: string) => Promise<RunResult>
    nudge: (projectPath: string) => Promise<RunResult>
    interject: (projectPath: string, message: string) => Promise<RunResult>
    getSession: (projectPath: string) => Promise<SessionInfo | null>
    endSession: (projectPath: string) => Promise<RunResult>
    openFolder: (projectPath: string) => Promise<void>
    launchProject: (projectPath: string) => Promise<{ ok: boolean; launched: string }>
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
