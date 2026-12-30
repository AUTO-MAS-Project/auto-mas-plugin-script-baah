<script setup lang="ts">
import { computed } from 'vue'
import { usePanel, type PluginPanelContext } from '@auto-mas/host'
import { SectionCard } from '@auto-mas/ui'
import { Alert, Button, Tag, Empty } from 'ant-design-vue'
import ConfigActionModal from './ConfigActionModal.vue'
import BaahConfigEditorDrawer from './BaahConfigEditorDrawer.vue'
import { useCatalog, pathFor, serverNames } from './catalog'
const props = defineProps<{ panel: PluginPanelContext }>()
const panel = usePanel(props.panel)
const t = panel.t
const servers = computed(() => serverNames(t))
const {
  catalog, current, dialog, openAction, submit, run, request, disabled, busy, error,
  refresh, reload, edit, checkpoint,
} = useCatalog(panel)
async function remove(name: string) {
  if (!(await checkpoint())) return
  if (
    (await panel.confirm({ message: t('panel.confirmDelete', { name }), danger: true })).confirmed
  ) {
    await run(async () => {
      await request('DELETE', pathFor(name))
      await refresh()
    })
  }
}
</script>
<template>
  <SectionCard :title="t('panel.management')">
    <div class="line">
      <Button type="primary" :disabled="disabled || !panel.target.scriptId" @click="openAction('create')">
        {{ t('panel.create') }}
      </Button>
      <Button :loading="busy" @click="reload">{{ t('panel.refresh') }}</Button>
    </div>
    <Alert v-if="error" type="error" :message="error" show-icon />
    <Alert v-if="catalog && !catalog.baahConfigured" type="info" :message="t('panel.path')" />
    <Empty v-else-if="catalog && !catalog.configs.length" />
    <div v-for="item in catalog?.configs" :key="item.name" class="box">
      <div class="line">
        <strong class="grow">{{ item.name }}</strong>
        <template v-if="item.serverType">
          <Tag color="blue" :title="item.serverType">{{ servers[item.serverType] }}</Tag>
          <span
            >{{ t('panel.pipeline') }} {{ item.activePipelineIndex + 1 }} /
            {{ item.pipelineCount }}</span
          >
          <Tag color="green">{{ t('panel.enabledTasks') }} {{ item.enabledTaskCount }}</Tag>
        </template>
      </div>
      <Alert v-if="item.parseError" type="error" show-icon :message="item.parseError" />
      <div class="line">
        <div class="grow">
          <span class="hint">{{
            item.referencedAccounts.length ? t('panel.linked') : t('panel.unused')
          }}</span>
          <Tag v-for="(account, i) in item.referencedAccounts" :key="i">{{ account }}</Tag>
        </div>
        <Button :disabled="disabled || !!item.parseError" @click="edit(item.name)">{{
          t('panel.edit')
        }}</Button>
        <Button :disabled="disabled || !!item.parseError" @click="openAction('duplicate', item.name)">{{
          t('panel.duplicate')
        }}</Button>
        <Button :disabled="disabled" @click="openAction('rename', item.name)">{{ t('panel.rename') }}</Button>
        <Button
          danger
          :disabled="disabled || !!item.referencedAccounts.length"
          @click="remove(item.name)"
          >{{ t('panel.delete') }}</Button
        >
      </div>
    </div>
  </SectionCard>
  <ConfigActionModal
    v-if="dialog"
    v-bind="dialog"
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
    @saved="reload"
  />
</template>
