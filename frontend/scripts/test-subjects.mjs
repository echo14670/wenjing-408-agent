/**
 * subjects 学科归类与按科过滤模块单测（β 选做包，高一鹏）。
 * 覆盖：四科内容判定、大小写不敏感、未匹配/空文本归 other、
 *       name→key 映射、按科过滤与跨科回退语义。
 */
import {
  OTHER_KEY,
  SUBJECTS,
  filterItemsBySubject,
  subjectKeyOf,
  suggestSubject
} from '../src/utils/subjects.js'

let passed = 0
let failed = 0
function assert(name, cond, extra = '') {
  if (cond) {
    passed++
    console.log(`  ✅ ${name}`)
  } else {
    failed++
    console.error(`  ❌ ${name} ${extra}`)
  }
}

// 各科独有的一句笔记，应分别判定到对应科目。
assert('数据结构笔记判定 ds', suggestSubject('二叉树的中序遍历要借助栈完成。') === 'ds')
assert('计组笔记判定 co', suggestSubject('Cache 采用直接映射，主存地址含标记与块号。') === 'co')
assert('操作系统笔记判定 os', suggestSubject('进程通过信号量实现临界区互斥。') === 'os')
assert('网络笔记判定 cn', suggestSubject('TCP 通过三次握手建立可靠连接。') === 'cn')

// 英文关键词大小写不敏感。
assert('英文小写关键词命中', suggestSubject('tcp 滑动窗口用于流量控制。') === 'cn')
assert('英文大写关键词命中', suggestSubject('CPU 取指周期通过总线访问主存。') === 'co')

// 未匹配与空文本归到 other。
assert('未匹配内容归 other', suggestSubject('今天天气不错，适合整理笔记。') === OTHER_KEY)
assert('空文本归 other', suggestSubject('') === OTHER_KEY)
assert('空白文本归 other', suggestSubject('   ') === OTHER_KEY)

// 学科名/key 映射。
assert('中文名映射 key', subjectKeyOf('操作系统') === 'os')
assert('key 原样返回', subjectKeyOf('ds') === 'ds')
assert('未知名返回 null', subjectKeyOf('不存在的学科') === null)
assert('空输入返回 null', subjectKeyOf('') === null)

// 构造带 subject 的资料条目。
const items = [
  { id: 'm1', subject: 'co', text: 'Cache 笔记' },
  { id: 'm2', subject: 'os', text: '进程调度' },
  { id: 'm3', subject: OTHER_KEY, text: '杂项' }
]

// 按科过滤。
assert('不限制返回全部', filterItemsBySubject(items, null).length === 3)
assert('限定 co 只返回该科', filterItemsBySubject(items, 'co').length === 1)
assert('限定 other 只返回杂项', filterItemsBySubject(items, OTHER_KEY)[0].id === 'm3')
assert('缺省 subject 字段按 other', filterItemsBySubject([{ id: 'x' }], OTHER_KEY).length === 1)

// 该科无条目：默认空结果，跨科开关才回退全部。
assert('该科无条目默认空数组', filterItemsBySubject(items, 'ds').length === 0)
assert('跨科回退返回全部', filterItemsBySubject(items, 'ds', true).length === 3)

// 科目定义完整性：四个科目，key 唯一。
assert('共四个科目', SUBJECTS.length === 4)
assert('科目 key 唯一', new Set(SUBJECTS.map((s) => s.key)).size === 4)

console.log(`\n结果：${passed} 通过，${failed} 失败`)
process.exit(failed > 0 ? 1 : 0)
