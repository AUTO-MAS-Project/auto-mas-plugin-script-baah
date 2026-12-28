<script setup lang="ts">
import { computed, watch, ref } from 'vue'
import { usePanel, type PluginPanelContext } from '@auto-mas/host'
import { SectionCard } from '@auto-mas/ui'
import {
  Alert,
  Button,
  Form,
  FormItem,
  Input,
  InputNumber,
  Select,
  Switch,
  Tag,
} from 'ant-design-vue'
import { useCatalog } from './catalog'
import ConfigActionModal from './ConfigActionModal.vue'
import BaahConfigEditorDrawer from './BaahConfigEditorDrawer.vue'
import { normalizeConfigName, proxyDate } from './logic.mjs'

const props = defineProps<{ panel: PluginPanelContext }>()
const panel = usePanel(props.panel)
const t = panel.t
const { catalog, current, dialog, openAction, submit, run, disabled, busy, error, refresh, edit } =
  useCatalog(panel, selectConfig)
type Info = {
  name: string
  notes: string
  enabled: boolean
  config_name: string
  activity_line_type: string
  remained_day: number
}
const info = computed(() => (panel.values.value.info ?? {}) as Info)
const data = computed(() => panel.values.value.data ?? {})
const draft = ref({ ...info.value })
watch([info, panel.configRevision], () => (draft.value = { ...info.value }), { deep: true })
const selected = computed(() => {
  const name = normalizeConfigName(draft.value.config_name).toLowerCase()
  return catalog.value?.configs.find((c) => c.name.toLowerCase() === name)
})
const options = computed(() => {
  const names = catalog.value?.configs.map((c) => c.name) ?? []
  if (draft.value.config_name && !selected.value) names.unshift(draft.value.config_name)
  return names.map((value) => ({ label: value, value }))
})
async function save(field: keyof Info) {
  if (field === 'name' && !draft.value.name.trim()) {
    draft.value.name = info.value.name
    return
  }
  if (field === 'remained_day') draft.value.remained_day ??= -1
  const value = draft.value[field]
  if (value === info.value[field]) return
  const result = await panel.saveConfig([{ group: 'info', field, value }])
  if (!result.ok) {
    draft.value = { ...info.value }
    throw new Error(result.message)
  }
}
function commit(field: keyof Info) {
  return run(() => save(field))
}
async function selectConfig(name: string) {
  draft.value.config_name = name
  await save('config_name')
}
</script>
<template>
  <SectionCard variant="plain" :title="t('panel.basic')">
    <Alert v-if="error" type="error" :message="error" show-icon />
    <Form layout="vertical" :disabled="disabled">
      <div class="columns">
        <FormItem required :label="t('info.name.label')"
          ><Input v-model:value="draft.name" @blur="commit('name')" @press-enter="commit('name')"
        /></FormItem>
        <FormItem :label="t('info.enabled.label')"
          ><Switch
            v-model:checked="draft.enabled"
            :checked-children="t('info.enabled.options.on')"
            :un-checked-children="t('info.enabled.options.off')"
            @change="commit('enabled')"
        /></FormItem>
        <FormItem :label="t('info.remained_day.label')"
          ><InputNumber
            v-model:value="draft.remained_day"
            :min="-1"
            :max="9999"
            :precision="0"
            @change="commit('remained_day')"
        /></FormItem>
        <FormItem :label="t('info.notes.label')"
          ><Input.TextArea v-model:value="draft.notes" :rows="2" @blur="commit('notes')"
        /></FormItem>
      </div>
      <FormItem :label="t('info.config_name.label')">
        <div class="line">
          <Select
            class="grow"
            show-search
            :placeholder="t('panel.configPlaceholder')"
            :value="selected?.name ?? (draft.config_name || undefined)"
            :options="options"
            @dropdown-visible-change="(open) => open && refresh().catch((e) => (error = String(e)))"
            @change="
              (value) => {
                run(async () => {
                  await selectConfig(String(value))
                  await refresh()
                })
              }
            "
          />
          <Button :disabled="disabled || !panel.target.scriptId" @click="openAction('create')">{{ t('panel.create') }}</Button>
          <Button
            type="primary"
            :disabled="disabled || !selected || !!selected.parseError"
            @click="edit(selected!.name)"
            >{{ t('panel.edit') }}</Button
          >
          <Button :disabled="disabled || !selected" @click="openAction('rename', selected!.name)">
            {{ t('panel.rename') }}
          </Button>
          <Button
            :disabled="disabled || !selected || !!selected.parseError"
            @click="openAction('duplicate', selected!.name)"
            >{{ t('panel.copyIndependent') }}</Button
          >
        </div>
        <Alert v-if="selected?.parseError" type="error" :message="selected.parseError" />
        <Tag v-if="selected && selected.referencedAccounts.length > 1" color="orange"
          >{{ t('panel.shared') }} · {{ selected.referencedAccounts.join('、') }}</Tag
        >
        <div class="hint">{{ t('panel.sourceHint') }}</div>
      </FormItem>
      <div class="columns">
        <FormItem :label="t('data.last_proxy_date.label')">{{
          proxyDate(data.last_proxy_date)
        }}</FormItem>
        <FormItem :label="t('data.proxy_times.label')">{{ data.proxy_times }}</FormItem>
        <FormItem
          :label="t('info.activity_line_type.label')"
          :extra="t('info.activity_line_type.tip')"
        >
          <Select
            v-model:value="draft.activity_line_type"
            :options="
              ['CN', 'JP', 'Globle'].map((value) => ({
                value,
                label: t('info.activity_line_type.options.' + value),
              }))
            "
            @change="commit('activity_line_type')"
          />
        </FormItem>
      </div>
    </Form>
  </SectionCard>
  <ConfigActionModal
    v-if="dialog"
    v-bind="dialog"
    account
    :disabled="disabled"
    :busy="busy"
    @submit="submit"
    @cancel="dialog = undefined"
  />
  <BaahConfigEditorDrawer
    v-if="current"
    v-bind="current"
    :panel="panel"
    @rename="openAction('rename', $event)"
    @close="current = undefined"
    @saved="run(refresh)"
  />
</template>
