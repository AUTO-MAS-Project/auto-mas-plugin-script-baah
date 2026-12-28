export function normalizeConfigName(raw) {
  const name = (raw ?? '').trim().replace(/\.json$/i, '').trim()
  if (name === '.' || name === '..' || /\.json$/i.test(name) || /[<>:"/\\|?*]/.test(name)) return ''
  return name
}

export function proxyDate(date) {
  if (!date) return '—'
  return date.includes('T')
    ? new Date(Date.parse(date) + 4 * 3600000).toISOString().slice(0, 10)
    : date
}
export function rotation(index, count, now = new Date()) {
  const end = new Date(now.getFullYear(), now.getMonth() + 1, 0).getDate()
  const days = []
  for (let day = index + 1; day <= end; day += count) days.push(day)
  return { days, today: days.includes(now.getDate()) }
}
export function timesMode(value) {
  return value === -1 ? 'max' : value < 0 ? 'minus' : 'fixed'
}
export function checkTasks(tasks) {
  const names = tasks.filter((task) => task.enabled).map((task) => task.name)
  const warnings = []
  const daily = names.lastIndexOf('每日任务')
  if (daily < 0) warnings.push('missingDaily')
  else if (names.lastIndexOf('课程表') > daily) warnings.push('lateLessons')
  const ap = names.lastIndexOf('购买AP')
  if (
    ap >= 0 &&
    !names
      .slice(ap + 1)
      .some((name) =>
        ['普通关卡', '困难关卡', '活动关卡', '特殊任务', '一键扫荡', '学园交流会'].includes(name),
      )
  )
    warnings.push('unusedAp')
  return warnings
}
