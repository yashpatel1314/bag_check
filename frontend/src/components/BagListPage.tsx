import { useRef, useState, type DragEvent } from 'react'
import { api, type BagSummary } from '../api'
import { fmtBytes, fmtSeconds } from '../format'

interface Props {
  bags: BagSummary[]
  onOpen: (id: string) => void
  onChanged: () => void
  onError: (message: string) => void
}

export default function BagListPage({ bags, onOpen, onChanged, onError }: Props) {
  const [uploading, setUploading] = useState(false)
  const [drag, setDrag] = useState(false)
  const fileInput = useRef<HTMLInputElement>(null)

  const upload = (file: File) => {
    setUploading(true)
    api
      .uploadBag(file)
      .then(() => onChanged())
      .catch((e: Error) => onError(`Upload failed: ${e.message}`))
      .finally(() => setUploading(false))
  }

  const onDrop = (e: DragEvent) => {
    e.preventDefault()
    setDrag(false)
    const file = e.dataTransfer.files[0]
    if (file) upload(file)
  }

  return (
    <>
      <div
        className={`dropzone ${drag ? 'drag' : ''}`}
        onDragOver={(e) => {
          e.preventDefault()
          setDrag(true)
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={onDrop}
      >
        {uploading ? (
          <div>Analyzing bag…</div>
        ) : (
          <>
            <div>
              Drop a rosbag2 recording here, or{' '}
              <button className="primary" onClick={() => fileInput.current?.click()}>
                choose a file
              </button>
            </div>
            <div className="hint">
              Accepts a <code>.zip</code> of the bag directory (sqlite3 or MCAP
              storage) or a bare <code>.db3</code> file.
            </div>
          </>
        )}
        <input
          ref={fileInput}
          type="file"
          accept=".zip,.db3,.sqlite3"
          hidden
          onChange={(e) => {
            const file = e.target.files?.[0]
            if (file) upload(file)
            e.target.value = ''
          }}
        />
      </div>

      {bags.length === 0 ? (
        <div className="empty-note">No bags yet — upload one to get started.</div>
      ) : (
        <table className="list">
          <thead>
            <tr>
              <th>Bag</th>
              <th>Uploaded</th>
              <th>Duration</th>
              <th>Topics</th>
              <th>Messages</th>
              <th>Size</th>
              <th>Anomalies</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {bags.map((bag) => (
              <tr key={bag.id} className="row" onClick={() => onOpen(bag.id)}>
                <td className="name">{bag.name}</td>
                <td>{new Date(bag.uploaded_at).toLocaleString()}</td>
                <td>{fmtSeconds(bag.duration_s)}</td>
                <td>{bag.topic_count}</td>
                <td>{bag.message_count.toLocaleString()}</td>
                <td>{fmtBytes(bag.total_bytes)}</td>
                <td>
                  {bag.anomaly_count > 0 ? (
                    <span className="badge warn">▲ {bag.anomaly_count}</span>
                  ) : (
                    <span className="badge good">✓ clean</span>
                  )}
                </td>
                <td>
                  <button
                    onClick={(e) => {
                      e.stopPropagation()
                      if (!window.confirm(`Delete bag "${bag.name}"?`)) return
                      api
                        .deleteBag(bag.id)
                        .then(onChanged)
                        .catch((err: Error) => onError(err.message))
                    }}
                  >
                    delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  )
}
