export async function copyText(text) {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
      return true
    }
  } catch {
    // 非安全上下文和受限浏览器可能禁用剪贴板 API。
  }

  const previousFocus = document.activeElement
  const input = document.createElement('textarea')
  input.value = text
  input.readOnly = true
  input.style.position = 'fixed'
  input.style.opacity = '0'
  document.body.appendChild(input)
  try {
    input.focus({ preventScroll: true })
    input.select()
    return document.execCommand?.('copy') === true
  } catch {
    return false
  } finally {
    input.remove()
    previousFocus?.focus({ preventScroll: true })
  }
}
