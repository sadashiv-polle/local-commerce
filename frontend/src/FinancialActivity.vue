<script setup>
import { displayTime } from './display-time.js'
defineProps({ activity: { type: Object, required: true }, showOperations: Boolean })
function parsed(value) {
  try { return JSON.parse(value || '{}') } catch { return { note: 'Saved details could not be decoded.' } }
}
</script>
<template>
  <section class="financial-activity" aria-label="Financial activity">
    <h4>Payment &amp; settlement timeline</h4>
    <p>Events are recorded by the backend. A submitted instruction is not confirmation of a bank credit.</p>
    <p v-if="!activity.events?.length">No financial events recorded yet.</p>
    <ol><li v-for="(entry, index) in activity.events || []" :key="entry.name || index"><small>{{ displayTime(entry.creation) }}</small><strong>{{ entry.event_type }}</strong><details><summary>Event details</summary><pre>{{ parsed(entry.data_json) }}</pre></details></li></ol>
    <h4 v-if="showOperations">Provider instructions</h4>
    <p v-if="showOperations && !activity.operations?.length">No provider instructions recorded yet.</p>
    <article v-for="op in activity.operations || []" :key="op.name">
      <header><strong>{{ op.kind }}</strong><span :class="{ attention: ['Failed', 'Unconfirmed'].includes(op.status) }">{{ op.status }}</span></header>
      <small>Reference: {{ op.name }}</small>
      <p v-if="op.status === 'Unconfirmed'">The result is not confirmed. Check the existing instruction before retrying.</p>
      <details><summary>Request &amp; provider response</summary><pre>{{ parsed(op.payload_json) }}</pre><pre v-if="op.response_json">{{ parsed(op.response_json) }}</pre></details>
      <slot :operation="op" />
    </article>
  </section>
</template>
<style scoped>
.financial-activity { margin-top: 18px; }
ol { list-style: none; padding-left: 16px; border-left: 2px solid #c6ddcf; }
li { padding: 12px 16px; }
li > strong, li > small { display: block; margin-bottom: 6px; }
article { padding: 16px; margin-block: 12px; background: white; border: 1px solid #d7e4dc; border-radius: 12px; }
header { display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-bottom: 8px; }
header span { background: #eaf3ed; padding: 4px 10px; border-radius: 20px; }
header span.attention { background: #fff1de; color: #854b13; }
summary { padding: 12px 0; cursor: pointer; }
pre { max-height: 300px; overflow: auto; white-space: pre-wrap; overflow-wrap: anywhere; }
p { line-height: 1.6; }
</style>
