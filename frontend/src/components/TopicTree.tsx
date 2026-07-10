import { useMemo, useState } from 'react'
import type { Anomaly, TopicAnalysis } from '../api'
import { fmtHz } from '../format'

interface Props {
  topics: Record<string, TopicAnalysis>
  anomalies: Anomaly[]
  selected: string | null
  onSelect: (topic: string) => void
  /** topic -> series color when currently plotted */
  plottedColors: Record<string, string>
}

interface TreeNode {
  label: string
  topic: string | null // full topic name when this node is an actual topic
  children: TreeNode[]
}

function buildTree(topicNames: string[]): TreeNode[] {
  const root: TreeNode = { label: '', topic: null, children: [] }
  for (const name of [...topicNames].sort()) {
    const parts = name.replace(/^\//, '').split('/')
    let node = root
    let path = ''
    for (const part of parts) {
      path += '/' + part
      let child = node.children.find((c) => c.label === part)
      if (!child) {
        child = { label: part, topic: null, children: [] }
        node.children.push(child)
      }
      node = child
    }
    node.topic = name
  }
  // Collapse chains of single-child namespace nodes (e.g. /a/b/c -> "a/b/c").
  const collapse = (node: TreeNode): TreeNode => {
    while (node.children.length === 1 && node.topic === null && node.children[0].children.length > 0) {
      const only = node.children[0]
      node = { ...only, label: node.label ? `${node.label}/${only.label}` : only.label }
    }
    return { ...node, children: node.children.map(collapse) }
  }
  return root.children.map(collapse)
}

export default function TopicTree({ topics, anomalies, selected, onSelect, plottedColors }: Props) {
  const tree = useMemo(() => buildTree(Object.keys(topics)), [topics])
  const anomalyCount = useMemo(() => {
    const counts: Record<string, number> = {}
    for (const anomaly of anomalies) {
      counts[anomaly.topic] = (counts[anomaly.topic] ?? 0) + 1
    }
    return counts
  }, [anomalies])

  return (
    <div className="topic-tree">
      {tree.map((node) => (
        <Node
          key={node.label}
          node={node}
          depth={0}
          topics={topics}
          anomalyCount={anomalyCount}
          selected={selected}
          onSelect={onSelect}
          plottedColors={plottedColors}
        />
      ))}
    </div>
  )
}

function Node({
  node,
  depth,
  topics,
  anomalyCount,
  selected,
  onSelect,
  plottedColors,
}: {
  node: TreeNode
  depth: number
  topics: Record<string, TopicAnalysis>
  anomalyCount: Record<string, number>
  selected: string | null
  onSelect: (topic: string) => void
  plottedColors: Record<string, string>
}) {
  const [open, setOpen] = useState(true)
  const hasChildren = node.children.length > 0
  const stats = node.topic ? topics[node.topic]?.stats : null
  const issues = node.topic ? (anomalyCount[node.topic] ?? 0) : 0

  return (
    <div className="tree-node">
      <div
        className={`tree-row ${node.topic && node.topic === selected ? 'selected' : ''}`}
        style={{ paddingLeft: 8 + depth * 14 }}
        onClick={() => {
          if (node.topic) onSelect(node.topic)
          else setOpen(!open)
        }}
        title={node.topic ? `${node.topic} — ${topics[node.topic].stats.msgtype}` : node.label}
      >
        <span
          className="caret"
          onClick={(e) => {
            if (hasChildren) {
              e.stopPropagation()
              setOpen(!open)
            }
          }}
        >
          {hasChildren ? (open ? '▼' : '▶') : ''}
        </span>
        {node.topic && plottedColors[node.topic] && (
          <span className="dot" style={{ background: plottedColors[node.topic] }} />
        )}
        <span className="topic-name">{node.label}</span>
        {stats && (
          <span className="meta">
            {issues > 0 && <span className="badge warn">▲{issues}</span>}
            <span>{fmtHz(stats.frequency_hz)}</span>
            <span>×{stats.count.toLocaleString()}</span>
          </span>
        )}
      </div>
      {open &&
        node.children.map((child) => (
          <Node
            key={child.label}
            node={child}
            depth={depth + 1}
            topics={topics}
            anomalyCount={anomalyCount}
            selected={selected}
            onSelect={onSelect}
            plottedColors={plottedColors}
          />
        ))}
    </div>
  )
}
