<script setup>
import { computed } from 'vue'
import { accountLabel } from './accountLabels.js'
const props = defineProps({
  values: { type: Object, required: true },
  accounts: { type: Array, required: true },
  fields: { type: Array, required: true },
})
const missing = computed(() => props.fields.filter(([key]) => !props.values[key]).length)
function label(key) {
  const value = props.values[key]
  return value ? accountLabel(props.accounts.find(a => a.name === value) || { name: value }) : 'Not selected'
}
</script>
<template>
  <section class="accounting-settings">
    <h4>Accounting assignments</h4>
    <p>Current selections in this form. Automatically assigned accounts can be kept; save the form after making changes.</p>
    <p v-if="missing" class="accounting-missing" role="status">{{ missing }} selection{{ missing === 1 ? '' : 's' }} missing. Open Advanced accounting settings to review what applies to this shop.</p>
    <dl><template v-for="[key, title] in fields" :key="key"><dt>{{ title }}</dt><dd :class="{ 'accounting-missing': !values[key] }">{{ label(key) }}</dd></template></dl>
    <details>
      <summary>Advanced accounting settings</summary>
      <p>Choose replacement ledgers or complete missing assignments below. Changes are applied when you save this form.</p>
      <slot />
    </details>
  </section>
</template>
<style scoped>
.accounting-settings { margin-block: 22px; padding: 20px; background: #f6faf7; border: 1px solid #d7e4dc; border-radius: 14px; }
.accounting-settings h4 { margin: 0; }
.accounting-settings p { line-height: 1.6; color: #53685d; }
.accounting-settings dl { display: grid; grid-template-columns: minmax(140px, .7fr) minmax(0, 1.3fr); gap: 12px 20px; }
.accounting-settings dd { margin: 0; overflow-wrap: anywhere; font-weight: 600; }
.accounting-settings .accounting-missing { color: #8a4b14; }
.accounting-settings summary { cursor: pointer; padding: 14px 0; font-weight: 650; }
.accounting-settings summary:focus-visible { outline: 3px solid #267f6d; outline-offset: 3px; }
@media (max-width: 680px) {
  .accounting-settings dl { grid-template-columns: minmax(0, 1fr); gap: 5px; }
  .accounting-settings dd { margin-bottom: 10px; }
}
</style>
