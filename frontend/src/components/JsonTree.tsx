import { useState } from 'react'
import { fmtNumber } from '../format'

/** Collapsible JSON viewer for deserialized messages. */
export default function JsonTree({ value, depth = 0 }: { value: unknown; depth?: number }) {
  if (value === null || value === undefined) return <span className="special">null</span>
  if (typeof value === 'boolean') return <span className="num">{String(value)}</span>
  if (typeof value === 'number') return <span className="num">{fmtNumber(value)}</span>
  if (typeof value === 'string') return <span className="str">"{value}"</span>

  if (Array.isArray(value)) {
    return (
      <Collapsible
        depth={depth}
        summary={`[ ${value.length} item${value.length === 1 ? '' : 's'} ]`}
      >
        {value.map((item, i) => (
          <div key={i}>
            <span className="key">{i}</span>
            <span className="punct">: </span>
            <JsonTree value={item} depth={depth + 1} />
          </div>
        ))}
      </Collapsible>
    )
  }

  const obj = value as Record<string, unknown>
  // Backend markers for truncated payloads.
  if (obj.__array__ === true) {
    return (
      <span className="special">
        [{String(obj.length)} elements, first {(obj.head as unknown[])?.length}:{' '}
        {JSON.stringify(obj.head)}]
      </span>
    )
  }
  if (typeof obj.__bytes__ === 'number') {
    return <span className="special">&lt;{obj.__bytes__} bytes&gt;</span>
  }

  const entries = Object.entries(obj)
  return (
    <Collapsible depth={depth} summary={`{ ${entries.length} field${entries.length === 1 ? '' : 's'} }`}>
      {entries.map(([key, val]) => (
        <div key={key}>
          <span className="key">{key}</span>
          <span className="punct">: </span>
          <JsonTree value={val} depth={depth + 1} />
        </div>
      ))}
    </Collapsible>
  )
}

function Collapsible({
  depth,
  summary,
  children,
}: {
  depth: number
  summary: string
  children: React.ReactNode
}) {
  const [open, setOpen] = useState(depth < 2)
  return (
    <span>
      <button className="json-toggle" onClick={() => setOpen(!open)} aria-label="toggle">
        {open ? '▼' : '▶'}
      </button>
      {open ? <div className="json-tree mono">{children}</div> : <span className="special">{summary}</span>}
    </span>
  )
}
