import { Card, Empty, Tree } from 'antd'
import type { DataNode } from 'antd/es/tree'
import type { RendererProps } from './types'

type TreeItem = { name: string; type?: string; children?: TreeItem[] }

function asTree(raw: unknown): TreeItem[] {
  return Array.isArray(raw) ? (raw as TreeItem[]) : []
}

function toAntdTree(items: TreeItem[]): DataNode[] {
  return items.map((it, i) => {
    const isDir = it.type === 'dir' || (Array.isArray(it.children) && it.children.length > 0)
    return {
      key: `${it.name}-${i}`,
      title: isDir ? `📁 ${it.name}` : `📄 ${it.name}`,
      children: Array.isArray(it.children) && it.children.length > 0 ? toAntdTree(it.children) : undefined,
    }
  })
}

/** FolderData 渲染器：文件树。 */
export function FolderRenderer({ node }: RendererProps) {
  const attrs = node.attributes ?? {}
  const tree = asTree(attrs.tree ?? attrs.listing ?? attrs.contents)

  if (tree.length === 0) {
    return (
      <Card title="文件夹">
        <Empty description="未提供文件列表" />
      </Card>
    )
  }

  return (
    <Card title={`文件夹（${tree.length} 项）`}>
      <Tree treeData={toAntdTree(tree)} defaultExpandAll />
    </Card>
  )
}
