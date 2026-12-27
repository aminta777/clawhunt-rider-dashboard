import { Card, Empty } from 'antd'

// Hand-rolled SVG line chart: active concurrency vs time, with a dashed
// horizontal capacity line. No chart library needed.
const W = 900
const H = 260
const PAD = { l: 48, r: 16, t: 16, b: 32 }

function fmtTime(s) {
  if (!s) return ''
  // bucket_start is ISO-ish; show HH:mm when it looks like a timestamp.
  const d = new Date(s)
  if (!Number.isNaN(d.getTime())) {
    return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
  }
  return String(s)
}

export default function ConcurrencyChart({ data }) {
  const buckets = (data && data.buckets) || []
  const capacity = (data && data.capacity) ?? 120
  const maxVal = Math.max(capacity, ...buckets.map((b) => b.active || 0), 1) * 1.1

  const x = (i) => PAD.l + (buckets.length <= 1 ? 0 : (i / (buckets.length - 1)) * (W - PAD.l - PAD.r))
  const y = (v) => PAD.t + (1 - v / maxVal) * (H - PAD.t - PAD.b)
  const points = buckets.map((b, i) => `${x(i)},${y(b.active || 0)}`).join(' ')
  const capY = y(capacity)

  // Y-axis ticks
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(maxVal * f))

  return (
    <Card title="并发曲线（在线会话数）" size="small" style={{ marginBottom: 16 }}>
      {buckets.length === 0 ? (
        <Empty description="暂无数据" />
      ) : (
        <>
          <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto', display: 'block' }}>
            {ticks.map((t) => (
              <g key={t}>
                <line x1={PAD.l} x2={W - PAD.r} y1={y(t)} y2={y(t)} stroke="#f0f0f0" />
                <text x={PAD.l - 8} y={y(t) + 4} textAnchor="end" fontSize={12} fill="#8c8c8c">
                  {t}
                </text>
              </g>
            ))}
            {/* capacity line */}
            <line x1={PAD.l} x2={W - PAD.r} y1={capY} y2={capY} stroke="#f5222d" strokeDasharray="6 4" strokeWidth={1.5} />
            <text x={W - PAD.r} y={capY - 6} textAnchor="end" fontSize={12} fill="#f5222d">
              容量 {capacity}
            </text>
            {/* active line */}
            <polyline points={points} fill="none" stroke="#1677ff" strokeWidth={2} />
            {buckets.map((b, i) => (
              <circle key={i} cx={x(i)} cy={y(b.active || 0)} r={3} fill="#1677ff" />
            ))}
            {/* x labels: first, middle, last */}
            {[0, Math.floor(buckets.length / 2), buckets.length - 1].filter((v, i, a) => a.indexOf(v) === i).map((i) => (
              <text key={i} x={x(i)} y={H - 8} textAnchor="middle" fontSize={12} fill="#8c8c8c">
                {fmtTime(buckets[i].bucket_start)}
              </text>
            ))}
          </svg>
          <div style={{ display: 'flex', gap: 24, marginTop: 8, color: '#595959', fontSize: 13 }}>
            <span><span style={{ color: '#1677ff' }}>━</span> 在线会话数</span>
            <span><span style={{ color: '#f5222d' }}>- -</span> 容量 {capacity}</span>
          </div>
        </>
      )}
    </Card>
  )
}
