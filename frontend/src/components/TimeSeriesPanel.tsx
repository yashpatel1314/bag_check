import { useEffect, useState } from 'react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api, type Anomaly, type BagDetail, type TimeSeries } from '../api'
import { fmtNumber } from '../format'
import { CHART, MAX_SERIES, SEVERITY_COLORS } from '../theme'

export interface PlottedSeries {
  topic: string
  field: string
  color: string
}

interface Props {
  detail: BagDetail
  series: PlottedSeries[]
  onRemove: (series: PlottedSeries) => void
  onAdd: (topic: string, field: string) => void
  selectedTopic: string | null
  timeRange: [number, number] | null // ns since epoch
  onTimeRange: (range: [number, number] | null) => void
}

export default function TimeSeriesPanel({
  detail,
  series,
  onRemove,
  onAdd,
  selectedTopic,
  timeRange,
  onTimeRange,
}: Props) {
  const bagStart = detail.start_time ?? 0
  const bagEnd = detail.end_time ?? bagStart
  const fields = selectedTopic ? detail.topics[selectedTopic]?.fields ?? [] : []
  const [fieldChoice, setFieldChoice] = useState('')

  useEffect(() => {
    setFieldChoice(fields.length ? fields[0].path : '')
  }, [selectedTopic]) // eslint-disable-line react-hooks/exhaustive-deps

  const [startS, endS] = timeRange
    ? [(timeRange[0] - bagStart) / 1e9, (timeRange[1] - bagStart) / 1e9]
    : [null, null]

  return (
    <div className="panel">
      <div className="panel-head">
        <span>Time series</span>
        <span style={{ fontWeight: 400, color: 'var(--muted)', fontSize: 12 }}>
          {series.length}/{MAX_SERIES} plots
        </span>
      </div>
      <div className="panel-body">
        <div className="filter-row">
          <label>
            Field of <code>{selectedTopic ?? 'select a topic'}</code>:
          </label>
          <select
            value={fieldChoice}
            onChange={(e) => setFieldChoice(e.target.value)}
            disabled={!fields.length}
          >
            {fields.map((field) => (
              <option key={field.path} value={field.path}>
                {field.path}
              </option>
            ))}
          </select>
          <button
            className="primary"
            disabled={
              !selectedTopic ||
              !fieldChoice ||
              series.length >= MAX_SERIES ||
              series.some((s) => s.topic === selectedTopic && s.field === fieldChoice)
            }
            onClick={() => selectedTopic && onAdd(selectedTopic, fieldChoice)}
          >
            + plot
          </button>
          <span style={{ flex: 1 }} />
          <label>window [s]:</label>
          <input
            type="number"
            step="0.1"
            placeholder="start"
            value={startS === null ? '' : Number(startS.toFixed(3))}
            onChange={(e) => {
              const v = e.target.value === '' ? 0 : Number(e.target.value)
              onTimeRange([bagStart + v * 1e9, timeRange ? timeRange[1] : bagEnd])
            }}
          />
          <input
            type="number"
            step="0.1"
            placeholder="end"
            value={endS === null ? '' : Number(endS.toFixed(3))}
            onChange={(e) => {
              const v =
                e.target.value === '' ? (bagEnd - bagStart) / 1e9 : Number(e.target.value)
              onTimeRange([timeRange ? timeRange[0] : bagStart, bagStart + v * 1e9])
            }}
          />
          <button onClick={() => onTimeRange(null)} disabled={!timeRange}>
            reset
          </button>
        </div>

        {series.length === 0 ? (
          <div className="empty-note">
            Select a topic in the tree, pick a numeric field, and hit “+ plot”.
          </div>
        ) : (
          series.map((s) => (
            <SeriesChart
              key={`${s.topic}#${s.field}`}
              bagId={detail.id}
              series={s}
              bagStart={bagStart}
              bagEnd={bagEnd}
              timeRange={timeRange}
              anomalies={detail.anomalies.filter((a) => a.topic === s.topic)}
              onRemove={() => onRemove(s)}
            />
          ))
        )}
      </div>
    </div>
  )
}

