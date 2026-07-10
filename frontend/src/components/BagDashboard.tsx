import { useEffect, useMemo, useState } from 'react'
import { api, type Anomaly, type BagDetail } from '../api'
import { fmtBytes, fmtSeconds, fmtWallClock } from '../format'
import { MAX_SERIES, SERIES_COLORS } from '../theme'
import AnomalyList from './AnomalyList'
import MessageInspector from './MessageInspector'
import TimeSeriesPanel, { type PlottedSeries } from './TimeSeriesPanel'
import TopicTree from './TopicTree'

interface Props {
  bagId: string
  onBack: () => void
  onError: (message: string) => void
}

export default function BagDashboard({ bagId, onBack, onError }: Props) {
  const [detail, setDetail] = useState<BagDetail | null>(null)
  const [selectedTopic, setSelectedTopic] = useState<string | null>(null)
  const [series, setSeries] = useState<PlottedSeries[]>([])
  const [timeRange, setTimeRange] = useState<[number, number] | null>(null)

  useEffect(() => {
    api
      .getBag(bagId)
      .then(setDetail)
      .catch((e: Error) => {
        onError(e.message)
        onBack()
      })
  }, [bagId]) // eslint-disable-line react-hooks/exhaustive-deps

  const addSeries = (topic: string, field: string) => {
    setSeries((current) => {
      if (current.length >= MAX_SERIES) return current
      if (current.some((s) => s.topic === topic && s.field === field)) return current
      const used = new Set(current.map((s) => s.color))
      const color = SERIES_COLORS.find((c) => !used.has(c)) ?? SERIES_COLORS[0]
      return [...current, { topic, field, color }]
    })
  }

  const zoomToAnomaly = (anomaly: Anomaly) => {
    if (!detail?.start_time || !detail.end_time) return
    const span = anomaly.end_time
      ? anomaly.end_time - anomaly.start_time
      : 2_000_000_000
    const pad = Math.max(span, 1_000_000_000)
    setTimeRange([
      Math.max(detail.start_time, anomaly.start_time - pad),
      Math.min(detail.end_time, (anomaly.end_time ?? anomaly.start_time) + pad),
    ])
    setSelectedTopic(anomaly.topic)
    if (anomaly.field_path) addSeries(anomaly.topic, anomaly.field_path)
  }

  const plottedColors = useMemo(() => {
    const colors: Record<string, string> = {}
    for (const s of series) colors[s.topic] ??= s.color
    return colors
  }, [series])

  if (!detail) return <div className="spinner">loading analysis…</div>

  const errorCount = detail.anomalies.filter((a) => a.severity === 'error').length
  const warnCount = detail.anomalies.filter((a) => a.severity === 'warning').length

  return (
    <>
      <div className="bag-header">
        <button onClick={onBack}>‹ bags</button>
        <h1>{detail.name}</h1>
        <span style={{ color: 'var(--muted)', fontSize: 12.5 }}>
          {detail.start_time ? `recorded ${fmtWallClock(detail.start_time)}` : ''}
        </span>
      </div>

      <div className="stat-row">
        <div className="stat-tile">
          <div className="label">Duration</div>
          <div className="value">{fmtSeconds(detail.duration_s)}</div>
        </div>
        <div className="stat-tile">
          <div className="label">Topics</div>
          <div className="value">{Object.keys(detail.topics).length}</div>
        </div>
        <div className="stat-tile">
          <div className="label">Messages</div>
          <div className="value">{detail.message_count.toLocaleString()}</div>
        </div>
        <div className="stat-tile">
          <div className="label">Data</div>
          <div className="value">{fmtBytes(detail.total_bytes)}</div>
        </div>
        <div className="stat-tile">
          <div className="label">Anomalies</div>
          <div className="value">
            {detail.anomalies.length}{' '}
            {detail.anomalies.length > 0 && (
              <small>
                {errorCount} err · {warnCount} warn
              </small>
            )}
          </div>
        </div>
      </div>

      <div className="dashboard">
        <div className="panel">
          <div className="panel-head">Topics</div>
          <TopicTree
            topics={detail.topics}
            anomalies={detail.anomalies}
            selected={selectedTopic}
            onSelect={setSelectedTopic}
            plottedColors={plottedColors}
          />
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16, minWidth: 0 }}>
          <TimeSeriesPanel
            detail={detail}
            series={series}
            onAdd={addSeries}
            onRemove={(target) =>
              setSeries((current) => current.filter((s) => s !== target))
            }
            selectedTopic={selectedTopic}
            timeRange={timeRange}
            onTimeRange={setTimeRange}
          />
          <AnomalyList
            anomalies={detail.anomalies}
            bagStart={detail.start_time ?? 0}
            selectedTopic={selectedTopic}
            onZoom={zoomToAnomaly}
          />
          <MessageInspector
            bagId={bagId}
            topic={selectedTopic}
            bagStart={detail.start_time ?? 0}
            timeRange={timeRange}
          />
        </div>
      </div>
    </>
  )
}
