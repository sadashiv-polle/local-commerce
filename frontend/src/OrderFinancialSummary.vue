<script setup>
import { computed } from 'vue'
const props = defineProps({ order: { type: Object, required: true } })
function parse(value) {
  try { return JSON.parse(value || '{}') || {} } catch { return {} }
}
const snapshot = computed(() => parse(props.order.gateway_snapshot))
const accounting = computed(() => parse(props.order.gateway_accounting_json))
const tax = computed(() => snapshot.value.gst?.amounts)
const settlement = computed(() => accounting.value.settlement)
const currency = value => value == null || value === '' ? 'Not recorded' : new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' }).format(Number(value))
</script>
<template>
  <details class="financial-summary">
    <summary>Order financial breakdown</summary>
    <h4>Original order allocation</h4>
    <p>Saved when the order was placed. These amounts do not represent the final payout after refunds, cancellation compensation or adjustments.</p>
    <dl>
      <dt>Order total</dt><dd>{{ currency(snapshot.amount) }}</dd>
      <template v-if="tax">
        <dt>Items before GST</dt><dd>{{ currency(tax.base) }}</dd>
        <dt>Delivery before GST</dt><dd>{{ currency(tax.delivery) }}</dd>
        <dt>Supply GST</dt><dd>{{ currency(tax.supply_tax) }}</dd>
        <dt>Commission before GST</dt><dd>{{ currency(tax.commission_base) }}</dd>
        <dt>GST on commission</dt><dd>{{ currency(tax.commission_tax) }}</dd>
        <dt>Section 9(5) GST retained</dt><dd>{{ currency(tax.eco_tax) }}</dd>
      </template>
      <template v-else-if="snapshot.settlement_mode !== 'Direct merchant'">
        <dt>Legacy commission allocation</dt><dd>{{ currency(snapshot.commission) }}</dd>
      </template>
      <template v-if="snapshot.settlement_mode !== 'Direct merchant'">
        <dt>Original vendor allocation</dt><dd>{{ currency(snapshot.vendor_amount) }}</dd>
      </template>
      <dt>Recorded refunded amount</dt><dd>{{ currency(order.gateway_refunded_amount) }}</dd>
    </dl>
    <h4>Reconciled bank settlement</h4>
    <template v-if="settlement?.evidence">
      <dl>
        <dt>Gateway charges in this settlement</dt><dd>{{ currency(settlement.evidence.fee) }}</dd>
        <dt>GST on those charges</dt><dd>{{ currency(settlement.evidence.tax) }}</dd>
        <dt>Net bank allocation</dt><dd>{{ currency(settlement.evidence.net) }}</dd>
        <dt>Bank UTR</dt><dd>{{ settlement.evidence.utr }}</dd>
        <dt>Accounting journal</dt><dd>{{ settlement.journal_entry || 'Not linked' }}</dd>
      </dl>
    </template>
    <p v-else>No reconciled bank allocation recorded. Actual gateway charges and the net bank amount are not confirmed here yet.</p>
    <p>Refund requests and their statuses are available under Refunds &amp; accounting entries. Settlement charges shown here cover this allocation, not necessarily all merchant or Easy Split charges.</p>
  </details>
</template>
<style scoped>
.financial-summary { margin-block: 16px; padding: 16px; background: #f6faf7; border: 1px solid #d7e4dc; border-radius: 12px; }
summary { cursor: pointer; font-weight: 650; padding: 8px 0; }
p { color: #53685d; line-height: 1.6; }
dl { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 12px; }
dd { margin: 0; font-weight: 600; text-align: right; overflow-wrap: anywhere; }
@media (max-width: 600px) { dl { grid-template-columns: 1fr; gap: 6px; } dd { text-align: left; margin-bottom: 10px; } }
</style>
