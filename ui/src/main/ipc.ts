import { ipcMain, shell } from 'electron'
import { getLogger, logError } from './logger'
import { listProjects, createProject, initBridge, runBridge, nudgeBridge, interject, getSession, endSession, launchProject, saveHistory, listHistory, getHistorySession } from './bridge-runner'
import type { CollaborationMode } from '@shared/types'

export function registerIpc(): void {
  const log = getLogger()

  ipcMain.handle('bridge:listProjects', async () => {
    try {
      return await listProjects()
    } catch (err) {
      logError('ipc bridge:listProjects failed', err)
      throw new Error((err as Error).message ?? 'failed to list projects')
    }
  })

  ipcMain.handle('bridge:createProject', async (_e, name: string) => {
    try {
      return await createProject(name)
    } catch (err) {
      logError('ipc bridge:createProject failed', err)
      throw new Error((err as Error).message ?? 'failed to create project')
    }
  })

  ipcMain.handle('bridge:init', async (_e, projectPath: string, topic: string, mode?: CollaborationMode, traits?: string[]) => {
    try {
      return await initBridge(projectPath, topic, mode, traits)
    } catch (err) {
      logError('ipc bridge:init failed', err)
      throw new Error((err as Error).message ?? 'failed to init bridge')
    }
  })

  ipcMain.handle('bridge:run', async (_e, projectPath: string) => {
    try {
      return await runBridge(projectPath)
    } catch (err) {
      logError('ipc bridge:run failed', err)
      throw new Error((err as Error).message ?? 'failed to run bridge')
    }
  })

  ipcMain.handle('bridge:nudge', async (_e, projectPath: string) => {
    try {
      return await nudgeBridge(projectPath)
    } catch (err) {
      logError('ipc bridge:nudge failed', err)
      throw new Error((err as Error).message ?? 'failed to nudge bridge')
    }
  })

  ipcMain.handle('bridge:interject', async (_e, projectPath: string, message: string) => {
    try {
      return await interject(projectPath, message)
    } catch (err) {
      logError('ipc bridge:interject failed', err)
      throw new Error((err as Error).message ?? 'failed to interject')
    }
  })

  ipcMain.handle('bridge:getSession', async (_e, projectPath: string) => {
    try {
      return await getSession(projectPath)
    } catch (err) {
      logError('ipc bridge:getSession failed', err)
      return null
    }
  })

  ipcMain.handle('bridge:endSession', async (_e, projectPath: string) => {
    try {
      return await endSession(projectPath)
    } catch (err) {
      logError('ipc bridge:endSession failed', err)
      throw new Error((err as Error).message ?? 'failed to end session')
    }
  })

  ipcMain.handle('bridge:openFolder', async (_e, projectPath: string) => {
    try {
      await shell.openPath(projectPath)
    } catch (err) {
      logError('ipc bridge:openFolder failed', err)
    }
  })

  ipcMain.handle('bridge:launchProject', async (_e, projectPath: string) => {
    try {
      return await launchProject(projectPath)
    } catch (err) {
      logError('ipc bridge:launchProject failed', err)
      return { ok: false, launched: '' }
    }
  })

  ipcMain.handle('bridge:saveHistory', async (_e, projectPath: string) => {
    try {
      return await saveHistory(projectPath)
    } catch (err) {
      logError('ipc bridge:saveHistory failed', err)
      return { ok: false, error: (err as Error).message }
    }
  })

  ipcMain.handle('bridge:listHistory', async () => {
    try {
      return await listHistory()
    } catch (err) {
      logError('ipc bridge:listHistory failed', err)
      return []
    }
  })

  ipcMain.handle('bridge:getHistorySession', async (_e, id: string) => {
    try {
      return await getHistorySession(id)
    } catch (err) {
      logError('ipc bridge:getHistorySession failed', err)
      return null
    }
  })

  ipcMain.on('log:error', (_e, msg: string, meta?: Record<string, unknown>) => {
    log.error({ ...(meta ?? {}), source: 'renderer' }, msg)
  })
  ipcMain.on('log:info', (_e, msg: string, meta?: Record<string, unknown>) => {
    log.info({ ...(meta ?? {}), source: 'renderer' }, msg)
  })

  log.info('ipc: handlers registered')
}
