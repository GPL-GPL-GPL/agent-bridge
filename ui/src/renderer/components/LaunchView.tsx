import { useState } from 'react'
import { useAppStore } from '../state/store'
import styles from './LaunchView.module.css'

export default function LaunchView(): JSX.Element {
  const projects = useAppStore((s) => s.projects)
  const loadingProjects = useAppStore((s) => s.loadingProjects)
  const refreshProjects = useAppStore((s) => s.refreshProjects)
  const running = useAppStore((s) => s.running)
  const initAndRun = useAppStore((s) => s.initAndRun)
  const runError = useAppStore((s) => s.runError)

  const [selectedPath, setSelectedPath] = useState('')
  const [topic, setTopic] = useState('')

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

  return (
    <div className={styles.root}>
      <div className={styles.header}>
        <h1 className={styles.title}>Launch Agent Bridge</h1>
        <p className={styles.subtitle}>
          Pick a project, describe what you want changed, and kick it off.
          Claude proposes, Codex comments, they agree, Claude codes, Codex reviews.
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
          </div>
          <p className={styles.hint}>
            Projects from C:\Users\gabeb\projects\
          </p>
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
