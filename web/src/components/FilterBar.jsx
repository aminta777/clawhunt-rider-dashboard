import { Card, DatePicker, Select, Space } from 'antd'

const { RangePicker } = DatePicker

export const CHANNEL_OPTIONS = [
  { value: '', label: '全部渠道' },
  { value: '微信', label: '微信' },
  { value: '抖音', label: '抖音' },
  { value: '百度', label: '百度' },
  { value: '线下', label: '线下' },
  { value: '转介绍', label: '转介绍' },
]

export const CITY_OPTIONS = [
  { value: '', label: '全部城市' },
  { value: '成都', label: '成都' },
  { value: '重庆', label: '重庆' },
  { value: '武汉', label: '武汉' },
  { value: '西安', label: '西安' },
  { value: '郑州', label: '郑州' },
]

export const STATION_OPTIONS = [
  { value: '', label: '全部站点' },
  ...Array.from({ length: 12 }, (_, i) => {
    const id = `站点-${String(i + 1).padStart(2, '0')}`
    return { value: id, label: id }
  }),
]

export default function FilterBar({ filters, onChange }) {
  const set = (key, value) => onChange({ ...filters, [key]: value })
  return (
    <Card size="small" style={{ marginBottom: 16 }}>
      <Space wrap size="middle">
        <span>渠道</span>
        <Select
          style={{ width: 140 }}
          value={filters.channel}
          options={CHANNEL_OPTIONS}
          onChange={(v) => set('channel', v)}
        />
        <span>城市</span>
        <Select
          style={{ width: 140 }}
          value={filters.city}
          options={CITY_OPTIONS}
          onChange={(v) => set('city', v)}
        />
        <span>站点</span>
        <Select
          style={{ width: 140 }}
          value={filters.station_id}
          options={STATION_OPTIONS}
          onChange={(v) => set('station_id', v)}
        />
        <span>日期</span>
        <RangePicker
          value={filters.range}
          onChange={(range) => set('range', range)}
          allowClear={false}
          format="YYYY-MM-DD"
        />
      </Space>
    </Card>
  )
}
