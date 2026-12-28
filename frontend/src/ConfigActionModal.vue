<script setup lang="ts">
import { inject, reactive } from 'vue'
import { AppModal } from '@auto-mas/ui'
import { Checkbox, Input, RadioGroup } from 'ant-design-vue'
import { translator, type Action, type ActionFields } from './catalog'

const props = defineProps<{
  mode: Action
  sourceName: string
  account?: boolean
  disabled: boolean
  busy: boolean
}>()
const emit = defineEmits<{ submit: [fields: ActionFields]; cancel: [] }>()
const t = inject(translator)!
const fields = reactive<ActionFields>({
  name: props.mode === 'rename' ? props.sourceName : '',
  template: 'recommended',
  updateAccounts: true,
  editAfterCreate: !!props.account,
})
</script>

<template>
  <AppModal
    open
    layer="nested"
    :title="t('panel.' + mode)"
    :subtitle="sourceName ? sourceName + '.json' : undefined"
    :submitting="busy"
    :ok-disabled="disabled || (mode === 'rename' && (!fields.name.trim() || fields.name.trim() === sourceName))"
    @ok="emit('submit', fields)"
    @cancel="emit('cancel')"
  >
    <div class="mas-plugin-root" data-plugin-id="baah_adapter">
      <div class="config-form">
        <RadioGroup
          v-if="mode === 'create'"
          v-model:value="fields.template"
          :options="[
            { value: 'recommended', label: t('panel.recommended') },
            { value: 'blank', label: t('panel.blank') },
          ]"
        />
        <div v-if="mode === 'create' && fields.template === 'recommended'" class="hint">
          {{ t('panel.templateHint') }}
        </div>
        <Input
          v-model:value="fields.name"
          addon-after=".json"
          :aria-label="t('panel.newName')"
          :placeholder="mode === 'rename' ? t('panel.newName') : t('panel.autoName')"
        />
        <Checkbox v-if="mode === 'rename'" v-model:checked="fields.updateAccounts">
          {{ t('panel.updateAccounts') }}
        </Checkbox>
        <Checkbox v-if="mode === 'create' && account" v-model:checked="fields.editAfterCreate">
          {{ t('panel.editAfterCreate') }}
        </Checkbox>
        <div v-if="account" class="hint">{{ t('panel.switchAccount') }}</div>
      </div>
    </div>
  </AppModal>
</template>
