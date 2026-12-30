import { LoaderCircle, Stamp, Wrench } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import {
  detectBrowserPlatform,
  fetchPresets,
  fetchVersions,
  generatePlan,
  resolveSoftware,
  sendFeedback,
  type Plan,
  type Platform,
  type Software,
} from './api'
import { MarkdownView } from './components/MarkdownView'
import { Button } from './components/ui/button'

function formatVersionSource(source: string) {
  if (!source) return '未知'
  if (source === 'search') return '联网搜索'
  if (source === 'ai') return 'AI 推断'
  if (source === 'fallback') return '兜底'
  return `官方源 · ${source}`
}

const PLATFORMS: { id: Platform; label: string }[] = [
  { id: 'windows', label: 'Windows' },
  { id: 'macos', label: 'macOS' },
  { id: 'linux', label: 'Linux' },
]

export default function App() {
  const [platform, setPlatform] = useState<Platform>('windows')
  const [query, setQuery] = useState('我想装 MySQL')
  const [presets, setPresets] = useState<Software[]>([])
  const [software, setSoftware] = useState<Software | null>(null)
  const [versions, setVersions] = useState<string[]>([])
  const [version, setVersion] = useState('')
  const [versionSource, setVersionSource] = useState('')
  const [plan, setPlan] = useState<Plan | null>(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [toast, setToast] = useState('')
  const [logs, setLogs] = useState('')
  const [installing, setInstalling] = useState(false)
  const [comment, setComment] = useState('')
  const [rated, setRated] = useState('')

  useEffect(() => {
    let ignore = false
    async function boot() {
      try {
        const detected = window.zhuanglema
          ? await window.zhuanglema.getPlatform()
          : detectBrowserPlatform()
        if (!ignore) setPlatform(detected)
        const data = await fetchPresets()
        if (!ignore) setPresets(data.items)
      } catch (err) {
        if (!ignore) setError(err instanceof Error ? err.message : '服务端没连上，先把 FastAPI 跑起来')
      }
    }
    boot()
    return () => {
      ignore = true
    }
  }, [])

  useEffect(() => {
    if (!window.zhuanglema) return
    return window.zhuanglema.onInstallLog((text) => {
      setLogs((prev) => prev + text)
    })
  }, [])

  const canInstall = useMemo(() => {
    if (!plan) return false
    if (plan.install_mode === 'official' && !plan.script) return false
    return Boolean(plan.script)
  }, [plan])

  async function lookup(text = query) {
    setError('')
    setToast('')
    setPlan(null)
    setRated('')
    setBusy('正在认软件、翻版本...')
    try {
      const data = await resolveSoftware(text, platform)
      setSoftware(data.software)
      setVersions(data.versions)
      setVersion(data.default_version)
      setVersionSource(data.version_source)
      setQuery(text)
    } catch (err) {
      setError(err instanceof Error ? err.message : '查找失败')
    } finally {
      setBusy('')
    }
  }

  async function changePlatform(next: Platform) {
    setPlatform(next)
    if (!software) return
    setBusy('换平台，重新翻版本...')
    try {
      const data = await fetchVersions(software.id, next)
      setVersions(data.versions)
      setVersion(data.default_version)
      setVersionSource(data.version_source)
      setPlan(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : '版本获取失败')
    } finally {
      setBusy('')
    }
  }

  async function makePlan(force = false) {
    if (!software || !version) return
    setError('')
    setBusy(force ? 'AI 正在重写安装方案...' : 'AI 正在写安装方案...')
    try {
      const data = await generatePlan(software.id, version, platform, force)
      setPlan(data)
      setToast(data.from_cache ? '这份方案仓库里有，直接拿出来了。' : '新鲜出炉的安装方案。')
    } catch (err) {
      setError(err instanceof Error ? err.message : '生成方案失败')
    } finally {
      setBusy('')
    }
  }

  async function copyScript() {
    if (!plan?.script) return
    try {
      await navigator.clipboard.writeText(plan.script)
      setToast('脚本已复制，去终端里粘贴就能跑。')
    } catch {
      setError('复制失败，请先点一下窗口再试，或直接选中代码块复制。')
    }
  }

  async function oneClickInstall() {
    if (!plan?.script) return
    setLogs('')
    if (!window.zhuanglema) {
      setError('一键安装只能在桌面 APP 里用。现在可以先复制脚本。')
      return
    }
    setInstalling(true)
    try {
      const result = await window.zhuanglema.runInstall({ script: plan.script, platform })
      setToast(result.ok ? '装完了？看一眼验证命令。' : result.error || '安装没顺利结束，看看日志。')
    } catch (err) {
      setError(err instanceof Error ? err.message : '安装失败')
    } finally {
      setInstalling(false)
    }
  }

  async function openOfficial() {
    const url = plan?.official_url || software?.official_url
    if (!url) return
    if (window.zhuanglema) await window.zhuanglema.openExternal(url)
    else window.open(url, '_blank')
  }

  async function rate(rating: 'valid' | 'invalid') {
    if (!plan || !software) return
    try {
      await sendFeedback({
        plan_id: plan.id,
        software_name: software.name,
        version,
        platform,
        rating,
        comment,
      })
      setRated(rating)
      setToast(rating === 'valid' ? '收到，这方案算有效。' : '记下了，管理员会来返工。')
    } catch (err) {
      setError(err instanceof Error ? err.message : '反馈提交失败')
    }
  }

  return (
    <div className="workshop">
      <header className="lid">
        <div>
          <h1>装了吗</h1>
          <p className="slogan">今天你装了吗？环境没装好，代码都不好意思跑。</p>
        </div>
        <div className="lid-meta">
          <div>当前平台：{platform}</div>
          <div>服务端：127.0.0.1:8000</div>
        </div>
      </header>

      <div className="bench">
        <aside className="panel">
          <strong>想装啥，直接说</strong>
          <form
            className="search-box"
            style={{ marginTop: 10 }}
            onSubmit={(e) => {
              e.preventDefault()
              lookup()
            }}
          >
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="例如：我想装 MySQL"
            />
            <Button type="submit" disabled={Boolean(busy)}>
              找
            </Button>
          </form>
          <p className="hint">AI 会从一句话里提炼软件名，再给你版本列表。</p>

          <div className="platform-row">
            {PLATFORMS.map((item) => (
              <button
                key={item.id}
                type="button"
                className={`pill ${platform === item.id ? 'active' : ''}`}
                onClick={() => changePlatform(item.id)}
              >
                {item.label}
              </button>
            ))}
          </div>

          <p className="hint">常见软件，点一下就开工</p>
          <div className="chips">
            {presets.map((item) => (
              <button
                key={item.id}
                type="button"
                className={`chip ${software?.id === item.id ? 'active' : ''}`}
                onClick={() => lookup(item.name)}
              >
                {item.emoji} {item.name}
              </button>
            ))}
          </div>

          {software && (
            <div className="version-row">
              <label style={{ width: '100%' }}>
                版本（默认最新稳定版）
                <select value={version} onChange={(e) => setVersion(e.target.value)}>
                  {versions.map((item) => (
                    <option key={item} value={item}>
                      {item}
                    </option>
                  ))}
                </select>
              </label>
              <p className="hint">版本来源：{formatVersionSource(versionSource)}</p>
              <Button type="button" onClick={() => makePlan(false)} disabled={Boolean(busy)}>
                <Wrench size={16} />
                生成安装方案
              </Button>
            </div>
          )}
        </aside>

        <section className="panel">
          <div className="plan-head">
            <div>
              <h2 style={{ margin: 0 }}>安装方案</h2>
              {software && (
                <p className="hint">
                  {software.emoji} {software.name} {version} · {platform}
                </p>
              )}
            </div>
            {plan && (
              <div className="actions">
                <Button type="button" variant="outline" onClick={copyScript} disabled={!plan.script}>
                  复制脚本
                </Button>
                <Button type="button" variant="stamp" onClick={oneClickInstall} disabled={!canInstall || installing}>
                  <Stamp size={16} />
                  {installing ? '正在安装...' : '一键安装'}
                </Button>
                {(plan.official_url || software?.official_url) && (
                  <Button type="button" variant="outline" onClick={openOfficial}>
                    打开官方下载页
                  </Button>
                )}
                <Button type="button" variant="ghost" onClick={() => makePlan(true)}>
                  重新生成
                </Button>
              </div>
            )}
          </div>

          {busy && (
            <p className="hint">
              <LoaderCircle size={16} className="inline" /> {busy}
            </p>
          )}
          {error && <div className="toast error">{error}</div>}
          {toast && <div className="toast">{toast}</div>}

          {!plan && !busy && (
            <div className="empty">
              <div>
                <p>左边选软件，右边出方案。</p>
                <p>官方安装包走下载页，命令行软件走脚本。</p>
              </div>
            </div>
          )}

          {plan && <MarkdownView content={plan.markdown} />}

          {plan && (
            <div style={{ marginTop: 16 }}>
              <strong>这方案靠谱吗？</strong>
              <div className="actions" style={{ marginTop: 8 }}>
                <Button type="button" variant="outline" onClick={() => rate('valid')}>
                  有效
                </Button>
                <Button type="button" variant="outline" onClick={() => rate('invalid')}>
                  无效
                </Button>
              </div>
              <textarea
                style={{ marginTop: 8, minHeight: 72 }}
                placeholder="想吐槽或补充一句也可以"
                value={comment}
                onChange={(e) => setComment(e.target.value)}
              />
              {rated && <div className="stamp-ok">{rated === 'valid' ? '装了！有效' : '没装上，已反馈'}</div>}
            </div>
          )}
        </section>
      </div>

      <section className="log-panel">
        <header>
          <span>安装日志</span>
          {installing && window.zhuanglema && (
            <button type="button" onClick={() => window.zhuanglema?.cancelInstall()}>
              停止
            </button>
          )}
        </header>
        <pre>{logs || '还没开工。点「一键安装」后，这里会直播脚本输出。'}</pre>
      </section>
    </div>
  )
}
