<script setup lang="ts">
import { ref, computed, inject } from 'vue'
import { Button, InputNumber, Select, Switch, Tabs, TabPane, Tag } from 'ant-design-vue'
import { translator } from './catalog'
import type { EditorConfig, AreaRaid, Raid } from './types'
import { rotation, timesMode } from './logic.mjs'
const props = defineProps<{ doc: EditorConfig }>()
const t = inject(translator)!
const kinds = computed(
  () =>
    ({
      wanted: t('panel.wanted'),
      special: t('panel.special'),
      exchange: t('panel.exchange'),
      normal: t('panel.normal'),
      hard: t('panel.hard'),
      event: t('panel.event'),
      one_click_raid: t('panel.oneClick'),
    }) as const,
)
type Kind = keyof typeof kinds.value
const active = ref<Kind>('wanted')
const areas = computed(() => ({
  wanted: [t('panel.highway'), t('panel.railway'), t('panel.classroom')],
  special: [t('panel.defense'), t('panel.items')],
  exchange: [t('panel.trinity'), t('panel.gehenna'), t('panel.millennium')],
  normal: [],
  hard: [],
  event: [],
  one_click_raid: [],
}))
const options = computed(() =>
  areas.value[active.value].map((name, i) => ({ value: i + 1, label: i + 1 + ' · ' + name })),
)
const days = computed((): (Raid | AreaRaid)[][] => props.doc[active.value])
const calendar = computed(() => days.value.map((_, i) => rotation(i, days.value.length)))
function add(day: (Raid | AreaRaid)[]) {
  const base = { stage: options.value.length ? -1 : 1, times: -1, enabled: true }
  day.push(
    active.value === 'event' || active.value === 'one_click_raid' ? base : { ...base, area: 1 },
  )
}
const modes = computed(() => [
  { value: 'max', label: t('panel.maxTimes') },
  { value: 'fixed', label: t('panel.fixed') },
  { value: 'minus', label: t('panel.maxMinus') },
])
</script>
<template>
  <Tabs v-model:active-key="active" type="card">
    <TabPane v-for="(label, key) in kinds" :key="key" :tab="label" />
  </Tabs>
  <div class="line">
    <template
      v-if="
        active === 'special' || active === 'exchange' || active === 'normal' || active === 'hard'
      "
    >
      <Switch v-model:checked="doc[`${active}_event_only`]" />{{ t('panel.bonus') }}
    </template>
    <template v-if="active === 'event'">
      <Switch v-model:checked="doc.event_auto_story" />{{ t('panel.story') }}
      <Switch v-model:checked="doc.event_auto_quest" />{{ t('panel.quest') }}
      <Switch v-model:checked="doc.event_auto_team" />{{ t('panel.autoTeam') }}
      <Switch v-model:checked="doc.event_raise_error" />{{ t('panel.raise') }}
    </template>
    <template v-if="active === 'one_click_raid'">
      <Switch v-model:checked="doc.one_click_only_event" />{{ t('panel.eventOnly') }}
      <Switch v-model:checked="doc.one_click_only_normal_triple" />{{ t('panel.normalTriple') }}
      <Switch v-model:checked="doc.one_click_only_hard_triple" />{{ t('panel.hardTriple') }}
    </template>
  </div>
  <div v-for="(day, i) in days" :key="active + i" class="box">
    <div class="line">
      <strong>{{ t('panel.day') }} {{ i + 1 }}</strong>
      <Tag v-if="calendar[i].today" color="green">{{ t('panel.today') }}</Tag>
      <span class="grow hint"
        >{{ t('panel.month') }} · {{ calendar[i].days.join('、') || '—' }}</span
      >
      <Button danger @click="days.splice(i, 1)">{{ t('panel.removeDay') }}</Button>
    </div>
    <div v-if="!day.some((row) => row.enabled && row.times !== 0)" class="hint">
      {{ t('panel.skip') }}
    </div>
    <div v-for="(row, j) in day" :key="j" class="line task">
      <Switch v-model:checked="row.enabled" />
      <template v-if="'area' in row">
        <Select v-if="options.length" v-model:value="row.area" :options="options" class="choice" />
        <template v-else
          >{{ t('panel.chapter') }} <InputNumber v-model:value="row.area" :precision="0" :min="1"
        /></template>
      </template>
      <template v-if="active === 'one_click_raid'">
        {{ t('panel.presetPage') }}
        <InputNumber v-model:value="row.stage" :precision="0" :min="1" :max="7" />
      </template>
      <template v-else>
        <Select
          class="choice"
          :value="row.stage < 0 ? -1 : 1"
          :options="[
            { value: -1, label: t('panel.reverse') },
            { value: 1, label: t('panel.forward') },
          ]"
          @change="(v) => (row.stage = Number(v) * Math.abs(row.stage))"
        />
        <InputNumber
          :value="Math.abs(row.stage)"
          :precision="0"
          :min="1"
          @change="(v) => v && (row.stage = Math.sign(row.stage) * Number(v))"
        />
      </template>
      <Select
        class="times-mode"
        :value="timesMode(row.times)"
        :options="modes"
        @change="(v) => (row.times = v === 'max' ? -1 : v === 'minus' ? -2 : 1)"
      />
      <InputNumber
        v-if="row.times !== -1"
        :value="Math.abs(row.times)"
        :precision="0"
        :min="row.times < 0 ? 2 : 0"
        @change="(v) => v != null && (row.times = row.times < 0 ? -Number(v) : Number(v))"
      />
      <Button danger @click="day.splice(j, 1)">{{ t('panel.delete') }}</Button>
    </div>
    <Button type="dashed" @click="add(day)">+ {{ t('panel.addStage') }}</Button>
  </div>
  <Button type="primary" @click="days.push([])">+ {{ t('panel.addDay') }}</Button>
</template>
