<script setup lang="ts">
import { computed, ref, inject } from 'vue'
import { Alert, Button, Checkbox, Select, Switch } from 'ant-design-vue'
import { serverNames, translator } from './catalog'
import type { EditorConfig } from './types'
import { checkTasks } from './logic.mjs'
const props = defineProps<{ doc: EditorConfig; names: string[] }>()
const t = inject(translator)!
const group = computed(() => props.doc.task_order_group)
const tasks = computed(() => group.value.pipelines[group.value.active_index].tasks)
const taskName = ref(props.names[0])
const servers = computed(() =>
  Object.entries(serverNames(t)).map(([value, name]) => ({ value, label: name + ' · ' + value })),
)
function add(copy: boolean) {
  const g = group.value
  g.pipelines.push({ tasks: copy ? tasks.value.map((task) => ({ ...task })) : [] })
  g.active_index = g.pipelines.length - 1
}
function remove() {
  const g = group.value
  g.pipelines.splice(g.active_index, 1)
  g.active_index = Math.min(g.active_index, g.pipelines.length - 1)
}
function move(i: number, offset: number) {
  const list = tasks.value
  list.splice(i + offset, 0, ...list.splice(i, 1))
}
function insert(i: number) {
  tasks.value.splice(i, 0, { name: taskName.value, enabled: true })
}
</script>
<template>
  <div class="line">
    <Select v-model:value="doc.server_type" class="grow" :options="servers" />
    <Switch v-model:checked="doc.lock_server_to_respond_y" />{{ t('panel.lockY') }}
  </div>
  <div class="line">
    <Select
      class="grow"
      v-model:value="group.active_index"
      :options="
        group.pipelines.map((p, i) => ({ value: i, label: t('panel.pipeline') + ' ' + (i + 1) }))
      "
    />
    <Button @click="add(false)">{{ t('panel.newPipeline') }}</Button>
    <Button @click="add(true)">{{ t('panel.duplicate') }}</Button>
    <Button danger :disabled="group.pipelines.length === 1" @click="remove">{{
      t('panel.delete')
    }}</Button>
  </div>
  <Alert
    v-for="warning in checkTasks(tasks)"
    :key="warning"
    type="warning"
    show-icon
    :message="t('panel.' + warning)"
  />
  <div class="line">
    <Select
      show-search
      class="grow"
      v-model:value="taskName"
      :options="names.map((value) => ({ value, label: value }))"
    />
    <Button type="primary" @click="insert(tasks.length)">{{ t('panel.append') }}</Button>
    <Button @click="tasks.forEach((task) => (task.enabled = true))">{{ t('panel.all') }}</Button>
    <Button @click="tasks.forEach((task) => (task.enabled = false))">{{ t('panel.none') }}</Button>
  </div>
  <div v-for="(task, i) in tasks" :key="i" class="line task">
    <span class="hint">{{ i + 1 }}</span>
    <Checkbox class="grow" v-model:checked="task.enabled">{{ task.name }}</Checkbox>
    <Button size="small" :disabled="i === 0" :aria-label="t('panel.up')" @click="move(i, -1)"
      >↑</Button
    >
    <Button
      size="small"
      :disabled="i === tasks.length - 1"
      :aria-label="t('panel.down')"
      @click="move(i, 1)"
      >↓</Button
    >
    <Button size="small" @click="insert(i)">{{ t('panel.insert') }}</Button>
    <Button size="small" danger @click="tasks.splice(i, 1)">{{ t('panel.delete') }}</Button>
  </div>
</template>
