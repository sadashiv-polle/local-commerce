<script setup>
import { computed, inject, watch, ref } from 'vue'
import { call } from './api.js'
const session = inject('session')
const props = defineProps({ shop: { type: String, required: true } })
const result = ref(null), busy = ref(false), error = ref('')
const blockers = computed(() => result.value?.checks.filter(c => c.blocking && !c.ready) || [])
const pending = computed(() => result.value?.checks.filter(c => !c.ready && !c.blocking) || [])
const completed = computed(() => result.value?.checks.filter(c => c.ready) || [])
let request = 0
async function runCheck() {
  const current = ++request
  result.value = null
  busy.value = true; error.value = ''
  try { const response = await call('shops.readiness', { shop: props.shop }); if (current === request) result.value = response }
  catch (e) { if (current === request) error.value = e.message } finally { if (current === request) busy.value = false }
}
watch(() => props.shop, runCheck, { immediate: true })
function target(check) {
  if (['gst', 'cashfree'].includes(check.target)) return { path: `/admin/${check.target}` }
  return check.target === 'people' && session.value.platform_admin ? { path: '/admin/people', query: { shop: props.shop } }
    : { name: 'shop-workspace', params: { shop: props.shop }, query: { tab: check.target === 'people' ? 'settings' : check.target } }
}
</script>
<template>
  <section class="shop-readiness">
    <header><div><h2>Shop opening checklist</h2><p>Check setup before taking orders. This does not replace a test checkout.</p></div><button type="button" :disabled="busy" @click="runCheck">{{ busy ? 'Checking…' : result ? 'Check again' : 'Check setup' }}</button></header>
    <p v-if="error" class="lc-notice" role="alert">{{ error }}</p>
    <template v-if="result">
      <p role="status"><strong>{{ result.passed }} / {{ result.total }} checks passed</strong></p>
      <progress :value="result.passed" :max="result.total" aria-label="Shop setup checks completed" />
      <div class="readiness-summary" :class="{ blocked: blockers.length }" role="status">
        <strong>{{ blockers.length ? `${blockers.length} checkout blocker${blockers.length === 1 ? '' : 's'} found` : 'No blockers found by these checks' }}</strong>
        <p>Based on saved settings right now. Customer address, cart, stock, scheduled-slot capacity and payment processing are checked during checkout.</p>
      </div>
      <template v-for="group in [{ title: 'Checkout blockers', rows: blockers }, { title: 'Setup to review', rows: pending }]" :key="group.title">
        <div v-if="group.rows.length">
          <h3>{{ group.title }}</h3>
          <ul><li v-for="check in group.rows" :key="check.label"><div><strong>{{ check.label }}</strong><p>{{ check.detail }}</p></div><span v-if="['gst', 'cashfree', 'people'].includes(check.target) && !session.platform_admin">Ask your platform admin</span><RouterLink v-else :to="target(check)">Review settings →</RouterLink></li></ul>
        </div>
      </template>
      <details v-if="completed.length"><summary>{{ completed.length }} completed checks</summary><ul><li v-for="check in completed" :key="check.label"><span class="passed">✓</span><div><strong>{{ check.label }}</strong><p>{{ check.detail }}</p></div></li></ul></details>
    </template>
  </section>
</template>
<style>
#lc-app .shop-readiness progress { width: 100%; height: 10px; accent-color: #176547; }
#lc-app .shop-readiness .readiness-summary { padding: 16px; margin: 16px 0; border-radius: 12px; background: #f0f7f2; }
#lc-app .shop-readiness .readiness-summary.blocked { background: #fff5e9; border: 1px solid #e6cda4; }
#lc-app .shop-readiness summary { cursor: pointer; padding: 14px 0; font-weight: 600; }
#lc-app .shop-readiness { margin: 16px 0; padding: 18px; background: #fff; border: 1px solid #dce6dc; border-radius: 16px; }
#lc-app .shop-readiness header, #lc-app .shop-readiness li { display: flex; align-items: center; gap: 14px; justify-content: space-between; }
#lc-app .shop-readiness h2 { margin: 0; font-size: 20px; }
#lc-app .shop-readiness p { margin: 6px 0; color: #63756a; font-size: 13px; }
#lc-app .shop-readiness ul { padding: 0; list-style: none; }
#lc-app .shop-readiness li { padding: 12px 0; border-top: 1px solid #edf1ea; }
#lc-app .shop-readiness li > div { flex: 1; }
#lc-app .shop-readiness li > span { font-size: 12px; color: #975218; }
#lc-app .shop-readiness li > span.passed { color: #176547; }
#lc-app .shop-readiness a { white-space: nowrap; font-weight: 650; }
@media(max-width:600px) { #lc-app .shop-readiness header { flex-wrap: wrap; } #lc-app .shop-readiness li { align-items: flex-start; flex-wrap: wrap; } #lc-app .shop-readiness li > div { flex-basis: 65%; } }
</style>
