import { Card, Table } from 'antd'

const pct = (v) => (v === null || v === undefined ? '—' : `${(v * 100).toFixed(1)}%`)

const columns = [
  { title: '渠道', dataIndex: 'channel', key: 'channel' },
  { title: '进线', dataIndex: 'inbound', key: 'inbound', render: (v) => (v ?? '—').toLocaleString?.('zh-CN') ?? v },
  { title: '报名完整率', dataIndex: 'signup_completion_rate', key: 'signup_completion_rate', render: pct },
  { title: '预约率', dataIndex: 'booking_rate', key: 'booking_rate', render: pct },
  { title: '到面率', dataIndex: 'interview_rate', key: 'interview_rate', render: pct },
  { title: '入职', dataIndex: 'hires', key: 'hires', render: (v) => (v ?? '—').toLocaleString?.('zh-CN') ?? v },
  { title: '转人工率', dataIndex: 'handoff_rate', key: 'handoff_rate', render: pct },
]

export default function ChannelTable({ data }) {
  const rows = (data && data.channels) || []
  return (
    <Card title="渠道对比" size="small" style={{ marginBottom: 16 }}>
      <Table
        columns={columns}
        dataSource={rows.map((r, i) => ({ ...r, key: r.channel || i }))}
        pagination={false}
        size="middle"
        locale={{ emptyText: '暂无数据' }}
      />
    </Card>
  )
}
