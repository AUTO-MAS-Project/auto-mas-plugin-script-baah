<script setup lang="ts">
import { ref, computed, onUnmounted } from 'vue'
import { Alert, Button, Drawer, Spin, Tabs, TabPane, Tag } from 'ant-design-vue'
import type { PluginPanelContext } from '@auto-mas/host'
import type { Details } from './types'
import { pathFor } from './catalog'
import PipelineTab from './PipelineTab.vue'
import RaidsTab from './RaidsTab.vue'
import ShopTab from './ShopTab.vue'
import CampusTab from './CampusTab.vue'
import AssaultTab from './AssaultTab.vue'

const props = defineProps<{ panel: PluginPanelContext; name: string; details: Details }>()
const emit = defineEmits<{ close: []; saved: []; rename: [name: string] }>()
const panel = props.panel
const t = panel.t
const original = ref(JSON.stringify(props.details.config))
const doc = ref(JSON.parse(original.value) as Details['config'])
const dirty = computed(() => JSON.stringify(doc.value) !== original.value)
const saving = ref(false)
const error = ref('')
async function discard(confirm: PluginPanelContext['confirm']) {
  return (
    !saving.value &&
    (!dirty.value || (await confirm({ message: t('panel.discard'), danger: true })).confirmed)
  )
}
const unregister = panel.registerBeforeLeave?.((ctx) => discard(ctx.confirm))
if (unregister) onUnmounted(unregister)
async function close() {
  if (await discard(panel.confirm)) emit('close')
}
async function reset() {
  if (await discard(panel.confirm)) {
    doc.value = JSON.parse(original.value)
    error.value = ''
  }
}
async function save() {
  saving.value = true
  error.value = ''
  const snapshot = JSON.stringify(doc.value)
  try {
    const response = await panel.request('PUT', pathFor(props.name), {
      scriptId: panel.target.scriptId,
      baseConfig: JSON.parse(original.value),
      config: doc.value,
    })
    if (!response.ok || response.data.code !== 200)
      throw new Error(response.data.message || JSON.stringify(response.data.detail))
    original.value = snapshot
    panel.notify('success', t('panel.saved'))
    emit('saved')
  } catch (e) {
    error.value = String(e)
  } finally {
    saving.value = false
  }
}
</script>
<template>
  <Drawer open width="min(1020px, 96vw)" :title="name" :mask-closable="false" @close="close">
    <template #extra>
      <Tag v-if="dirty" color="orange">{{ t('panel.dirty') }}</Tag>
      <span :title="dirty ? t('panel.saveBeforeRename') : undefined">
        <Button
          :disabled="dirty || saving || panel.locked.value || panel.busy.value"
          @click="emit('rename', name)"
        >{{ t('panel.rename') }}</Button>
      </span>
      <Button :disabled="!dirty || saving" @click="reset">{{ t('panel.reset') }}</Button>
      <Button
        type="primary"
        :loading="saving"
        :disabled="!dirty || panel.locked.value || panel.busy.value"
        @click="save"
        >{{ t('panel.save') }}</Button
      >
    </template>
    <div class="mas-plugin-root" data-plugin-id="baah_adapter">
      <Alert v-if="error" type="error" :message="error" show-icon />
      <Alert
        v-if="details.referencedAccounts.length > 1"
        type="warning"
        show-icon
        :message="t('panel.shared') + ' · ' + details.referencedAccounts.join('、')"
      />
      <Alert
        v-if="details.ifManageConfig"
        type="info"
        show-icon
        :message="t('panel.managed')"
        :description="details.managedKeys.map((key) => t('panel.managedKey.' + key)).join(' · ')"
      />
      <Spin :spinning="saving">
        <Tabs>
          <TabPane key="tasks" :tab="t('panel.tasks')"
            ><PipelineTab :doc="doc" :names="details.taskNames"
          /></TabPane>
          <TabPane key="raids" :tab="t('panel.raids')"><RaidsTab :doc="doc" /></TabPane>
          <TabPane key="shop" :tab="t('panel.shop')"><ShopTab :doc="doc" /></TabPane>
          <TabPane key="cafe" :tab="t('panel.cafe')"><CampusTab :doc="doc" /></TabPane>
          <TabPane key="lesson" :tab="t('panel.lesson')"><CampusTab :doc="doc" lessons /></TabPane>
          <TabPane key="assault" :tab="t('panel.boss')"><AssaultTab :doc="doc" /></TabPane>
        </Tabs>
      </Spin>
    </div>
  </Drawer>
</template>
