import { spawn } from 'node:child_process'
import { readFile, readdir, stat, mkdir, writeFile } from 'node:fs/promises'
import { join, resolve, basename } from 'node:path'
import { existsSync } from 'node:fs'
import { getLogger, logError } from './logger'
import type { BridgeState, ThreadMessage, SessionInfo, ProjectEntry, RunResult, Blocker, HistoryEntry, CollaborationMode } from '@shared/types'

// Paths relative to the monorepo layout: agent-bridge/ui/ is this app,
// agent-bridge/scripts/ is the Python orchestrator.
const BRIDGE_SCRIPTS = resolve(__dirname, '..', '..', '..', 'scripts')
const PROJECTS_DIR = resolve('C:/Users/gabeb/projects')
const HISTORY_DIR = resolve('C:/Users/gabeb/projects/.bridge-history')

function python(): string {
  return 'python'
}

// ---------------------------------------------------------------------------
// List all folders in ~/projects that could be targets
// ---------------------------------------------------------------------------
export async function listProjects(): Promise<ProjectEntry[]> {
  const log = getLogger()
  try {
    const entries = await readdir(PROJECTS_DIR, { withFileTypes: true })
    const projects: ProjectEntry[] = []
    for (const entry of entries) {
      if (!entry.isDirectory()) continue
      if (entry.name.startsWith('.')) continue
      const fullPath = join(PROJECTS_DIR, entry.name)
      const hasBridge = existsSync(join(fullPath, '.bridge', 'state.json'))
      projects.push({ name: entry.name, path: fullPath, hasBridge })
    }
    projects.sort((a, b) => a.name.localeCompare(b.name))
    return projects
  } catch (err) {
    logError('listProjects failed', err)
    return []
  }
}

// ---------------------------------------------------------------------------
// Create a new project folder
// ---------------------------------------------------------------------------
export async function createProject(name: string): Promise<{ ok: boolean; error?: string; path?: string }> {
  const log = getLogger()
  // Sanitize: lowercase, replace spaces/special chars with hyphens
  const safeName = name
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9\-_]/g, '-')
    .replace(/-+/g, '-')
    .replace(/^-|-$/g, '')

  if (!safeName || safeName.length < 2) {
    return { ok: false, error: 'Project name must be at least 2 characters (letters, numbers, hyphens).' }
  }

  const fullPath = join(PROJECTS_DIR, safeName)

  if (existsSync(fullPath)) {
    return { ok: false, error: `Folder "${safeName}" already exists. Pick a different name or select it from the dropdown.` }
  }

  try {
    await mkdir(fullPath, { recursive: true })
    log.info({ name: safeName, path: fullPath }, 'created new project folder')

    // Init git repo so Codex can use git diff for reviews
    const { execFileSync } = await import('node:child_process')
    try {
      execFileSync('git', ['init'], { cwd: fullPath, windowsHide: true })
      log.info({ path: fullPath }, 'initialized git repo')
    } catch (gitErr) {
      log.warn({ path: fullPath, err: gitErr }, 'git init failed (non-fatal)')
    }

    return { ok: true, path: fullPath }
  } catch (err) {
    logError('createProject failed', err)
    return { ok: false, error: (err as Error).message }
  }
}

// ---------------------------------------------------------------------------
// Initialize a new bridge session
// ---------------------------------------------------------------------------
export async function initBridge(
  projectPath: string,
  topic: string,
  mode: CollaborationMode = 'pair',
  traits: string[] = []
): Promise<RunResult> {
  const log = getLogger()
  log.info({ projectPath, topic, mode, traits }, 'initBridge')

  // Ensure git repo exists (Codex needs it for diff-based reviews)
  if (!existsSync(join(projectPath, '.git'))) {
    try {
      const { execFileSync } = await import('node:child_process')
      execFileSync('git', ['init'], { cwd: projectPath, windowsHide: true })
      log.info({ projectPath }, 'initialized git repo for existing project')
    } catch (gitErr) {
      log.warn({ projectPath, err: gitErr }, 'git init failed (non-fatal)')
    }
  }

  try {
    const args = [
      join(BRIDGE_SCRIPTS, 'start.py'),
      topic,
      '--project', projectPath,
      '--mode', mode,
    ]
    if (traits.length > 0) {
      args.push('--traits', traits.join(','))
    }
    const result = await runPython(args)
    if (result.exitCode !== 0) {
      return { ok: false, error: result.stderr || `start.py exited with code ${result.exitCode}` }
    }
    const state = await readState(projectPath)
    return { ok: true, state: state ?? undefined }
  } catch (err) {
    logError('initBridge failed', err)
    return { ok: false, error: (err as Error).message }
  }
}

