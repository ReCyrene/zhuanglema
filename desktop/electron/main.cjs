const { app, BrowserWindow, ipcMain, shell } = require('electron')
const { spawn, spawnSync } = require('child_process')
const fs = require('fs')
const os = require('os')
const path = require('path')

const isDev = !app.isPackaged
let mainWindow = null
let currentChild = null
let currentLogTimer = null
let elevatedPidFile = null

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1280,
    height: 860,
    minWidth: 980,
    minHeight: 700,
    backgroundColor: '#d6e2ea',
    title: '装了吗',
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
    },
  })

  if (isDev) {
    mainWindow.loadURL('http://localhost:5173')
  } else {
    mainWindow.loadFile(path.join(__dirname, '../dist/index.html'))
  }
}

function sendLog(text) {
  if (mainWindow && !mainWindow.isDestroyed()) {
    mainWindow.webContents.send('install-log', text)
  }
}

function detectPlatform() {
  if (process.platform === 'win32') return 'windows'
  if (process.platform === 'darwin') return 'macos'
  return 'linux'
}

function wrapScript(script, platform) {
  if (platform === 'windows') {
    return [
      '$utf8 = New-Object System.Text.UTF8Encoding $false',
      '[Console]::InputEncoding = $utf8',
      '[Console]::OutputEncoding = $utf8',
      '$OutputEncoding = $utf8',
      'try { chcp 65001 | Out-Null } catch {}',
      script,
    ].join('\r\n')
  }
  return script
}

function writeWindowsScript(file, content) {
  // Windows PowerShell 5.1 默认按系统 ANSI 读脚本；无 BOM 的 UTF-8 会把中文读坏。
  fs.writeFileSync(file, `\uFEFF${content}`, 'utf8')
}

function psSingleQuote(value) {
  return `'${String(value).replace(/'/g, "''")}'`
}

function isWindowsAdmin() {
  const result = spawnSync(
    'powershell.exe',
    [
      '-NoProfile',
      '-Command',
      '[Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)',
    ],
    { encoding: 'utf8', windowsHide: true },
  )
  return String(result.stdout || '')
    .trim()
    .toLowerCase() === 'true'
}

function createLogDecoder(platform) {
  if (platform !== 'windows') {
    const decoder = new TextDecoder('utf-8')
    return {
      push(buf) {
        return decoder.decode(buf, { stream: true })
      },
      flush() {
        return decoder.decode()
      },
    }
  }

  let pending = Buffer.alloc(0)
  const gbk = new TextDecoder('gb18030')

  function decodeChunk(buf) {
    try {
      return new TextDecoder('utf-8', { fatal: true }).decode(buf)
    } catch {
      return gbk.decode(buf)
    }
  }

  function splitSafe(buf, flush) {
    if (flush || buf.length === 0) return { ready: buf, rest: Buffer.alloc(0) }
    let hold = 0
    const last = buf[buf.length - 1]
    if (last >= 0x81 && last <= 0xfe) hold = 1
    for (let i = 1; i <= Math.min(3, buf.length); i += 1) {
      const b = buf[buf.length - i]
      if ((b & 0xc0) === 0x80) continue
      if (b >= 0xc2 && b <= 0xf4) {
        const need = b >= 0xf0 ? 4 : b >= 0xe0 ? 3 : 2
        if (i < need) hold = Math.max(hold, i)
      }
      break
    }
    if (hold === 0) return { ready: buf, rest: Buffer.alloc(0) }
    return { ready: buf.subarray(0, buf.length - hold), rest: buf.subarray(buf.length - hold) }
  }

  return {
    push(buf) {
      pending = Buffer.concat([pending, buf])
      const { ready, rest } = splitSafe(pending, false)
      pending = rest
      return ready.length ? decodeChunk(ready) : ''
    },
    flush() {
      const text = pending.length ? decodeChunk(pending) : ''
      pending = Buffer.alloc(0)
      return text
    },
  }
}

function attachProcessLogs(child, platform) {
  const stdoutDecoder = createLogDecoder(platform)
  const stderrDecoder = createLogDecoder(platform)
  child.stdout.on('data', (buf) => {
    const text = stdoutDecoder.push(buf)
    if (text) sendLog(text)
  })
  child.stderr.on('data', (buf) => {
    const text = stderrDecoder.push(buf)
    if (text) sendLog(text)
  })
  child.on('close', () => {
    const tail = stdoutDecoder.flush() + stderrDecoder.flush()
    if (tail) sendLog(tail)
  })
}

