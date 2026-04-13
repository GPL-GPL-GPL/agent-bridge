import { useEffect } from 'react'
import { useAppStore } from '../state/store'
import { TRAIT_OPTIONS, MODE_OPTIONS } from '@shared/types'
import styles from './HistoryView.module.css'

export default function HistoryView(): JSX.Element {
  const entries = useAppStore((s) => s.historyEntries)
  const loading = useAppStore((s) => s.loadingHistory)
  const refreshHistory = useAppStore((s) => s.refreshHistory)

  useEffect(() => {
    refreshHistory()
  }, [refreshHistory])

  return (
    <div className={styles.root}>
      <div className={styles.header}>
        <h1 className={styles.title}>Run History</h1>
        <button
          className={styles.refreshBtn}
          onClick={() => refreshHistory()}
          disabled={loading}
        >
          {loading ? '...' : 'Refresh'}
        </button>
      </div>

      {entries.length === 0 && !loading && (
        <div className={styles.empty}>
          No completed sessions yet. Run a bridge session and it will appear here.
        </div>
      )}

      <div className={styles.list}>
        {entries.map((entry) => {
          const modeLabel = MODE_OPTIONS.find((m) => m.id === entry.mode)?.label || entry.mode
          const traitLabels = (entry.traits || [])
            .map((id) => TRAIT_OPTIONS.find((t) => t.id === id)?.label)
            .filter(Boolean)
          const completedDate = new Date(entry.completedAt).toLocaleString('en-US', {
            month: 'short',
            day: 'numeric',
            year: 'numeric',
            hour: '2-digit',
            minute: '2-digit',
          })

          return (
            <div key={entry.id} className={styles.card}>
              <div className={styles.cardHeader}>
                <span className={styles.projectName}>{entry.projectName}</span>
                <span className={styles.cardDate}>{completedDate}</span>
              </div>
              <div className={styles.cardTopic}>{entry.topic}</div>
              <div className={styles.cardMeta}>
                <span className={styles.metaItem}>
                  Mode: <strong>{modeLabel}</strong>
                </span>
                <span className={styles.metaItem}>
                  Turns: <strong>{entry.turns}</strong>
                </span>
                <span className={styles.metaItem}>
                  Phase: <strong>{entry.phase}</strong>
                </span>
              </div>
              {traitLabels.length > 0 && (
                <div className={styles.traitRow}>
                  {traitLabels.map((label) => (
                    <span key={label} className={styles.traitTag}>{label}</span>
                  ))}
                </div>
              )}
              <div className={styles.cardActions}>
                <button
                  className={styles.viewBtn}
                  onClick={() => {
                    useAppStore.getState().selectProject(entry.projectPath)
                    useAppStore.getState().setView('session')
                  }}
                >
                  View Project
                </button>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
