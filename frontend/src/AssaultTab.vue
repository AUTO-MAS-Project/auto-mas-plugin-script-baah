<script setup lang="ts">
import { computed, inject } from 'vue'
import { Button, InputNumber, Select, Switch } from 'ant-design-vue'
import type { EditorConfig } from './types'
import { translator } from './catalog'
const props = defineProps<{ doc: EditorConfig }>()
const t = inject(translator)!
function setPriorities(level: number, rank: number) {
  props.doc.contest_level_priority = level
  props.doc.contest_rank_priority = rank
}
const levels = computed(() =>
  [1, 2, 3, 4, 5, 6, 7, 8].map((level) => ({ value: level, label: t('panel.level' + level) })),
)
const sides = ['left', 'middle', 'right'] as const
</script>
<template>
  <div class="box">
    <strong>{{ t('panel.contest') }}</strong>
    <div class="line">
      <label>{{ t('panel.contestLevel') }}
        <InputNumber v-model:value="doc.contest_level_priority" :precision="0" />
      </label>
      <label>{{ t('panel.contestRank') }}
        <InputNumber v-model:value="doc.contest_rank_priority" :precision="0" />
      </label>
    </div>
    <div class="line">
      <Button @click="setPriorities(10, 0)">{{ t('panel.preferLevel') }} (10 / 0)</Button>
      <Button @click="setPriorities(10, 10)">{{ t('panel.balanced') }} (10 / 10)</Button>
      <Button @click="setPriorities(0, 10)">{{ t('panel.preferRank') }} (0 / 10)</Button>
    </div>
    <div class="hint">{{ t('panel.contestHint') }}</div>
  </div>
  <div class="box">
    <strong>{{ t('panel.total') }}</strong>
    <div class="line">
      <Select class="grow" v-model:value="doc.assault_level" :options="levels" />
      <Switch v-model:checked="doc.assault_auto_team" />{{ t('panel.autoTeam') }}
      <Switch v-model:checked="doc.assault_no_team_except" />{{ t('panel.noTeam') }}
    </div>
  </div>
  <div class="box">
    <strong>{{ t('panel.grand') }}</strong>
    <div class="line">
      <template v-for="side in sides" :key="side">
        {{ t('panel.' + side) }}
        <Select
          class="grow"
          v-model:value="doc[`grand_assault_${side}_level`]"
          :options="levels.slice(0, 7)"
        />
      </template>
    </div>
    <div class="line">
      <Switch v-model:checked="doc.grand_assault_no_fight" />{{ t('panel.skipFight') }}
      <Switch v-model:checked="doc.grand_assault_no_team_except" />{{ t('panel.noTeam') }}
    </div>
  </div>
</template>
