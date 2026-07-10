import { useMemo, useState } from 'react'
import type { Anomaly } from '../api'
import { fmtRel } from '../format'
import { SEVERITY_COLORS, SEVERITY_ICONS } from '../theme'

interface Props {
  anomalies: Anomaly[]
  bagStart: number
  selectedTopic: string | null
  onZoom: (anomaly: Anomaly) => void
}

export default function AnomalyList({ anomalies, bagStart, selectedTopic, onZoom }: Props) {
  const [kind, setKind] = useState('')
  const [severity, setSeverity] = useState('')
  const [onlySelected, setOnlySelected] = useState(false)

  const kinds = useMemo(
    () => [...new Set(anomalies.map((a) => a.kind))].sort(),
    [anomalies],
  )

  const filtered = anomalies.filter(
    (a) =>
      (!kind || a.kind === kind) &&
      (!severity || a.severity === severity) &&
      (!onlySelected || a.topic === selectedTopic),
  )

  return (
    <div className="panel">
      <div className="panel-head">
        <span>Anomalies</span>
        <span style={{ fontWeight: 400, color: 'var(--muted)', fontSize: 12 }}>
          {filtered.length} of {anomalies.length}
        </span>
      </div>
      <div className="panel-body">
        <div className="filter-row">
          <select value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="">all kinds</option>
            {kinds.map((k) => (
              <option key={k} value={k}>
                {k}
              </option>
            ))}
          </select>
          <select value={severity} onChange={(e) => setSeverity(e.target.value)}>
            <option value="">all severities</option>
            <option value="error">error</option>
            <option value="warning">warning</option>
            <option value="info">info</option>
          </select>
          <label>
            <input
              type="checkbox"
              checked={onlySelected}
              onChange={(e) => setOnlySelected(e.target.checked)}
              disabled={!selectedTopic}
            />{' '}
            selected topic only
          </label>
        </div>
        {filtered.length === 0 ? (
          <div className="empty-note">No anomalies match the filters.</div>
        ) : (
          <div style={{ maxHeight: '46vh', overflow: 'auto' }}>
            {filtered.map((a, i) => (
              <div className="anomaly-item" key={i}>
                <span
                  className="icon"
                  style={{ color: SEVERITY_COLORS[a.severity] }}
                  title={a.severity}
                >
                  {SEVERITY_ICONS[a.severity]}
                </span>
                <span className="what">
                  <span className="kind">{a.kind}</span>
                  <code>{a.topic}</code>{' '}
                  <span className="desc">— {a.description}</span>
                </span>
                <span
                  className="when"
                  onClick={() => onZoom(a)}
                  title="zoom the time-series window to this anomaly"
                >
                  @ {fmtRel(a.start_time, bagStart)}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