// ---------------------------------------------------------------------------
// Run the bridge pipeline (discuss -> implement -> review)
// This runs in the background; the renderer polls state.json for progress.
// ---------------------------------------------------------------------------
export async function runBridge(projectPath: string): Promise<RunResult> {
  const log = getLogger()
  log.info({ projectPath }, 'runBridge')

  try {
    const result = await runPython([
      join(BRIDGE_SCRIPTS, 'bridge.py'),
      '--project', projectPath
    ]) // no timeout -- Python has per-CLI timeouts

    if (result.exitCode !== 0) {
      return { ok: false, error: result.stderr || `bridge.py exited with code ${result.exitCode}` }
    }
    const state = await readState(projectPath)
    return { ok: true, state: state ?? undefined }
  } catch (err) {
    logError('runBridge failed', err)
    return { ok: false, error: (err as Error).message }
  }
}

// ---------------------------------------------------------------------------
// End session: remove .bridge/ folder
// ---------------------------------------------------------------------------
export async function endSession(projectPath: string): Promise<RunResult> {
  const log = getLogger()
  log.info({ projectPath }, 'endSession')

  const bridgeDir = join(projectPath, '.bridge')
  if (!existsSync(bridgeDir)) {
    return { ok: true }
  }

  try {
    const { rm } = await import('node:fs/promises')
    await rm(bridgeDir, { recursive: true, force: true })
    log.info({ projectPath }, 'removed .bridge/ directory')
    return { ok: true }
  } catch (err) {
    logError('endSession failed', err)
    return { ok: false, error: (err as Error).message }
  }
}

// ---------------------------------------------------------------------------
// Launch: detect what the project built and open it
// ---------------------------------------------------------------------------
export async function launchProject(projectPath: string): Promise<{ ok: boolean; launched: string }> {
  const log = getLogger()
  const { shell } = await import('electron')

  // Priority order: index.html, package.json (npm start), *.py (python), folder
  const indexHtml = join(projectPath, 'index.html')
  const packageJson = join(projectPath, 'package.json')

  if (existsSync(indexHtml)) {
    log.info({ projectPath }, 'launching index.html in browser')
    await shell.openPath(indexHtml)
    return { ok: true, launched: 'index.html' }
  }

  if (existsSync(packageJson)) {
    try {
      const raw = await readFile(packageJson, 'utf-8')
      const pkg = JSON.parse(raw)
      if (pkg.scripts?.start || pkg.scripts?.dev) {
        const script = pkg.scripts.start ? 'start' : 'dev'
        log.info({ projectPath, script }, 'launching npm project')
        const { spawn: nodeSpawn } = await import('node:child_process')
        nodeSpawn('npm', ['run', script], {
          cwd: projectPath,
          stdio: 'ignore',
          detached: true,
          windowsHide: true
        }).unref()
        return { ok: true, launched: `npm run ${script}` }
      }
    } catch {
      // fall through
    }
  }

  // Fallback: open the folder
  log.info({ projectPath }, 'no launchable entry point found, opening folder')
  await shell.openPath(projectPath)
  return { ok: true, launched: 'folder' }
}

// ---------------------------------------------------------------------------
// Nudge: reset a done session and run a new improvement cycle
// ---------------------------------------------------------------------------
export async function nudgeBridge(projectPath: string): Promise<RunResult> {
  const log = getLogger()
  log.info({ projectPath }, 'nudgeBridge')

  try {
    const result = await runPython([
      join(BRIDGE_SCRIPTS, 'bridge.py'),
      '--project', projectPath,
      '--nudge'
    ]) // no timeout -- Python has per-CLI timeouts

    if (result.exitCode !== 0) {
      return { ok: false, error: result.stderr || `bridge.py --nudge exited with code ${result.exitCode}` }
    }
    const state = await readState(projectPath)
    return { ok: true, state: state ?? undefined }
  } catch (err) {
    logError('nudgeBridge failed', err)
    return { ok: false, error: (err as Error).message }
  }
}

