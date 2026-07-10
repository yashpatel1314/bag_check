import { useEffect, useState } from 'react'
import { api, type TestReport } from '../api'
import { fmtSeconds } from '../format'

interface Props {
  onOpenBag: (bagId: string) => void
  onError: (message: string) => void
}

export default function TestReports({ onOpenBag, onError }: Props) {
  const [reports, setReports] = useState<TestReport[] | null>(null)
  const [open, setOpen] = useState<string | null>(null)

  useEffect(() => {
    api
      .listReports()
      .then(setReports)
      .catch((e: Error) => onError(e.message))
  }, [onError])

  if (!reports) return <div className="spinner">loading…</div>
  if (reports.length === 0) {
    return (
      <div className="empty-note">
        No test reports yet. Run{' '}
        <code>ros2-test-runner spec.yaml --upload http://localhost:8000</code> to
        publish results here.
      </div>
    )
  }

  return (
    <>
      {reports.map((report) => {
        const failed = report.checks?.filter((c) => !c.ok).length ?? 0
        const expanded = open === report.id
        return (
          <div className="panel report-card" key={report.id}>
            <div
              className="panel-head"
              style={{ cursor: 'pointer' }}
              onClick={() => setOpen(expanded ? null : report.id)}
            >
              <span>
                {report.passed ? (
                  <span className="badge good">✓ PASS</span>
                ) : (
                  <span className="badge crit">✖ FAIL</span>
                )}{' '}
                {report.name}
              </span>
              <span style={{ fontWeight: 400, color: 'var(--muted)', fontSize: 12 }}>
                {report.checks?.length ?? 0} checks
                {failed > 0 ? `, ${failed} failed` : ''} ·{' '}
                {new Date(report.received_at).toLocaleString()}
              </span>
            </div>
            {expanded && (
              <div className="panel-body">
                <div className="filter-row">
                  {report.duration_s != null && (
                    <span className="badge">recording {fmtSeconds(report.duration_s)}</span>
                  )}
                  {report.message_count != null && (
                    <span className="badge">{report.message_count.toLocaleString()} msgs</span>
                  )}
                  {report.bag_id && (
                    <button onClick={() => onOpenBag(report.bag_id!)}>
                      open recorded bag ›
                    </button>
                  )}
                </div>
                {(report.checks ?? []).map((check, i) => (
                  <div className="check-line" key={i}>
                    <span className={check.ok ? 'ok' : 'fail'}>
                      {check.ok ? 'PASS' : 'FAIL'}
                    </span>
                    <code>{check.topic}</code>
                    <span>{check.check}</span>
                    <span style={{ color: 'var(--muted)' }}>{check.message}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )
      })}
    </>
  )
}
