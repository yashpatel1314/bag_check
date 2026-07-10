import { useEffect, useState } from 'react'
import { api, type MessagePage } from '../api'
import { fmtBytes, fmtRel } from '../format'
import JsonTree from './JsonTree'

const PAGE_SIZE = 15

interface Props {
  bagId: string
  topic: string | null
  bagStart: number
  timeRange: [number, number] | null
}

export default function MessageInspector({ bagId, topic, bagStart, timeRange }: Props) {
  const [page, setPage] = useState<MessagePage | null>(null)
  const [offset, setOffset] = useState(0)
  const [open, setOpen] = useState<number | null>(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    setOffset(0)
  }, [topic, timeRange])

  useEffect(() => {
    if (!topic) {
      setPage(null)
      return
    }
    let cancelled = false
    setLoading(true)
    api
      .messages(bagId, topic, {
        offset,
        limit: PAGE_SIZE,
        start: timeRange?.[0],
        end: timeRange?.[1],
      })
      .then((p) => {
        if (!cancelled) {
          setPage(p)
          setOpen(null)
        }
      })
      .catch(() => {
        if (!cancelled) setPage(null)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [bagId, topic, offset, timeRange])

  return (
    <div className="panel">
      <div className="panel-head">
        <span>Messages {topic && <code>{topic}</code>}</span>
        <span style={{ display: 'flex', gap: 6 }}>
          <button disabled={offset === 0 || loading} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>
            ‹ prev
          </button>
          <button disabled={!page?.has_more || loading} onClick={() => setOffset(offset + PAGE_SIZE)}>
            next ›
          </button>
        </span>
      </div>
      <div className="panel-body" style={{ maxHeight: '52vh', overflow: 'auto' }}>
        {!topic ? (
          <div className="empty-note">Select a topic to inspect its messages.</div>
        ) : loading && !page ? (
          <div className="spinner">loading…</div>
        ) : !page || page.messages.length === 0 ? (
          <div className="empty-note">No messages in this window.</div>
        ) : (
          page.messages.map((message, i) => {
            const index = offset + i
            return (
              <div className="msg-row" key={index}>
                <div className="msg-head" onClick={() => setOpen(open === index ? null : index)}>
                  <span>#{index}</span>
                  <span>t = {fmtRel(message.t, bagStart)}</span>
                  <span>{fmtBytes(message.size)}</span>
                  <span>{open === index ? '▼' : '▶'}</span>
                </div>
                {open === index && (
                  <div className="mono" style={{ paddingTop: 6 }}>
                    <JsonTree value={message.data} depth={1} />
                  </div>
                )}
              </div>
            )
          })
        )}
      </div>
    </div>
  )
}