// ---------------------------------------------------------------------------
// Interject: write a user message into the thread
// ---------------------------------------------------------------------------
export async function interject(projectPath: string, message: string): Promise<RunResult> {
  const log = getLogger()
  log.info({ projectPath, messageLen: message.length }, 'interject')

  try {
    const bridgeDir = join(projectPath, '.bridge')
    const threadDir = join(bridgeDir, 'thread')
    const stateFile = join(bridgeDir, 'state.json')

    if (!existsSync(stateFile)) {
      return { ok: false, error: 'No bridge session found' }
    }

    // Read current state
    const stateRaw = await readFile(stateFile, 'utf-8')
    const state = JSON.parse(stateRaw)

    // Find the next index
    const files = (await readdir(threadDir)).filter(f => f.endsWith('.md')).sort()
    let nextIndex = 0
    if (files.length > 0) {
      const last = files[files.length - 1]
      nextIndex = parseInt(last.split('-')[0], 10) + 1
    }

    // Write the user message
    const ts = new Date().toISOString()
    const filename = `${String(nextIndex).padStart(4, '0')}-user.md`
    const content = [
      '---',
      `index: ${nextIndex}`,
      'speaker: user',
      `timestamp: ${ts}`,
      'replies_to: null',
      '---',
      '',
      message
    ].join('\n')

    await writeFile(join(threadDir, filename), content, 'utf-8')

    // Update state message count
    state.message_count = nextIndex + 1
    state.last_updated = ts
    await writeFile(stateFile, JSON.stringify(state, null, 2) + '\n', 'utf-8')

    log.info({ filename }, 'user interjection written')
    return { ok: true, state }
  } catch (err) {
    logError('interject failed', err)
    return { ok: false, error: (err as Error).message }
  }
}

// ---------------------------------------------------------------------------
// Read current session state + thread + blockers
// ---------------------------------------------------------------------------
export async function getSession(projectPath: string): Promise<SessionInfo | null> {
  const state = await readState(projectPath)
  if (!state) return null

  const thread = await readThread(projectPath)
  const blockers = await readBlockers(projectPath)
  return { state, thread, blockers }
}

async function readState(projectPath: string): Promise<BridgeState | null> {
  const stateFile = join(projectPath, '.bridge', 'state.json')
  try {
    const raw = await readFile(stateFile, 'utf-8')
    return JSON.parse(raw) as BridgeState
  } catch {
    return null
  }
}

async function readThread(projectPath: string): Promise<ThreadMessage[]> {
  const threadDir = join(projectPath, '.bridge', 'thread')
  try {
    const files = (await readdir(threadDir))
      .filter(f => f.endsWith('.md'))
      .sort()

    const messages: ThreadMessage[] = []
    for (const filename of files) {
      const raw = await readFile(join(threadDir, filename), 'utf-8')
      const parsed = parseThreadFile(raw, filename)
      if (parsed) messages.push(parsed)
    }
    return messages
  } catch {
    return []
  }
}

async function readBlockers(projectPath: string): Promise<Blocker[]> {
  const blockersFile = join(projectPath, '.bridge', 'blockers.json')
  try {
    const raw = await readFile(blockersFile, 'utf-8')
    const data = JSON.parse(raw)
    return Array.isArray(data) ? data : []
  } catch {
    return []
  }
}

function parseThreadFile(raw: string, filename: string): ThreadMessage | null {
  // Normalize CRLF to LF for consistent parsing
  const normalized = raw.replace(/\r\n/g, '\n').replace(/\r/g, '\n')

  // Parse YAML frontmatter + body
  const fmMatch = normalized.match(/^---\n([\s\S]*?)\n---\n([\s\S]*)$/)
  if (!fmMatch) {
    return {
      index: 0,
      speaker: 'unknown',
      timestamp: '',
      replies_to: null,
      body: normalized,
      filename
    }
  }

  const fm = fmMatch[1]
  const body = fmMatch[2].trim()

  const indexMatch = fm.match(/index:\s*(\d+)/)
  const speakerMatch = fm.match(/speaker:\s*(\S+)/)
  const tsMatch = fm.match(/timestamp:\s*(.+)/)
  const replyMatch = fm.match(/replies_to:\s*(\S+)/)

  return {
    index: indexMatch ? parseInt(indexMatch[1]) : 0,
    speaker: speakerMatch ? speakerMatch[1] : 'unknown',
    timestamp: tsMatch ? tsMatch[1].trim() : '',
    replies_to: replyMatch && replyMatch[1] !== 'null' ? parseInt(replyMatch[1]) : null,
    body,
    filename
  }
}

