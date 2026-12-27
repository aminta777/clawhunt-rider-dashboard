import { Card, Empty, Progress } from 'antd'

const STAGE_LABELS = {
  inbound: '进线',
  signup_complete: '完成报名',
  booked: '预约',
  interviewed: '到面',
  hired: '入职',
}

const STAGE_COLORS = ['#1677ff', '#13c2c2', '#52c41a', '#faad14', '#f5222d']

export default function FunnelChart({ data }) {
  const stages = (data && data.stages) || []
  const max = Math.max(0, ...stages.map((s) => s.count || 0))
  return (
    <Card title="转化漏斗" size="small" style={{ marginBottom: 16 }}>
      {stages.length === 0 ? (
        <Empty description="暂无数据" />
      ) : (
        stages.map((s, i) => (
          <div key={s.stage} style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 12 }}>
            <div style={{ width: 80, textAlign: 'right', flexShrink: 0 }}>{STAGE_LABELS[s.stage] || s.stage}</div>
            <div style={{ flex: 1 }}>
              <Progress
                percent={max ? Math.round(((s.count || 0) / max) * 100) : 0}
                strokeColor={STAGE_COLORS[i % STAGE_COLORS.length]}
                showInfo={false}
              />
            </div>
            <div style={{ width: 190, flexShrink: 0, color: '#595959' }}>
              {(s.count ?? '—').toLocaleString?.('zh-CN') ?? s.count} 人
              {i > 0 && s.rate_from_prev !== null && s.rate_from_prev !== undefined
                ? ` · 上一步转化 ${(s.rate_from_prev * 100).toFixed(1)}%`
                : i > 0
                  ? ' · —'
                  : ''}
            </div>
          </div>
        ))
      )}
    </Card>
  )
}
