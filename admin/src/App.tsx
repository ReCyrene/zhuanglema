import { useEffect, useState } from 'react'
import {
  deletePlan,
  fetchFeedback,
  fetchPlans,
  fetchStats,
  login,
  processFeedback,
  regeneratePlan,
  updatePlan,
  type FeedbackItem,
  type PlanItem,
  type StatItem,
} from './api'

type Tab = 'plans' | 'feedback' | 'stats'

export default function App() {
  const [token, setToken] = useState(localStorage.getItem('zlm-admin-token') || '')
  const [password, setPassword] = useState('')
  const [tab, setTab] = useState<Tab>('plans')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('')
  const [plans, setPlans] = useState<PlanItem[]>([])
  const [feedback, setFeedback] = useState<FeedbackItem[]>([])
  const [stats, setStats] = useState<StatItem[]>([])
  const [summary, setSummary] = useState({ plans: 0, feedback: 0, software: 0, selections: 0 })
  const [editing, setEditing] = useState<PlanItem | null>(null)
  const [draft, setDraft] = useState('')

  async function loadAll() {
    setError('')
    try {
      const [p, f, s] = await Promise.all([fetchPlans(), fetchFeedback(), fetchStats()])
      setPlans(p.items)
      setFeedback(f.items)
      setStats(s.items)
      setSummary(s.summary)
    } catch (err) {
      const message = err instanceof Error ? err.message : '加载失败'
      setError(message)
      if (message.includes('未登录') || message.includes('过期')) {
        localStorage.removeItem('zlm-admin-token')
        setToken('')
      }
    }
  }

  useEffect(() => {
    if (token) loadAll()
  }, [token])

  async function onLogin() {
    setError('')
    try {
      const data = await login(password)
      localStorage.setItem('zlm-admin-token', data.token)
      setToken(data.token)
    } catch (err) {
      setError(err instanceof Error ? err.message : '登录失败')
    }
  }

  async function savePlan() {
    if (!editing) return
    setBusy('保存中...')
    try {
      await updatePlan(editing.id, draft)
      setEditing(null)
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : '保存失败')
    } finally {
      setBusy('')
    }
  }

  if (!token) {
    return (
      <div className="wrap">
        <header className="lid">
          <h1>装了吗仓库</h1>
          <p>管理员通道。先报暗号，再翻方案。</p>
        </header>
        <section className="panel" style={{ maxWidth: 420 }}>
          <label>
            管理密码
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && onLogin()}
            />
          </label>
          <div style={{ marginTop: 12 }}>
            <button className="act" type="button" onClick={onLogin}>
              进入仓库
            </button>
          </div>
          {error && <div className="error">{error}</div>}
        </section>
      </div>
    )
  }

  return (
    <div className="wrap">
      <header className="lid">
        <h1>装了吗仓库</h1>
        <p>方案、反馈、选择次数，都在这本账上。</p>
      </header>

      <div className="tabs">
        <button className={tab === 'plans' ? 'active' : ''} type="button" onClick={() => setTab('plans')}>
          安装方案
        </button>
        <button className={tab === 'feedback' ? 'active' : ''} type="button" onClick={() => setTab('feedback')}>
          用户反馈
        </button>
        <button className={tab === 'stats' ? 'active' : ''} type="button" onClick={() => setTab('stats')}>
          选择统计
        </button>
        <button type="button" onClick={loadAll}>
          刷新
        </button>
      </div>

      {error && <div className="error">{error}</div>}
      {busy && <p>{busy}</p>}

      {tab === 'plans' && (
        <section className="panel">
          {editing ? (
            <>
              <h2>
                编辑 {editing.software_name} {editing.version} · {editing.platform}
              </h2>
              <textarea className="editor" value={draft} onChange={(e) => setDraft(e.target.value)} />
              <div className="row-actions" style={{ marginTop: 10 }}>
                <button className="act" type="button" onClick={savePlan}>
                  保存 Markdown
                </button>
                <button className="act ghost" type="button" onClick={() => setEditing(null)}>
                  取消
                </button>
              </div>
            </>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>软件</th>
                  <th>版本</th>
                  <th>平台</th>
                  <th>更新时间</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {plans.map((item) => (
                  <tr key={item.id}>
                    <td>
                      {item.emoji} {item.software_name}
                    </td>
                    <td>{item.version}</td>
                    <td>{item.platform}</td>
                    <td>{item.updated_at}</td>
                    <td>
                      <div className="row-actions">
                        <button
                          className="act ghost"
                          type="button"
                          onClick={() => {
                            setEditing(item)
                            setDraft(item.markdown)
                          }}
                        >
                          编辑
                        </button>
                        <button
                          className="act"
                          type="button"
                          onClick={async () => {
                            setBusy('AI 重新生成中...')
                            try {
                              await regeneratePlan(item.id)
                              await loadAll()
                            } catch (err) {
                              setError(err instanceof Error ? err.message : '重新生成失败')
                            } finally {
                              setBusy('')
                            }
                          }}
                        >
                          AI 重写
                        </button>
                        <button
                          className="act danger"
                          type="button"
                          onClick={async () => {
                            await deletePlan(item.id)
                            await loadAll()
                          }}
                        >
                          删除
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                {plans.length === 0 && (
                  <tr>
                    <td colSpan={5}>还没有方案。等用户在桌面端生成一份。</td>
                  </tr>
                )}
              </tbody>
            </table>
          )}
        </section>
      )}

      {tab === 'feedback' && (
        <section className="panel">
          <table>
            <thead>
              <tr>
                <th>软件</th>
                <th>评价</th>
                <th>内容</th>
                <th>状态</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              {feedback.map((item) => (
                <tr key={item.id}>
                  <td>
                    {item.software_name} {item.version} · {item.platform}
                  </td>
                  <td>{item.rating === 'valid' ? '有效' : '无效'}</td>
                  <td>{item.comment || '（无文字）'}</td>
                  <td>{item.processed ? '已处理' : '待处理'}</td>
                  <td>
                    {!item.processed && (
                      <button
                        className="act"
                        type="button"
                        onClick={async () => {
                          await processFeedback(item.id, true)
                          await loadAll()
                        }}
                      >
                        标为已处理
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {feedback.length === 0 && (
                <tr>
                  <td colSpan={5}>暂时没人吐槽，也没人点赞。</td>
                </tr>
              )}
            </tbody>
          </table>
        </section>
      )}

      {tab === 'stats' && (
        <section className="panel">
          <div className="summary">
            <div>
              软件
              <strong>{summary.software}</strong>
            </div>
            <div>
              方案
              <strong>{summary.plans}</strong>
            </div>
            <div>
              反馈
              <strong>{summary.feedback}</strong>
            </div>
            <div>
              选择次数
              <strong>{summary.selections}</strong>
            </div>
          </div>
          <table>
            <thead>
              <tr>
                <th>软件</th>
                <th>版本</th>
                <th>平台</th>
                <th>次数</th>
              </tr>
            </thead>
            <tbody>
              {stats.map((item) => (
                <tr key={`${item.software_name}-${item.version}-${item.platform}`}>
                  <td>{item.software_name}</td>
                  <td>{item.version}</td>
                  <td>{item.platform}</td>
                  <td>{item.count}</td>
                </tr>
              ))}
              {stats.length === 0 && (
                <tr>
                  <td colSpan={4}>还没有人点过生成方案。</td>
                </tr>
              )}
            </tbody>
          </table>
        </section>
      )}
    </div>
  )
}