function SeriesChart({
  bagId,
  series,
  bagStart,
  bagEnd,
  timeRange,
  anomalies,
  onRemove,
}: {
  bagId: string
  series: PlottedSeries
  bagStart: number
  bagEnd: number
  timeRange: [number, number] | null
  anomalies: Anomaly[]
  onRemove: () => void
}) {
  const [data, setData] = useState<TimeSeries | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    api
      .timeseries(bagId, series.topic, series.field, {
        start: timeRange?.[0],
        end: timeRange?.[1],
      })
      .then((ts) => {
        if (!cancelled) setData(ts)
      })
      .catch(() => {
        if (!cancelled) setData(null)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [bagId, series.topic, series.field, timeRange])

  const [lo, hi] = timeRange ?? [bagStart, bagEnd]
  const domain: [number, number] = [(lo - bagStart) / 1e9, (hi - bagStart) / 1e9]
  const points = (data?.t ?? []).map((t, i) => ({
    x: (t - bagStart) / 1e9,
    y: data!.v[i],
  }))
  const visible = anomalies.filter(
    (a) => a.start_time <= hi && (a.end_time ?? a.start_time) >= lo,
  )

  return (
    <div className="chart-block">
      <div className="chart-title">
        <span className="swatch" style={{ background: series.color }} />
        <code>
          {series.topic} · {series.field}
        </code>
        {data && (
          <span style={{ color: 'var(--muted)' }}>
            {data.total_samples.toLocaleString()} samples
            {data.t.length < data.total_samples ? ` (showing ${data.t.length})` : ''}
          </span>
        )}
        {loading && <span style={{ color: 'var(--muted)' }}>loading…</span>}
        <span style={{ flex: 1 }} />
        <button onClick={onRemove}>remove</button>
      </div>
      <ResponsiveContainer width="100%" height={190}>
        <LineChart data={points} margin={{ top: 8, right: 12, bottom: 4, left: 0 }}>
          <CartesianGrid stroke={CHART.grid} vertical={false} />
          <XAxis
            dataKey="x"
            type="number"
            domain={domain}
            tickFormatter={(v: number) => `${v.toFixed(1)}s`}
            stroke={CHART.axis}
            tick={{ fill: CHART.muted, fontSize: 11 }}
            allowDataOverflow
          />
          <YAxis
            width={64}
            stroke={CHART.axis}
            tick={{ fill: CHART.muted, fontSize: 11 }}
            tickFormatter={(v: number) => fmtNumber(v)}
            domain={['auto', 'auto']}
          />
          <Tooltip
            content={({ active, payload }) => {
              if (!active || !payload?.length) return null
              const p = payload[0].payload as { x: number; y: number | null }
              return (
                <div className="tooltip-box">
                  <div className="t">t = {p.x.toFixed(4)} s</div>
                  <div className="v">
                    {series.field} = {p.y === null ? 'NaN' : fmtNumber(p.y)}
                  </div>
                </div>
              )
            }}
          />
          {visible.map((a, i) =>
            a.end_time && a.end_time !== a.start_time ? (
              <ReferenceArea
                key={i}
                x1={Math.max((a.start_time - bagStart) / 1e9, domain[0])}
                x2={Math.min((a.end_time - bagStart) / 1e9, domain[1])}
                fill={SEVERITY_COLORS[a.severity]}
                fillOpacity={0.13}
                stroke={SEVERITY_COLORS[a.severity]}
                strokeOpacity={0.5}
                strokeDasharray="4 3"
              />
            ) : (
              <ReferenceLine
                key={i}
                x={(a.start_time - bagStart) / 1e9}
                stroke={SEVERITY_COLORS[a.severity]}
                strokeDasharray="4 3"
              />
            ),
          )}
          <Line
            dataKey="y"
            type="linear"
            stroke={series.color}
            strokeWidth={2}
            dot={false}
            activeDot={{ r: 4 }}
            isAnimationActive={false}
            connectNulls={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
