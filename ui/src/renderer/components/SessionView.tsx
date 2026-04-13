import { useEffect, useState } from 'react'
import { useAppStore } from '../state/store'
import { TRAIT_OPTIONS } from '@shared/types'
import type { Blocker } from '@shared/types'
import ThreadViewer from './ThreadViewer'
import LogViewer from './LogViewer'
import AutoNudge from './AutoNudge'
import styles from './SessionView.module.css'

export default function SessionView(): JSX.Element {
  const session = useAppStore((s) => s.session)
  const selectedProject = useAppStore((s) => s.selectedProject)
  const running = useAppStore((s) => s.running)
  const runError = useAppStore((s) => s.runError)
  const refreshSession = useAppStore((s) => s.refreshSession)
  const runBridge = useAppStore((s) => s.runBridge)
  const endSessionFn = useAppStore((s) => s.endSession)
  const interjectFn = useAppStore((s) => s.interject)
  const showBlockerModal = useAppStore((s) => s.showBlockerModal)
  const setShowBlockerModal = useAppStore((s) => s.setShowBlockerModal)

  const [interjectText, setInterjectText] = useState('')
  const [sending, setSending] = useState(false)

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

  const { state, thread, blockers } = session
  const isDone = state.phase === 'done'
  const isDiscussing = state.phase === 'discuss'
  const isImplementing = state.phase === 'implement'
  const isReviewing = state.phase === 'review'
  const hasBlockers = blockers && blockers.length > 0

  // Get trait labels for display
  const activeTraitLabels = (state.traits || [])
    .map((id) => TRAIT_OPTIONS.find((t) => t.id === id)?.label)
    .filter(Boolean) as string[]

  const handleInterject = async (): Promise<void> => {
    if (!interjectText.trim() || !selectedProject || sending) return
    setSending(true)
    const ok = await interjectFn(selectedProject, interjectText.trim())
    if (ok) setInterjectText('')
    setSending(false)
  }

  const handleInterjectKeyDown = (e: React.KeyboardEvent): void => {
    if (e.key === 'Enter' && e.ctrlKey && interjectText.trim()) {
      handleInterject()
    }
  }

  const handleLaunch = (): void => {
    if (hasBlockers) {
      setShowBlockerModal(true)
    } else {
      window.api.bridge.launchProject(selectedProject)
    }
  }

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
          <StatusCell label="Mode" value={(state.mode || 'pair').toUpperCase()} />
        </div>

        {/* Active traits */}
        {activeTraitLabels.length > 0 && (
          <div className={styles.traitRow}>
            <span className={styles.traitLabel}>Traits:</span>
            {activeTraitLabels.map((label) => (
              <span key={label} className={styles.traitTag}>{label}</span>
            ))}
          </div>
        )}

        <div className={styles.statusActions}>
          {!running && (
            <button
              className={styles.actionBtn}
              onClick={() => runBridge(selectedProject)}
              disabled={running}
            >
              {isDone ? 'Re-run Bridge' : 'Resume Bridge'}
            </button>
          )}
          {running && (
            <button className={styles.actionBtn} disabled>
              Running...
            </button>
          )}
          <button
            className={styles.actionBtnSecondary}
            onClick={() => refreshSession()}
            disabled={running}
          >
            Refresh
          </button>
          {isDone && (
            <button
              className={styles.actionBtnLaunch}
              onClick={handleLaunch}
            >
              {hasBlockers ? 'Launch (has blockers)' : 'Launch Project'}
            </button>
          )}
          <button
            className={styles.actionBtnSecondary}
            onClick={() => window.api.bridge.openFolder(selectedProject)}
          >
            Open Folder
          </button>
          <button
            className={styles.actionBtnDanger}
            onClick={() => {
              if (confirm('End this session? This removes the .bridge/ folder and all thread history. Project files are kept.')) {
                endSessionFn(selectedProject)
              }
            }}
            disabled={running}
          >
            End Session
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

      {/* Blocker modal */}
      {showBlockerModal && hasBlockers && (
        <BlockerModal
          blockers={blockers}
          onDismiss={() => setShowBlockerModal(false)}
          onLaunchAnyway={() => {
            setShowBlockerModal(false)
            window.api.bridge.launchProject(selectedProject)
          }}
        />
      )}

      {/* Blockers banner (when done and has blockers) */}
      {isDone && hasBlockers && !showBlockerModal && (
        <div className={styles.blockerBanner} onClick={() => setShowBlockerModal(true)}>
          {blockers.length} external blocker{blockers.length > 1 ? 's' : ''} detected
          -- click to review before launching
        </div>
      )}

      {/* Live agent output */}
      <LogViewer />

      {/* User interject */}
      <div className={styles.interjectBar}>
        <textarea
          className={styles.interjectInput}
          value={interjectText}
          onChange={(e) => setInterjectText(e.target.value)}
          onKeyDown={handleInterjectKeyDown}
          placeholder="Steer the agents: type feedback and it will appear in the thread for both agents to read on their next turn..."
          rows={2}
          disabled={sending}
        />
        <button
          className={styles.interjectBtn}
          onClick={handleInterject}
          disabled={!interjectText.trim() || sending}
        >
          {sending ? 'Sending...' : 'Interject'}
        </button>
        <span className={styles.interjectHint}>Ctrl+Enter to send</span>
      </div>

      {/* Auto-nudge */}
      <AutoNudge />

      {/* Thread (newest first) */}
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
  const valueClass = wide
    ? styles.statusValueWrap
    : `${styles.statusValue} ${highlight ? styles.statusValueHighlight : ''}`
  return (
    <div className={`${styles.statusCell} ${wide ? styles.statusCellWide : ''}`}>
      <span className={styles.statusLabel}>{label}</span>
      <span className={valueClass}>{value}</span>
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

function BlockerModal({ blockers, onDismiss, onLaunchAnyway }: {
  blockers: Blocker[]
  onDismiss: () => void
  onLaunchAnyway: () => void
}): JSX.Element {
  return (
    <div className={styles.modalOverlay}>
      <div className={styles.modal}>
        <h3 className={styles.modalTitle}>External Blockers Detected</h3>
        <p className={styles.modalDesc}>
          The agents encountered external services that require manual setup
          before the project is fully functional:
        </p>
        <div className={styles.blockerList}>
          {blockers.map((b, i) => (
            <div key={i} className={styles.blockerItem}>
              <span className={styles.blockerService}>{b.service}</span>
              <span className={styles.blockerReason}>{b.reason}</span>
              <span className={styles.blockerBlocking}>Blocks: {b.blocking}</span>
            </div>
          ))}
        </div>
        <div className={styles.modalActions}>
          <button className={styles.actionBtnSecondary} onClick={onDismiss}>
            Go Back
          </button>
          <button className={styles.actionBtnLaunch} onClick={onLaunchAnyway}>
            Launch Anyway
          </button>
        </div>
      </div>
    </div>
  )
}
