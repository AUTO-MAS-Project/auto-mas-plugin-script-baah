<script setup lang="ts">
import { inject } from 'vue'
import { Button, InputNumber, Switch } from 'ant-design-vue'
import { translator } from './catalog'
import type { EditorConfig } from './types'
defineProps<{ doc: EditorConfig }>()
const t = inject(translator)!
</script>
<template>
  <div class="box">
    <strong>{{ t('panel.ap') }}</strong>
    <div class="line">
      {{ t('panel.price') }}
      <InputNumber v-model:value="doc.buy_ap_max_price" :precision="0" :min="0" />
      {{ t('panel.groups') }}
      <InputNumber v-model:value="doc.buy_ap_add_times" :precision="0" :min="0" />
      <strong>{{ doc.buy_ap_add_times }} × 120 AP = {{ doc.buy_ap_add_times * 120 }} AP</strong>
    </div>
  </div>
  <div class="columns">
    <div v-for="(shop, i) in [doc.shop_normal, doc.shop_contest]" :key="i" class="box">
      <div class="line">
        <Switch v-model:checked="shop.enabled" /><strong class="grow">{{
          i ? t('panel.contestShop') : t('panel.normalShop')
        }}</strong>
        <Switch v-model:checked="shop.buy_all" />{{ t('panel.buyAll') }}
      </div>
      <div class="line">
        {{ t('panel.refreshTimes')
        }}<InputNumber v-model:value="shop.refresh_times" :min="0" :max="3" :precision="0" />
        <span class="hint">{{ i ? t('panel.tokens') : t('panel.pyroxene') }}</span>
      </div>
      <div v-for="(row, j) in shop.rows" :key="j" class="line">
        <span>{{ j + 1 }}</span>
        <Button
          v-for="(buy, k) in row"
          :key="k"
          class="grow"
          :type="buy ? 'primary' : 'default'"
          :aria-pressed="buy"
          :disabled="shop.buy_all"
          @click="row[k] = !buy"
          >{{ buy ? '✓ ' : '' }}{{ k + 1 }}</Button
        >
        <Button size="small" :disabled="shop.buy_all" @click="row.fill(!row.every(Boolean))">{{
          row.every(Boolean) ? t('panel.clear') : t('panel.all')
        }}</Button>
        <Button
          size="small"
          :disabled="shop.rows.length === 1"
          danger
          @click="shop.rows.splice(j, 1)"
          >−</Button
        >
      </div>
      <Button block type="dashed" @click="shop.rows.push([false, false, false, false])"
        >+ {{ t('panel.addRow') }}</Button
      >
    </div>
  </div>
</template>
