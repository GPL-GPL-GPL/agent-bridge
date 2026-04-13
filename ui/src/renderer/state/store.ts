import { create } from 'zustand'
import type { ProjectEntry, SessionInfo, CollaborationMode, HistoryEntry } from '@shared/types'

export type ViewKey = 'launch' | 'session' | 'history'

interface AppState {
  // UI
  view: ViewKey
  setView: (v: ViewKey) => void

  // Projects list
  projects: ProjectEntry[]
  loadingProjects: boolean
  refreshProjects: () => Promise<void>

  // Selected project
  selectedProject: string | null
  selectProject: (path: string | null) => void

  // Session state (for the selected project)
  session: SessionInfo | null
  loadingSession: boolean
  refreshSession: () => Promise<void>

  // Bridge run
  running: boolean
  runError: string | null

  // Launch config
  selectedMode: CollaborationMode
  selectedTraits: string[]
  setMode: (mode: CollaborationMode) => void
  toggleTrait: (traitId: string) => void

  // Launch a new session
  initAndRun: (projectPath: string, topic: string) => Promise<void>

  // Run bridge on existing session
  runBridge: (projectPath: string) => Promise<void>

  // Nudge: reset done session and run improvement cycle
  nudgeBridge: (projectPath: string) => Promise<void>

  // Interject: write a user message into the thread
  interject: (projectPath: string, message: string) => Promise<boolean>

  // End session: wipe .bridge/ and go back to launch
  endSession: (projectPath: string) => Promise<void>

  // Auto-nudge
  autoNudgeEnabled: boolean
  autoNudgeIntervalMs: number
  setAutoNudge: (enabled: boolean) => void
  setAutoNudgeInterval: (ms: number) => void

  // Blocker modal
  showBlockerModal: boolean
  setShowBlockerModal: (show: boolean) => void

  // Run history
  historyEntries: HistoryEntry[]
  loadingHistory: boolean
  refreshHistory: () => Promise<void>
  selectedHistoryId: string | null
  historySession: SessionInfo | null
  viewHistoryEntry: (id: string) => Promise<void>
}

export const useAppStore = create<AppState>((set, get) => ({
  view: 'launch',
  setView: (v) => set({ view: v }),

  projects: [],
  loadingProjects: false,
  refreshProjects: async () => {
    set({ loadingProjects: true })
    try {
      const projects = await window.api.bridge.listProjects()
      set({ projects, loadingProjects: false })
    } catch {
      set({ loadingProjects: false })
    }
  },

  selectedProject: null,
  selectProject: (path) => {
    set({ selectedProject: path, session: null })
    if (path) {
      get().refreshSession()
    }
  },

  session: null,
  loadingSession: false,
  refreshSession: async () => {
    const projectPath = get().selectedProject
    if (!projectPath) return
    set({ loadingSession: true })
    try {
      const session = await window.api.bridge.getSession(projectPath)
      set({ session, loadingSession: false })
    } catch {
      set({ loadingSession: false })
    }
  },

  running: false,
  runError: null,

  selectedMode: 'pair',
  selectedTraits: [],
  setMode: (mode) => set({ selectedMode: mode }),
  toggleTrait: (traitId) => {
    const current = get().selectedTraits
    if (current.includes(traitId)) {
      set({ selectedTraits: current.filter((t) => t !== traitId) })
    } else {
      set({ selectedTraits: [...current, traitId] })
    }
  },

  initAndRun: async (projectPath, topic) => {
    const { selectedMode, selectedTraits } = get()
    set({ running: true, runError: null, view: 'session', selectedProject: projectPath })
    try {
      window.api.log.info('initAndRun', { projectPath, topic, mode: selectedMode, traits: selectedTraits })
      const initResult = await window.api.bridge.init(projectPath, topic, selectedMode, selectedTraits)
      if (!initResult.ok) {
        set({ running: false, runError: initResult.error ?? 'Init failed' })
        return
      }
      // Refresh to show the initial state
      await get().refreshSession()

      // Now run the full pipeline
      const runResult = await window.api.bridge.run(projectPath)
      if (!runResult.ok) {
        set({ running: false, runError: runResult.error ?? 'Run failed' })
      } else {
        set({ running: false, runError: null })
        // Save to history when complete
        window.api.bridge.saveHistory(projectPath)
        // Auto-launch the project when the bridge completes
        window.api.bridge.launchProject(projectPath)
      }
      // Refresh final state
      await get().refreshSession()
    } catch (err) {
      set({ running: false, runError: (err as Error).message })
    }
  },

  runBridge: async (projectPath) => {
    set({ running: true, runError: null })
    try {
      const result = await window.api.bridge.run(projectPath)
      if (!result.ok) {
        set({ running: false, runError: result.error ?? 'Run failed' })
      } else {
        set({ running: false, runError: null })
        window.api.bridge.saveHistory(projectPath)
        window.api.bridge.launchProject(projectPath)
      }
      await get().refreshSession()
    } catch (err) {
      set({ running: false, runError: (err as Error).message })
    }
  },

  interject: async (projectPath, message) => {
    try {
      const result = await window.api.bridge.interject(projectPath, message)
      if (!result.ok) {
        set({ runError: result.error ?? 'Interject failed' })
        return false
      }
      await get().refreshSession()
      return true
    } catch (err) {
      set({ runError: (err as Error).message })
      return false
    }
  },

  endSession: async (projectPath) => {
    try {
      // Save to history before ending
      await window.api.bridge.saveHistory(projectPath)
      const result = await window.api.bridge.endSession(projectPath)
      if (!result.ok) {
        set({ runError: result.error ?? 'Failed to end session' })
        return
      }
      set({ session: null, runError: null })
      await get().refreshProjects()
    } catch (err) {
      set({ runError: (err as Error).message })
    }
  },

  nudgeBridge: async (projectPath) => {
    set({ running: true, runError: null })
    try {
      const result = await window.api.bridge.nudge(projectPath)
      if (!result.ok) {
        set({ running: false, runError: result.error ?? 'Nudge failed' })
      } else {
        set({ running: false, runError: null })
        window.api.bridge.saveHistory(projectPath)
        window.api.bridge.launchProject(projectPath)
      }
      await get().refreshSession()
    } catch (err) {
      set({ running: false, runError: (err as Error).message })
    }
  },

  autoNudgeEnabled: false,
  autoNudgeIntervalMs: 60 * 60 * 1000, // 1 hour
  setAutoNudge: (enabled) => set({ autoNudgeEnabled: enabled }),
  setAutoNudgeInterval: (ms) => set({ autoNudgeIntervalMs: ms }),

  showBlockerModal: false,
  setShowBlockerModal: (show) => set({ showBlockerModal: show }),

  historyEntries: [],
  loadingHistory: false,
  selectedHistoryId: null,
  historySession: null,
  refreshHistory: async () => {
    set({ loadingHistory: true })
    try {
      const entries = await window.api.bridge.listHistory()
      set({ historyEntries: entries, loadingHistory: false })
    } catch {
      set({ loadingHistory: false })
    }
  },
  viewHistoryEntry: async (id) => {
    set({ selectedHistoryId: id, historySession: null })
    // History sessions are stored as full snapshots -- fetch from main process
    // For now we store the full session in the history JSON, but we'd need
    // a getHistorySession IPC. Since we don't have that exposed yet, we'll
    // use the entries list. This is a simplified version.
    set({ view: 'history' })
  },
}))
