import { useAppStore, type ViewKey } from '../state/store'
import LaunchView from './LaunchView'
import SessionView from './SessionView'
import HistoryView from './HistoryView'
import styles from './Shell.module.css'

const NAV: { key: ViewKey; label: string }[] = [
  { key: 'launch', label: 'Launch' },
  { key: 'session', label: 'Session' },
  { key: 'history', label: 'History' }
]

export default function Shell(): JSX.Element {
  const view = useAppStore((s) => s.view)
  const setView = useAppStore((s) => s.setView)
  const running = useAppStore((s) => s.running)
  const session = useAppStore((s) => s.session)
  const selectedProject = useAppStore((s) => s.selectedProject)
  const projects = useAppStore((s) => s.projects)

  const selectedName = projects.find((p) => p.path === selectedProject)?.name ?? 'None'
  const phase = session?.state?.phase ?? '--'
  const turn = session?.state?.turn ?? 0
  const maxTurns = session?.state?.max_turns ?? 10
  const mode = (session?.state?.mode ?? '--').toUpperCase()

  return (
    <div className={styles.shell}>
      <header className={styles.topbar}>
        <div className={styles.brand}>
          <div className={styles.brandMark}>AB</div>
          <div className={styles.brandText}>Agent Bridge</div>
          <div className={styles.brandDivider} />
          <div className={styles.brandSub}>Claude + Codex</div>
        </div>
        <div className={styles.spacer} />
        {selectedProject && (
          <div className={styles.meta}>
            <div className={styles.metaItem}>
              <span className={styles.metaLabel}>Project</span>
              <span className={styles.metaValue}>{selectedName}</span>
            </div>
            <div className={styles.metaItem}>
              <span className={styles.metaLabel}>Phase</span>
              <span className={styles.metaValue}>{phase}</span>
            </div>
            <div className={styles.metaItem}>
              <span className={styles.metaLabel}>Turn</span>
              <span className={styles.metaValue}>{turn}/{maxTurns}</span>
            </div>
            <div className={styles.metaItem}>
              <span className={styles.metaLabel}>Mode</span>
              <span className={styles.metaValue}>{mode}</span>
            </div>
          </div>
        )}
        {running && <div className={styles.runningBadge}>Running</div>}
      </header>

      <div className={styles.main}>
        <nav className={styles.sidebar}>
          <div className={styles.navSectionLabel}>Navigation</div>
          {NAV.map((entry) => (
            <button
              key={entry.key}
              className={
                view === entry.key
                  ? `${styles.navItem} ${styles.navItemActive}`
                  : styles.navItem
              }
              onClick={() => setView(entry.key)}
            >
              <span className={styles.navItemLabel}>{entry.label}</span>
            </button>
          ))}

          {selectedProject && (
            <>
              <div className={styles.navSectionLabel} style={{ marginTop: 'var(--space-5)' }}>
                Quick Actions
              </div>
              <button
                className={styles.navItem}
                onClick={() => window.api.bridge.openFolder(selectedProject)}
              >
                <span className={styles.navItemLabel}>Open in Explorer</span>
              </button>
            </>
          )}
        </nav>

        <main className={styles.content}>
          <div className={styles.contentInner}>
            {view === 'launch' && <LaunchView />}
            {view === 'session' && <SessionView />}
            {view === 'history' && <HistoryView />}
          </div>
        </main>
      </div>
    </div>
  )
}
