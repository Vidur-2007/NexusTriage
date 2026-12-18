import { Background, Handle, Position, ReactFlow, type Edge, type Node, type NodeProps } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import type { TreeNode } from '@/api/lab'

type Data = { node: TreeNode }

function TreeCard({ data }: NodeProps<Node<Data>>) {
  const n = data.node
  const hot = n.value >= 0.3
  return (
    <div className="w-44 rounded-xl border hairline bg-surface px-3 py-2 text-xs shadow-lg" style={{ borderColor: hot ? 'var(--color-l1)' : undefined }}>
      <Handle type="target" position={Position.Top} className="!bg-muted" />
      {n.feature ? <p className="font-medium">{n.feature} ≤ {n.threshold}</p> : <p className="font-medium">leaf</p>}
      <p className="tabular mt-1 text-muted">P(E) {(n.value * 100).toFixed(1)}% · n {n.samples.toLocaleString()}</p>
      <div className="mt-1.5 h-1 rounded-full bg-track-strong"><div className="h-full rounded-full" style={{ width: `${Math.min(n.value * 100 * 1.6, 100)}%`, backgroundColor: hot ? 'var(--color-l1)' : 'var(--color-accent)' }} /></div>
      <Handle type="source" position={Position.Bottom} className="!bg-muted" />
    </div>
  )
}

/** Lay the binary tree out by in-order position (x) and depth (y). */
function layout(nodes: TreeNode[]) {
  const byId = new Map(nodes.map((n) => [n.id, n]))
  const pos = new Map<string, { x: number; y: number }>()
  let col = 0
  const walk = (id: string | undefined, depth: number) => {
    const n = id ? byId.get(id) : undefined
    if (!n) return
    walk(n.left, depth + 1)
    pos.set(n.id, { x: col++ * 200, y: depth * 120 })
    walk(n.right, depth + 1)
  }
  walk(nodes[0]?.id, 0)
  return pos
}

export function SurrogateTree({ nodes }: { nodes: TreeNode[] }) {
  const pos = layout(nodes)
  const flowNodes: Node<Data>[] = nodes.map((n) => ({ id: n.id, type: 'tree', position: pos.get(n.id) ?? { x: 0, y: 0 }, data: { node: n }, draggable: false }))
  const edges: Edge[] = nodes.flatMap((n) => [
    ...(n.left ? [{ id: `${n.id}-l`, source: n.id, target: n.left, label: 'yes', style: { stroke: 'var(--color-muted)' } }] : []),
    ...(n.right ? [{ id: `${n.id}-r`, source: n.id, target: n.right, label: 'no', style: { stroke: 'var(--color-muted)' } }] : []),
  ])
  return (
    <div className="h-96 overflow-hidden rounded-xl border hairline" aria-label="Surrogate decision tree">
      <ReactFlow
        nodes={flowNodes}
        edges={edges}
        nodeTypes={{ tree: TreeCard }}
        fitView
        nodesConnectable={false}
        proOptions={{ hideAttribution: true }}
        defaultEdgeOptions={{ labelBgStyle: { fill: 'var(--color-surface)' }, labelStyle: { fill: 'var(--color-muted)', fontSize: 10 } }}
      >
        <Background color="rgb(255 255 255 / 0.05)" gap={24} />
      </ReactFlow>
    </div>
  )
}
