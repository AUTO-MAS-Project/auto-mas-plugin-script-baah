import test from 'node:test'
import assert from 'node:assert/strict'
import { rotation, timesMode, checkTasks, normalizeConfigName, proxyDate } from '../src/logic.mjs'

test('legacy account bindings match file stems without changing case', () => {
  assert.equal(normalizeConfigName('共享.json'), '共享')
  assert.equal(normalizeConfigName('  Demo .JSON  '), 'Demo')
  assert.equal(normalizeConfigName('  abc.def  '), 'abc.def')
})
test('empty or invalid bindings never alias a file', () => {
  for (const raw of [null, undefined, '', ' ', '.', '..', '.json', 'demo.json.json', '../a', 'a\\b']) {
    assert.equal(normalizeConfigName(raw), '')
  }
  for (const char of '<>:"/\\|?*') assert.equal(normalizeConfigName('a' + char), '')
})

test('rotation starts on the first and stops at the end of the month', () => {
  const date = new Date(2024, 1, 29)
  assert.deepEqual(rotation(0, 3, date), {
    days: [1, 4, 7, 10, 13, 16, 19, 22, 25, 28],
    today: false,
  })
  assert.equal(rotation(1, 3, date).today, true)
  assert.deepEqual(rotation(29, 30, date).days, [])
})
test('MAX sentinel differs from MAX minus N', () => {
  assert.deepEqual([-1, -2, 3].map(timesMode), ['max', 'minus', 'fixed'])
})
test('zero sweeps skips a stage in fixed count mode', () => {
  assert.equal(timesMode(0), 'fixed')
})
test('pipeline warnings consider enabled task order', () => {
  const task = (name) => ({ name, enabled: true })
  assert.deepEqual(checkTasks([{ name: '每日任务', enabled: false }]), ['missingDaily'])
  const tasks = ['每日任务', '课程表', '购买AP'].map(task)
  assert.deepEqual(checkTasks(tasks), ['lateLessons', 'unusedAp'])
  assert.deepEqual(checkTasks([...tasks, task('活动关卡'), task('每日任务')]), [])
})
test('proxy day follows UTC+4', () => {
  assert.equal(proxyDate('2026-01-01T20:00:00Z'), '2026-01-02')
  assert.equal(proxyDate('2026-01-01'), '2026-01-01')
})