function stopLogTail() {
  if (currentLogTimer) {
    clearInterval(currentLogTimer)
    currentLogTimer = null
  }
}

function tailUtf8Log(logFile, decoder) {
  let offset = 0
  const pump = () => {
    if (!fs.existsSync(logFile)) return
    const size = fs.statSync(logFile).size
    if (size <= offset) return
    const fd = fs.openSync(logFile, 'r')
    const buf = Buffer.alloc(size - offset)
    fs.readSync(fd, buf, 0, buf.length, offset)
    fs.closeSync(fd)
    offset = size
    const text = decoder.push(buf)
    if (text) sendLog(text)
  }
  currentLogTimer = setInterval(pump, 200)
  return () => {
    pump()
    const tail = decoder.flush()
    if (tail) sendLog(tail)
    stopLogTail()
  }
}

function writeWindowsRunner(runnerFile, scriptFile, logFile, codeFile, pidFile) {
  const runner = `
$ErrorActionPreference = 'Continue'
$utf8 = New-Object System.Text.UTF8Encoding $false
$log = ${psSingleQuote(logFile)}
$codeFile = ${psSingleQuote(codeFile)}
$pidFile = ${psSingleQuote(pidFile)}
$script = ${psSingleQuote(scriptFile)}
[System.IO.File]::WriteAllText($pidFile, [string]$PID, $utf8)
[System.IO.File]::WriteAllText($log, '', $utf8)

$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = 'powershell.exe'
$psi.Arguments = '-NoProfile -ExecutionPolicy Bypass -File "' + $script + '"'
$psi.UseShellExecute = $false
$psi.RedirectStandardOutput = $true
$psi.RedirectStandardError = $true
$psi.CreateNoWindow = $true
$psi.StandardOutputEncoding = $utf8
$psi.StandardErrorEncoding = $utf8

$proc = New-Object System.Diagnostics.Process
$proc.StartInfo = $psi
try {
  [void]$proc.Start()
} catch {
  [System.IO.File]::AppendAllText($log, ('启动安装进程失败：' + $_.Exception.Message + [Environment]::NewLine), $utf8)
  [System.IO.File]::WriteAllText($codeFile, '1', $utf8)
  exit 1
}
$stderrTask = $proc.StandardError.ReadToEndAsync()

while ($null -ne ($line = $proc.StandardOutput.ReadLine())) {
  [System.IO.File]::AppendAllText($log, $line + [Environment]::NewLine, $utf8)
}
$errText = $stderrTask.Result
if ($errText) { [System.IO.File]::AppendAllText($log, $errText, $utf8) }
$proc.WaitForExit()
$code = $proc.ExitCode
[System.IO.File]::WriteAllText($codeFile, [string]$code, $utf8)
exit $code
`
  writeWindowsScript(runnerFile, runner.trim() + '\r\n')
}

function readExitCode(codeFile, fallback) {
  try {
    const raw = fs.readFileSync(codeFile, 'utf8').trim()
    const code = Number.parseInt(raw, 10)
    if (Number.isFinite(code)) return code
  } catch {}
  return fallback === 0 ? 1 : fallback
}

function finishInstall(platform, code, resolve) {
  currentChild = null
  elevatedPidFile = null
  stopLogTail()
  sendLog(`\n进程结束，退出码 ${code}\n`)
  if (code !== 0 && platform === 'windows') {
    sendLog('如果刚才取消了管理员授权，请重新点一键安装，并在 Windows 提示里选择“是”。\n')
  }
  if (code !== 0 && platform !== 'windows') {
    sendLog('如果提示权限不够，请在终端用 sudo 执行脚本，或给当前用户安装权限。\n')
  }
  resolve({ ok: code === 0, code })
}

