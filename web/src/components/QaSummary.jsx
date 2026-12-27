import { Card, Col, Empty, List, Row, Statistic } from 'antd'

const pct = (v) => (v === null || v === undefined ? '—' : `${(v * 100).toFixed(1)}%`)

export default function QaSummary({ data }) {
  const d = data || {}
  const gaps = d.top_gaps || []
  return (
    <Card title="质检抽检" size="small" style={{ marginBottom: 16 }}>
      <Row gutter={[16, 16]}>
        <Col xs={8} sm={8} md={6}>
          <Statistic title="抽检数" value={d.sampled ?? '—'} />
        </Col>
        <Col xs={8} sm={8} md={6}>
          <Statistic title="违规数" value={d.violations ?? '—'} />
        </Col>
        <Col xs={8} sm={8} md={6}>
          <Statistic title="违规率" value={pct(d.violation_rate)} />
        </Col>
        <Col xs={24} sm={24} md={6}>
          <div style={{ color: 'rgba(0,0,0,0.45)', fontSize: 14, marginBottom: 4 }}>知识缺口 TOP</div>
          {gaps.length === 0 ? (
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无缺口" />
          ) : (
            <List
              size="small"
              dataSource={gaps}
              renderItem={(g) => (
                <List.Item>
                  <span>{g.topic}</span>
                  <span style={{ color: '#595959' }}>{g.count} 次</span>
                </List.Item>
              )}
            />
          )}
        </Col>
      </Row>
    </Card>
  )
}
