import { useCallback, useEffect, useState } from 'react'
import { Alert, Layout, Spin, Typography, message } from 'antd'
import dayjs from 'dayjs'
import FilterBar from './components/FilterBar'
import KpiCards from './components/KpiCards'
import FunnelChart from './components/FunnelChart'
import ChannelTable from './components/ChannelTable'
import ConcurrencyChart from './components/ConcurrencyChart'
import QaSummary from './components/QaSummary'
import { api, API_BASE_URL } from './api'

const { Header, Content } = Layout
const { Title, Text } = Typography

const defaultRange = () => [dayjs().subtract(6, 'day').startOf('day'), dayjs().endOf('day')]

function toQueryFilters(filters) {
  const [from, to] = filters.range || []
  return {
    channel: filters.channel || undefined,
    city: filters.city || undefined,
    station_id: filters.station_id || undefined,
    date_from: from ? from.format('YYYY-MM-DD') : undefined,
    date_to: to ? to.format('YYYY-MM-DD') : undefined,
  }
}

export default function App() {
  const [filters, setFilters] = useState({
    channel: '',
    city: '',
    station_id: '',
    range: defaultRange(),
  })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [overview, setOverview] = useState(null)
  const [funnel, setFunnel] = useState(null)
  const [channels, setChannels] = useState(null)
  const [concurrency, setConcurrency] = useState(null)
  const [qa, setQa] = useState(null)

  const load = useCallback(async (f) => {
    setLoading(true)
    setError(null)
    const q = toQueryFilters(f)
    try {
      const [ov, fu, ch, co, qaData] = await Promise.all([
        api.overview(q),
        api.funnel(q),
        api.channels(q),
        api.concurrency(q),
        api.qa(),
      ])
      setOverview(ov)
      setFunnel(fu)
      setChannels(ch)
      setConcurrency(co)
      setQa(qaData)
    } catch (e) {
      setError(e.message || '加载失败')
      message.error(e.message || '加载失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load(filters)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filters.channel, filters.city, filters.station_id, filters.range])

  return (
    <Layout style={{ minHeight: '100vh', background: '#f5f5f5' }}>
      <Header style={{ background: '#001529', padding: '0 24px', height: 'auto', lineHeight: 'normal' }}>
        <div style={{ padding: '16px 0' }}>
          <Title level={3} style={{ color: '#fff', margin: 0 }}>
            管理驾驶舱（任务 4/5 MVP）
          </Title>
          <Text style={{ color: 'rgba(255,255,255,0.65)' }}>
            骑手招募 AI 智能体运营指标 · 数据为按合同生成的模拟数据（synthetic / mocked），不含任何个人信息 · 后端：
            {API_BASE_URL}
          </Text>
        </div>
      </Header>
      <Content style={{ padding: 24, maxWidth: 1200, margin: '0 auto', width: '100%' }}>
        <FilterBar filters={filters} onChange={setFilters} />
        {error && (
          <Alert
            type="error"
            showIcon
            message="数据加载失败"
            description={error}
            style={{ marginBottom: 16 }}
          />
        )}
        <Spin spinning={loading} tip="加载中…" size="large">
          <KpiCards data={overview} />
          <FunnelChart data={funnel} />
          <ChannelTable data={channels} />
          <ConcurrencyChart data={concurrency} />
          <QaSummary data={qa} />
        </Spin>
      </Content>
    </Layout>
  )
}
