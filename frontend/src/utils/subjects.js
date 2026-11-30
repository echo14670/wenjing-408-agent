/**
 * 学科归类与按科引用（β 选做包，高一鹏）。
 *
 * 纯函数模块，不依赖 Pinia / 浏览器 API，可被 node scripts/test-subjects.mjs 直接加载。
 * 资料在导入预览时据此给出科目「建议」，用户可手动改；答疑按科目筛选引用片段。
 */

export const OTHER_KEY = 'other'

/**
 * 四科定义：key 为稳定标识，name 为展示名，keywords 用于内容命中判定。
 * 关键词大小写不敏感（匹配时统一转小写），中文按子串、英文按词片段命中。
 */
export const SUBJECTS = [
  {
    key: 'ds',
    name: '数据结构',
    keywords: [
      '二叉树', '链表', '栈', '队列', '排序', '图', '哈希', '散列', '遍历', '结点', '节点',
      '红黑树', '堆', '并查集', '递归', '数组', '字符串匹配', '邻接表', '拓扑', '最小生成树', 'b树'
    ]
  },
  {
    key: 'co',
    name: '计算机组成原理',
    keywords: [
      'cache', '指令', '寄存器', '总线', 'cpu', '地址', '流水线', '中断', '浮点数', '补码',
      '寻址', '主存', '字长', '存储器', '指令周期', '微程序', 'dma', '运算器', '控制器', '编址'
    ]
  },
  {
    key: 'os',
    name: '操作系统',
    keywords: [
      '进程', '线程', '分页', '分段', '文件系统', '死锁', '调度', '虚拟内存', '页表',
      '信号量', '并发', '互斥', '临界区', '管程', '磁盘调度', '银行家', 'pv操作', '作业调度'
    ]
  },
  {
    key: 'cn',
    name: '计算机网络',
    keywords: [
      'tcp', 'udp', 'ip', 'http', '路由', '握手', '子网', '协议', 'dns', '以太网',
      '拥塞', '报文', '分组', 'mac', 'osi', '套接字', '滑动窗口', '数据链路', '网关', 'arp'
    ]
  }
]

/** 学科名 → key（兼容中文名与 key 两种输入）。 */
export function subjectKeyOf(nameOrKey) {
  if (typeof nameOrKey !== 'string') return null
  const value = nameOrKey.trim()
  if (!value) return null
  if (SUBJECTS.some((s) => s.key === value)) return value
  const found = SUBJECTS.find((s) => s.name === value)
  return found ? found.key : null
}

/**
 * 根据资料正文给出科目建议。
 * 统计各科关键词命中次数，取最高者；全部未命中或正文为空时返回 other。
 * 仅作建议，用户可在预览中手动改选。
 */
export function suggestSubject(text) {
  const haystack = (text ?? '').toLowerCase()
  if (!haystack.trim()) return OTHER_KEY

  let bestKey = OTHER_KEY
  let bestHits = 0
  for (const subject of SUBJECTS) {
    let hits = 0
    for (const keyword of subject.keywords) {
      if (haystack.includes(keyword.toLowerCase())) hits += 1
    }
    // 严格大于：平票时保留先前列表顺序（SUBJECTS 顺序即优先级），结果稳定可复现。
    if (hits > bestHits) {
      bestHits = hits
      bestKey = subject.key
    }
  }
  return bestKey
}

/**
 * 按科目过滤资料条目（条目需含 subject 字段）。
 * 语义：
 *  - subject 为空：不限制，返回全部；
 *  - 指定科目（含 other）：只返回该科条目；
 *  - allowCrossSubject 且该科无条目：回退到全部，否则返回空数组。
 */
export function filterItemsBySubject(items, subject, allowCrossSubject = false) {
  const all = items ?? []
  if (!subject) return all
  const scoped = all.filter((item) => (item.subject || OTHER_KEY) === subject)
  if (scoped.length) return scoped
  return allowCrossSubject ? all : []
}
