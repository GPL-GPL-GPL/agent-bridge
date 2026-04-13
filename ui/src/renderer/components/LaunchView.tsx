import { useState } from 'react'
import { useAppStore } from '../state/store'
import { MODE_OPTIONS, TRAIT_OPTIONS } from '@shared/types'
import styles from './LaunchView.module.css'

export default function LaunchView(): JSX.Element {
  const projects = useAppStore((s) => s.projects)
  const loadingProjects = useAppStore((s) => s.loadingProjects)
  const refreshProjects = useAppStore((s) => s.refreshProjects)
  const running = useAppStore((s) => s.running)
  const initAndRun = useAppStore((s) => s.initAndRun)
  const runError = useAppStore((s) => s.runError)
  const selectedMode = useAppStore((s) => s.selectedMode)
  const selectedTraits = useAppStore((s) => s.selectedTraits)
  const setMode = useAppStore((s) => s.setMode)
  const toggleTrait = useAppStore((s) => s.toggleTrait)

  const [selectedPath, setSelectedPath] = useState('')
  const [topic, setTopic] = useState('')

  // New project creation
  const [showNewProject, setShowNewProject] = useState(false)
  const [newProjectName, setNewProjectName] = useState('')
  const [createError, setCreateError] = useState('')
  const [creating, setCreating] = useState(false)

  const canLaunch = selectedPath && topic.trim().length > 5 && !running

  const handleLaunch = (): void => {
    if (!canLaunch) return
    initAndRun(selectedPath, topic.trim())
  }

  const handleKeyDown = (e: React.KeyboardEvent): void => {
    if (e.key === 'Enter' && e.ctrlKey && canLaunch) {
      handleLaunch()
    }
  }

  const handleCreateProject = async (): Promise<void> => {
    if (!newProjectName.trim() || creating) return
    setCreating(true)
    setCreateError('')

    try {
      const result = await window.api.bridge.createProject(newProjectName.trim())
      if (!result.ok) {
        setCreateError(result.error ?? 'Failed to create project')
        setCreating(false)
        return
      }

      // Refresh the list, select the new project, close the form
      await refreshProjects()
      if (result.path) {
        setSelectedPath(result.path)
      }
      setNewProjectName('')
      setShowNewProject(false)
    } catch (err) {
      setCreateError((err as Error).message)
    } finally {
      setCreating(false)
    }
  }

  const handleCreateKeyDown = (e: React.KeyboardEvent): void => {
    if (e.key === 'Enter' && newProjectName.trim()) {
      handleCreateProject()
    }
    if (e.key === 'Escape') {
      setShowNewProject(false)
      setNewProjectName('')
      setCreateError('')
    }
  }

  return (
    <div className={styles.root}>
      <div className={styles.header}>
        <h1 className={styles.title}>Launch Agent Bridge</h1>
        <p className={styles.subtitle}>
          Pick a project, describe what you want changed, configure collaboration
          settings, and kick it off.
        </p>
      </div>

      <div className={styles.card}>
        <div className={styles.field}>
          <label className={styles.label}>Project</label>
          <div className={styles.selectRow}>
            <select
              className={styles.select}
              value={selectedPath}
              onChange={(e) => setSelectedPath(e.target.value)}
              disabled={running}
            >
              <option value="">Select a project...</option>
              {projects.map((p) => (
                <option key={p.path} value={p.path}>
                  {p.name}{p.hasBridge ? ' (has session)' : ''}
                </option>
              ))}
            </select>
            <button
              className={styles.refreshBtn}
              onClick={() => refreshProjects()}
              disabled={loadingProjects}
              title="Refresh project list"
            >
              {loadingProjects ? '...' : 'Refresh'}
            </button>
            <button
              className={showNewProject ? styles.newBtnActive : styles.newBtn}
              onClick={() => {
                setShowNewProject(!showNewProject)
                setCreateError('')
              }}
              disabled={running}
              title="Create a new project folder"
            >
              {showNewProject ? 'Cancel' : 'New'}
            </button>
          </div>

          {/* New project inline form */}
          {showNewProject && (
            <div className={styles.newProjectForm}>
              <input
                className={styles.newProjectInput}
                type="text"
                value={newProjectName}
                onChange={(e) => setNewProjectName(e.target.value)}
                onKeyDown={handleCreateKeyDown}
                placeholder="my-new-project"
                autoFocus
                disabled={creating}
              />
              <button
                className={styles.createBtn}
                onClick={handleCreateProject}
                disabled={!newProjectName.trim() || creating}
              >
                {creating ? 'Creating...' : 'Create'}
              </button>
            </div>
          )}
          {showNewProject && (
            <p className={styles.hint}>
              Enter a name. It becomes a folder at C:\Users\gabeb\projects\your-name-here.
              Spaces and special characters get converted to hyphens.
            </p>
          )}
          {createError && (
            <div className={styles.createError}>{createError}</div>
          )}
          {!showNewProject && (
            <p className={styles.hint}>
              Projects from C:\Users\gabeb\projects\ -- or click New to create one.
            </p>
          )}
        </div>

        <div className={styles.field}>
          <label className={styles.label}>What do you want changed?</label>
          <textarea
            className={styles.textarea}
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Describe the change, fix, or feature you want. Be specific -- the agents will read your project files to understand the codebase."
            rows={5}
            disabled={running}
          />
          <p className={styles.hint}>
            Ctrl+Enter to launch. Be concrete: "Add error handling to the API routes"
            beats "improve the code".
          </p>
        </div>

        {/* Collaboration Mode */}
        <div className={styles.field}>
          <label className={styles.label}>Collaboration Mode</label>
          <div className={styles.modeGrid}>
            {MODE_OPTIONS.map((m) => (
              <button
                key={m.id}
                className={`${styles.modeCard} ${selectedMode === m.id ? styles.modeCardActive : ''}`}
                onClick={() => setMode(m.id)}
                disabled={running}
              >
                <span className={styles.modeLabel}>{m.label}</span>
                <span className={styles.modeDesc}>{m.description}</span>
              </button>
            ))}
          </div>
        </div>

        {/* Agent Trait Flags */}
        <div className={styles.field}>
          <label className={styles.label}>Agent Personality Traits</label>
          <p className={styles.hint}>
            Inject skeptical personality traits that make agents more critical
            of each other's work. Select any combination.
          </p>
          <div className={styles.traitGrid}>
            {TRAIT_OPTIONS.map((t) => {
              const active = selectedTraits.includes(t.id)
              return (
                <button
                  key={t.id}
                  className={`${styles.traitChip} ${active ? styles.traitChipActive : ''}`}
                  onClick={() => toggleTrait(t.id)}
                  disabled={running}
                  title={t.description}
                >
                  {t.label}
                </button>
              )
            })}
          </div>
        </div>

        <div className={styles.actions}>
          <button
            className={styles.launchBtn}
            onClick={handleLaunch}
            disabled={!canLaunch}
          >
            {running ? 'Running...' : 'Launch Bridge'}
          </button>
        </div>

        {runError && (
          <div className={styles.error}>
            {runError}
          </div>
        )}
      </div>

      {/* Existing sessions */}
      {projects.some((p) => p.hasBridge) && (
        <div className={styles.card}>
          <h2 className={styles.sectionTitle}>Existing Sessions</h2>
          <div className={styles.sessionList}>
            {projects
              .filter((p) => p.hasBridge)
              .map((p) => (
                <button
                  key={p.path}
                  className={styles.sessionItem}
                  onClick={() => {
                    useAppStore.getState().selectProject(p.path)
                    useAppStore.getState().setView('session')
                  }}
                >
                  <span className={styles.sessionName}>{p.name}</span>
                  <span className={styles.sessionArrow}>View</span>
                </button>
              ))}
          </div>
        </div>
      )}
    </div>
  )
}
