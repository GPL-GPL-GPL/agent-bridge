import { useEffect, useRef, useCallback } from 'react'
import { useAppStore } from '../state/store'
import styles from './AutoNudge.module.css'

export default function AutoNudge(): JSX.Element {
  const autoNudgeEnabled = useAppStore((s) => s.autoNudgeEnabled)
  const autoNudgeIntervalMs = useAppStore((s) => s.autoNudgeIntervalMs)
  const setAutoNudge = useAppStore((s) => s.setAutoNudge)
  const setAutoNudgeInterval = useAppStore((s) => s.setAutoNudgeInterval)
  const selectedProject = useAppStore((s) => s.selectedProject)
  const running = useAppStore((s) => s.running)
  const session = useAppStore((s) => s.session)
  const nudgeBridge = useAppStore((s) => s.nudgeBridge)

  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const lastNudgeRef = useRef<number>(0)

  const doNudge = useCallback(() => {
    if (!selectedProject || running) return
    // Only nudge if the session is in a done state (review completed)
    const phase = session?.state?.phase
    if (phase !== 'done') return

    window.api.log.info('auto-nudge triggered', { project: selectedProject })
    lastNudgeRef.current = Date.now()
    nudgeBridge(selectedProject)
  }, [selectedProject, running, session, nudgeBridge])

  // Set up / tear down the interval
  useEffect(() => {
    if (timerRef.current) {
      clearInterval(timerRef.current)
      timerRef.current = null
    }

    if (autoNudgeEnabled && selectedProject) {
      timerRef.current = setInterval(doNudge, autoNudgeIntervalMs)
    }

    return () => {
      if (timerRef.current) {
        clearInterval(timerRef.current)
        timerRef.current = null
      }
    }
  }, [autoNudgeEnabled, autoNudgeIntervalMs, selectedProject, doNudge])

  const intervalHours = autoNudgeIntervalMs / (60 * 60 * 1000)

  return (
    <div className={styles.root}>
      <div className={styles.row}>
        <label className={styles.toggleLabel}>
          <input
            type="checkbox"
            checked={autoNudgeEnabled}
            onChange={(e) => setAutoNudge(e.target.checked)}
            className={styles.checkbox}
          />
          <span>Auto-nudge every</span>
        </label>
        <select
          className={styles.intervalSelect}
          value={autoNudgeIntervalMs}
          onChange={(e) => setAutoNudgeInterval(Number(e.target.value))}
          disabled={!autoNudgeEnabled}
        >
          <option value={1800000}>30 min</option>
          <option value={3600000}>1 hour</option>
          <option value={7200000}>2 hours</option>
          <option value={14400000}>4 hours</option>
        </select>
        {autoNudgeEnabled && (
          <span className={styles.activeLabel}>
            Active -- improvement cycle every {intervalHours < 1 ? '30 min' : `${intervalHours}h`}
          </span>
        )}
      </div>
      <p className={styles.hint}>
        When enabled, starts a new improvement cycle at the chosen interval.
        The agents assess the current state of the project and propose the
        highest-impact improvement to aesthetics, workflow, security,
        functionality, or code efficiency. Only triggers when the session is
        in the "done" phase.
      </p>
    </div>
  )
}
