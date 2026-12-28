import { ref, computed, watch, onMounted, onUnmounted, provide, type InjectionKey } from 'vue'
import type { PluginPanelContext } from '@auto-mas/host'
import type { Catalog, Details, Server } from './types'

export const translator: InjectionKey<PluginPanelContext['t']> = Symbol()
export const pathFor = (name: string) => '/configs/' + encodeURIComponent(name)

export function serverNames(t: PluginPanelContext['t']): Record<Server, string> {
  return {
    CN: t('panel.china'),
    CN_BILI: t('panel.bili'),
    JP: t('panel.jp'),
    GLOBAL: t('panel.global'),
    GLOBAL_EN: t('panel.globalEn'),
    PC_STEAM: t('panel.steam'),
    PC_STEAM_EN: t('panel.steamEn'),
    PC_EXE_JP: t('panel.pcJp'),
  }
}

export type Action = 'create' | 'duplicate' | 'rename'
export interface ActionFields {
  name: string
  template: 'recommended' | 'blank'
  updateAccounts: boolean
  editAfterCreate: boolean
}

export function useCatalog(panel: PluginPanelContext, select?: (name: string) => Promise<void>) {
  const t = panel.t
  provide(translator, t)
  const scriptId = panel.target.scriptId ?? ''
  const catalog = ref<Catalog>()
  const current = ref<{ name: string; details: Details }>()
  const dialog = ref<{ mode: Action; sourceName: string }>()
  const busy = ref(false)
  const error = ref('')
  const disabled = computed(() => busy.value || panel.locked.value || panel.busy.value)
  async function request<T>(method: string, path: string, body?: object) {
    const result = await panel.request<T>(
      method,
      path + (body ? '' : '?scriptId=' + encodeURIComponent(scriptId)),
      body && { scriptId, ...body },
    )
    if (!result.ok || result.data.code !== 200)
      throw new Error(
        result.data.message || JSON.stringify(result.data.detail) || 'HTTP ' + result.status,
      )
    return result.data
  }
  async function run(action: () => Promise<void>) {
    busy.value = true
    error.value = ''
    try {
      await action()
    } catch (e) {
      error.value = String(e)
      panel.notify('error', error.value)
    } finally {
      busy.value = false
    }
  }
  let revision = 0
  async function refresh() {
    if (!scriptId) return
    const id = ++revision
    const data = await request<Catalog>('GET', '/configs')
    if (id === revision) catalog.value = data
  }
  function reload() {
    return run(refresh)
  }
  onMounted(reload)
  onUnmounted(panel.onConfigReloaded(reload))
  watch(() => panel.values.value.script?.baah_path, reload)
  async function checkpoint() {
    return !panel.checkpoint || (await panel.checkpoint())
  }
  async function loadEditor(name: string) {
    const details = await request<Details>('GET', pathFor(name))
    current.value = { name, details }
  }
  async function edit(name: string) {
    if (await checkpoint()) return run(() => loadEditor(name))
  }
  async function openAction(mode: Action, sourceName = '') {
    if (await checkpoint()) dialog.value = { mode, sourceName }
  }
  function submit({ name, template, updateAccounts, editAfterCreate }: ActionFields) {
    return run(async () => {
      const { mode, sourceName } = dialog.value!
      const rename = mode === 'rename'
      const { configName } = await request<{ configName: string }>(
        'POST',
        rename ? pathFor(sourceName) + '/rename' : '/configs',
        rename
          ? { newName: name, updateAccounts }
          : { mode: mode === 'create' ? template : mode, name, sourceName },
      )
      dialog.value = undefined
      if (current.value) current.value.name = configName
      await select?.(configName)
      await refresh()
      if (current.value || (mode === 'create' && editAfterCreate)) await loadEditor(configName)
      const message = { create: 'panel.created', duplicate: 'panel.copied', rename: 'panel.renamed' }
      panel.notify('success', t(message[mode], { name: configName }))
    })
  }
  return {
    catalog,
    current,
    dialog,
    openAction,
    submit,
    run,
    request,
    disabled,
    busy,
    error,
    refresh,
    reload,
    edit,
    checkpoint,
  }
}
