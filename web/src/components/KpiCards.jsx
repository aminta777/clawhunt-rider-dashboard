import { Card, Col, Row, Statistic } from 'antd'

const pct = (v) => (v === null || v === undefined ? '—' : `${(v * 100).toFixed(1)}%`)
const num = (v) => (v === null || v === undefined ? '—' : Number(v).toLocaleString('zh-CN'))
const ms = (v) => (v === null || v === undefined ? '—' : `${Number(v).toLocaleString('zh-CN')} ms`)

export default function KpiCards({ data }) {
  const d = data || {}
  const cards = [
    { title: '进线总量', value: num(d.total_inbound) },
    { title: 'AI 接待率', value: pct(d.ai_reception_rate) },
    { title: '报名完整率', value: pct(d.signup_completion_rate) },
    { title: 'AI 首响均值', value: ms(d.ai_first_response_mean_ms) },
    { title: 'AI 首响 P95', value: ms(d.ai_first_response_p95_ms) },
    { title: '预约到面率', value: pct(d.booking_to_interview_rate) },
    { title: '转人工率', value: pct(d.handoff_rate) },
    { title: '入职数', value: num(d.hires) },
  ]
  return (
    <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
      {cards.map((c) => (
        <Col key={c.title} xs={12} sm={12} md={6} lg={6}>
          <Card size="small">
            <Statistic title={c.title} value={c.value} />
          </Card>
        </Col>
      ))}
    </Row>
  )
}
