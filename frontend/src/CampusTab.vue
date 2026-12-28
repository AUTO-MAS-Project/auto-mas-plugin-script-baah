<script setup lang="ts">
import { inject } from 'vue'
import { Button, InputNumber, Switch } from 'ant-design-vue'
import type { EditorConfig } from './types'
import { translator } from './catalog'
defineProps<{ doc: EditorConfig; lessons?: boolean }>()
const t = inject(translator)!
const cafes = [1, 2] as const
function toggle(rooms: number[], n: number) {
  if (rooms.includes(n)) rooms.splice(rooms.indexOf(n), 1)
  else {
    rooms.push(n)
    rooms.sort((a, b) => a - b)
  }
}
</script>
<template>
  <template v-if="lessons">
    <div class="line"><Switch v-model:checked="doc.smart_timetable" />{{ t('panel.smart') }}</div>
    <div v-if="doc.smart_timetable" class="line">
      {{ t('panel.reward') }} <InputNumber v-model:value="doc.timetable_weight_reward" />
      {{ t('panel.heart') }} <InputNumber v-model:value="doc.timetable_weight_heart" />
      {{ t('panel.locked') }} <InputNumber v-model:value="doc.timetable_weight_lock" />
    </div>
    <template v-else>
      <div class="hint">{{ t('panel.schoolOrder') }}</div>
      <div class="schools">
        <div class="box" v-for="(rooms, i) in doc.timetable_task" :key="i">
          <div class="line">
            <strong class="grow">{{ t('panel.school') }} {{ i + 1 }}</strong>
            <Button size="small" @click="rooms.splice(0)">{{ t('panel.clear') }}</Button>
          </div>
          <div class="grid">
            <Button
              v-for="n in 9"
              :key="n"
              :type="rooms.includes(n) ? 'primary' : 'default'"
              :aria-pressed="rooms.includes(n)"
              @click="toggle(rooms, n)"
              >{{ n }}</Button
            >
          </div>
        </div>
      </div>
      <Button @click="doc.timetable_task.push([])">+ {{ t('panel.school') }}</Button>
      <Button :disabled="!doc.timetable_task.length" @click="doc.timetable_task.pop()"
        >− {{ t('panel.school') }}</Button
      >
    </template>
  </template>
  <template v-else>
    <div class="line">
      <Switch v-model:checked="doc.cafe_collect" />{{ t('panel.collect') }}
      <Switch v-model:checked="doc.cafe_touch" />{{ t('panel.touch') }}
      <Switch v-model:checked="doc.cafe_touch_way_diff" />{{ t('panel.identify') }}
      <Switch v-model:checked="doc.cafe_camera_full" />{{ t('panel.camera') }}
    </div>
    <div v-for="n in cafes" :key="n" class="box">
      <strong>{{ t('panel.coffee') }} {{ n }}</strong>
      <div class="line">
        {{ t('panel.invite') }}
        <InputNumber v-model:value="doc[`cafe${n}_invite_seq`]" :min="0" :precision="0" />
        <Switch v-model:checked="doc[`cafe${n}_buy_invite_ticket`]" />{{ t('panel.ticket') }}
        {{ t('panel.invitePaid') }}
        <InputNumber v-model:value="doc[`cafe${n}_buy_invite_seq`]" :min="0" :precision="0" />
      </div>
    </div>
    <div class="line">
      <Switch v-model:checked="doc.cafe_invite_same_name_delay" />{{ t('panel.delay') }}
      <Switch v-model:checked="doc.cafe_invite_same_name_delay_reverse" />{{ t('panel.backward') }}
    </div>
    <div class="box line">
      {{ t('panel.craft') }} <InputNumber v-model:value="doc.craft_times" :min="0" :precision="0" />
      <Switch v-model:checked="doc.craft_use_quick" />{{ t('panel.quick') }}
    </div>
  </template>
</template>