// ---------------------------------------------------------------------------
// Run history: save and list completed sessions
// ---------------------------------------------------------------------------
export async function saveHistory(projectPath: string): Promise<RunResult> {
  const log = getLogger()
  try {
    await mkdir(HISTORY_DIR, { recursive: true })

    const state = await readState(projectPath)
    if (!state) return { ok: false, error: 'No state to save' }

    const thread = await readThread(projectPath)
    const blockers = await readBlockers(projectPath)
    const projectName = basename(projectPath)
    const id = `${projectName}-${Date.now()}`

    const entry: HistoryEntry = {
      id,
      projectName,
      projectPath,
      topic: state.topic,
      mode: state.mode || 'pair',
      traits: state.traits || [],
      completedAt: new Date().toISOString(),
      turns: state.turn,
      phase: state.phase,
    }

    const snapshot = { entry, state, thread, blockers }
    await writeFile(
      join(HISTORY_DIR, `${id}.json`),
      JSON.stringify(snapshot, null, 2),
      'utf-8'
    )

    log.info({ id, projectName }, 'saved session to history')
    return { ok: true }
  } catch (err) {
    logError('saveHistory failed', err)
    return { ok: false, error: (err as Error).message }
  }
}

export async function listHistory(): Promise<HistoryEntry[]> {
  try {
    await mkdir(HISTORY_DIR, { recursive: true })
    const files = (await readdir(HISTORY_DIR)).filter(f => f.endsWith('.json')).sort().reverse()
    const entries: HistoryEntry[] = []
    for (const file of files) {
      try {
        const raw = await readFile(join(HISTORY_DIR, file), 'utf-8')
        const snapshot = JSON.parse(raw)
        if (snapshot.entry) entries.push(snapshot.entry)
      } catch {
        // skip corrupt files
      }
    }
    return entries
  } catch {
    return []
  }
}

export async function getHistorySession(id: string): Promise<SessionInfo | null> {
  try {
    const raw = await readFile(join(HISTORY_DIR, `${id}.json`), 'utf-8')
    const snapshot = JSON.parse(raw)
    return {
      state: snapshot.state,
      thread: snapshot.thread,
      blockers: snapshot.blockers || [],
    }
  } catch {
    return null
  }
}

// ---------------------------------------------------------------------------
// Python subprocess helper
// ---------------------------------------------------------------------------
function runPython(args: string[], timeoutSec?: number): Promise<{ exitCode: number; stdout: string; stderr: string }> {
  return new Promise((resolve, reject) => {
    const log = getLogger()
    const proc = spawn(python(), args, {
      cwd: PROJECTS_DIR,
      env: { ...process.env },
      stdio: ['ignore', 'pipe', 'pipe'],
      windowsHide: true
    })

    let stdout = ''
    let stderr = ''
    let stderrBuf = ''

    proc.stdout.on('data', (data: Buffer) => {
      stdout += data.toString('utf-8')
    })
    proc.stderr.on('data', (data: Buffer) => {
      const chunk = data.toString('utf-8')
      stderr += chunk
      // Push lines to renderer as they arrive
      stderrBuf += chunk
      const lines = stderrBuf.split('\n')
      stderrBuf = lines.pop() ?? ''
      for (const line of lines) {
        if (line.trim()) pushLogLine(line)
      }
    })

    let timer: ReturnType<typeof setTimeout> | undefined
    if (timeoutSec) {
      timer = setTimeout(() => {
        proc.kill('SIGTERM')
        reject(new Error(`Python process timed out after ${timeoutSec}s`))
      }, timeoutSec * 1000)
    }

    proc.on('error', (err) => {
      if (timer) clearTimeout(timer)
      reject(err)
    })

    proc.on('close', (code) => {
      if (timer) clearTimeout(timer)
      // Flush remaining buffer
      if (stderrBuf.trim()) pushLogLine(stderrBuf)
      log.info({ args: args.slice(0, 2), exitCode: code }, 'python process exited')
      resolve({ exitCode: code ?? 1, stdout, stderr })
    })
  })
}

function pushLogLine(line: string): void {
  try {
    const { BrowserWindow } = require('electron')
    const win = BrowserWindow.getAllWindows()[0]
    if (win && !win.isDestroyed()) {
      win.webContents.send('bridge:logLine', line)
    }
  } catch {
    // ignore -- window may not exist yet
  }
}
