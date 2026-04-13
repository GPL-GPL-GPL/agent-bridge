import { useEffect } from 'react'
import { useAppStore } from '../state/store'
import ThreadViewer from './ThreadViewer'
import AutoNudge from './AutoNudge'
import styles from './SessionView.module.css'

export default function SessionView(): JSX.Element {
  const session = useAppStore((s) => s.session)
  const selectedProject = useAppStore((s) => s.selectedProject)
  const running = useAppStore((s) => s.running)
  const runError = useAppStore((s) => s.runError)
  const refreshSession = useAppStore((s) => s.refreshSession)
  const runBridge = useAppStore((s) => s.runBridge)

  // Poll session state every 5s while running
  useEffect(() => {
    if (!running || !selectedProject) return
    const timer = setInterval(() => {
      refreshSession()
    }, 5000)
    return () => clearInterval(timer)
  }, [running, selectedProject, refreshSession])

  if (!selectedProject) {
    return (
      <div className={styles.empty}>
        <p>No project selected. Go to Launch to pick one.</p>
      </div>
    )
  }

  if (!session) {
    return (
      <div className={styles.empty}>
        <p>No bridge session found for this project.</p>
        <p className={styles.hint}>Go to Launch to start one.</p>
      </div>
    )
  }

  const { state, thread } = session
  const isDone = state.phase === 'done'
  const isDiscussing = state.phase === 'discuss'
  const isImplementing = state.phase === 'implement'
  const isReviewing = state.phase === 'review'

  return (
    <div className={styles.root}>
      {/* Status bar */}
      <div className={styles.statusBar}>
        <div className={styles.statusGrid}>
          <StatusCell label="Topic" value={state.topic} wide />
          <StatusCell label="Phase" value={state.phase} highlight={!isDone} />
          <StatusCell label="Status" value={state.status} />
          <StatusCell label="Turn" value={`${state.turn} / ${state.max_turns}`} />
          <StatusCell label="Next" value={state.next_speaker} />
        </div>

        <div className={styles.statusActions}>
          {isDone && (
            <button
              className={styles.actionBtn}
              onClick={() => runBridge(selectedProject)}
              disabled={running}
            >
              {running ? 'Running...' : 'Re-run Bridge'}
            </button>
          )}
          <button
            className={styles.actionBtnSecondary}
            onClick={() => refreshSession()}
            disabled={running}
          >
            Refresh
          </button>
          <button
            className={styles.actionBtnSecondary}
            onClick={() => window.api.bridge.openFolder(selectedProject)}
          >
            Open Folder
          </button>
        </div>
      </div>

      {/* Phase progress */}
      <div className={styles.phaseBar}>
        <PhaseStep label="Discuss" active={isDiscussing} done={!isDiscussing && state.turn > 0} />
        <div className={styles.phaseConnector} />
        <PhaseStep label="Implement" active={isImplementing} done={isReviewing || isDone} />
        <div className={styles.phaseConnector} />
        <PhaseStep label="Review" active={isReviewing} done={isDone} />
        <div className={styles.phaseConnector} />
        <PhaseStep label="Done" active={isDone} done={false} />
      </div>

      {runError && (
        <div className={styles.error}>{runError}</div>
      )}

      {running && (
        <div className={styles.runningBanner}>
          Agents are working. The thread below updates every 5 seconds.
        </div>
      )}

      {/* Auto-nudge */}
      <AutoNudge />

      {/* Thread */}
      <ThreadViewer messages={thread} />
    </div>
  )
}

function StatusCell({ label, value, wide, highlight }: {
  label: string
  value: string
  wide?: boolean
  highlight?: boolean
}): JSX.Element {
  return (
    <div className={`${styles.statusCell} ${wide ? styles.statusCellWide : ''}`}>
      <span className={styles.statusLabel}>{label}</span>
      <span className={`${styles.statusValue} ${highlight ? styles.statusValueHighlight : ''}`}>
        {value}
      </span>
    </div>
  )
}

function PhaseStep({ label, active, done }: {
  label: string
  active: boolean
  done: boolean
}): JSX.Element {
  let cls = styles.phaseStep
  if (active) cls += ` ${styles.phaseStepActive}`
  if (done) cls += ` ${styles.phaseStepDone}`
  return <div className={cls}>{label}</div>
}