function runWindowsInstall(scriptFile) {
  const temp = os.tmpdir()
  const runnerFile = path.join(temp, 'zhuanglema-install-runner.ps1')
  const logFile = path.join(temp, 'zhuanglema-install.log')
  const codeFile = path.join(temp, 'zhuanglema-install.exit')
  const pidFile = path.join(temp, 'zhuanglema-install.pid')
  writeWindowsRunner(runnerFile, scriptFile, logFile, codeFile, pidFile)
  fs.writeFileSync(logFile, '', 'utf8')
  try {
    fs.unlinkSync(codeFile)
  } catch {}
  try {
    fs.unlinkSync(pidFile)
  } catch {}

  const decoder = createLogDecoder('windows')
  const stopTail = tailUtf8Log(logFile, decoder)
  elevatedPidFile = pidFile

  return new Promise((resolve) => {
    const admin = isWindowsAdmin()
    if (!admin) {
      sendLog('安装需要管理员权限，请在弹出的 Windows 提示里点“是”。\n')
    }

    const child = admin
      ? spawn(
          'powershell.exe',
          ['-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', runnerFile],
          { windowsHide: true },
        )
      : spawn(
          'powershell.exe',
          [
            '-NoProfile',
            '-ExecutionPolicy',
            'Bypass',
            '-Command',
            `try { $p = Start-Process -FilePath powershell.exe -Verb RunAs -WindowStyle Hidden -PassThru -Wait -ArgumentList '-NoProfile -ExecutionPolicy Bypass -File "${runnerFile.replace(/"/g, '')}"'; if ($null -eq $p) { exit 1223 }; exit $p.ExitCode } catch { Write-Output $_.Exception.Message; exit 1223 }`,
          ],
          { windowsHide: true },
        )

    currentChild = child
    attachProcessLogs(child, 'windows')

    child.on('error', (err) => {
      stopTail()
      currentChild = null
      sendLog(`启动失败：${err.message}\n`)
      resolve({ ok: false, code: -1, error: err.message })
    })
    child.on('close', (code) => {
      stopTail()
      const finalCode = readExitCode(codeFile, code == null ? -1 : code)
      if (finalCode === 1223) {
        sendLog('已取消管理员授权，安装没有开始。\n')
      }
      finishInstall('windows', finalCode, resolve)
    })
  })
}

ipcMain.handle('get-platform', () => detectPlatform())

ipcMain.handle('open-external', async (_event, url) => {
  if (typeof url === 'string' && /^https?:\/\//.test(url)) {
    await shell.openExternal(url)
    return true
  }
  return false
})

ipcMain.handle('run-install', async (_event, payload) => {
  const script = String(payload?.script || '').trim()
  const platform = payload?.platform === 'macos' || payload?.platform === 'linux' ? payload.platform : detectPlatform()
  if (!script) {
    return { ok: false, code: -1, error: '没有可执行的安装脚本' }
  }
  if (currentChild) {
    return { ok: false, code: -1, error: '已有安装任务在跑，先等它结束' }
  }

  const ext = platform === 'windows' ? 'ps1' : 'sh'
  const file = path.join(os.tmpdir(), `zhuanglema-install.${ext}`)
  if (platform === 'windows') {
    writeWindowsScript(file, wrapScript(script, platform))
    sendLog(`开始执行安装脚本：${file}\n`)
    return await runWindowsInstall(file)
  }

  fs.writeFileSync(file, wrapScript(script, platform), 'utf8')
  const child = spawn('bash', [file], { env: process.env })
  currentChild = child
  sendLog(`开始执行安装脚本：${file}\n`)
  attachProcessLogs(child, platform)

  return await new Promise((resolve) => {
    child.on('error', (err) => {
      currentChild = null
      sendLog(`启动失败：${err.message}\n`)
      resolve({ ok: false, code: -1, error: err.message })
    })
    child.on('close', (code) => {
      finishInstall(platform, code == null ? -1 : code, resolve)
    })
  })
})

ipcMain.handle('cancel-install', () => {
  stopLogTail()
  if (elevatedPidFile && fs.existsSync(elevatedPidFile)) {
    const pid = fs.readFileSync(elevatedPidFile, 'utf8').trim()
    if (pid) {
      spawnSync('taskkill', ['/PID', pid, '/T', '/F'], { windowsHide: true })
    }
  }
  if (currentChild) {
    currentChild.kill()
    currentChild = null
    sendLog('已请求停止安装进程。\n')
    return true
  }
  return false
})

app.whenReady().then(() => {
  createWindow()
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow()
  })
})

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit()
})
