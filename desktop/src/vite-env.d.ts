/// <reference types="vite/client" />

type InstallResult = {
  ok: boolean
  code: number
  error?: string
}

interface ZhuanglemaBridge {
  getPlatform: () => Promise<'windows' | 'macos' | 'linux'>
  openExternal: (url: string) => Promise<boolean>
  runInstall: (payload: { script: string; platform: string }) => Promise<InstallResult>
  cancelInstall: () => Promise<boolean>
  onInstallLog: (callback: (text: string) => void) => () => void
}

interface Window {
  zhuanglema?: ZhuanglemaBridge
}
