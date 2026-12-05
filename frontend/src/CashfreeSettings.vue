<script setup>
import OrderFinancialSummary from './OrderFinancialSummary.vue'
import AccountingSettings from './AccountingSettings.vue'
import { accountLabel } from './accountLabels.js'
import { onMounted, ref } from 'vue'
import CancellationDashboard from './CancellationDashboard.vue'
import GstSettings from './GstSettings.vue'
import EasySplitManager from './EasySplitManager.vue'
import { call } from './api.js'
import { gatewayDraft, mergeShopDrafts } from './cashfreeDrafts.js'
const showGst = ref(false)
async function toggleGst() { showGst.value = !showGst.value; if (!showGst.value) await run(() => load(), { refresh: false }) }
const data = ref(null), busy = ref(false), error = ref(''), message = ref(''), details = ref({}), credits = ref({})
const fundingForms = ref({}), reimbursements = ref({})
const profile = ref(gatewayDraft({ name: '', environment: 'sandbox' }))
async function load(savedShop = '') {
  const fresh = await call('cashfree.settings')
  fresh.shops = mergeShopDrafts(fresh.shops, data.value?.shops, savedShop)
  data.value = fresh
  for (const order of data.value.orders) {
    order.offerData = JSON.parse(order.gateway_accounting_json || '{}')
    fundingForms.value[order.name] ||= { provider: '', evidence: '', account: '' }
  }
  for (const shop of data.value.shops) shop.cashfree_settlement_mode ||= 'Easy Split'
}
onMounted(async () => { try { await load() } catch (e) { error.value = e.message } })
async function run(action, { savedShop = '', refresh = true, success = 'Updated successfully.' } = {}) {
  if (busy.value) return
  busy.value = true; error.value = ''; message.value = ''
  try { await action(); if (refresh) await load(savedShop); message.value = success }
  catch (e) { error.value = e.message }
  finally { busy.value = false }
}
function edit(row) { profile.value = gatewayDraft(row) }
async function saveProfile() {
  await run(() => call('cashfree.save_profile', { ...profile.value, enabled: Number(profile.value.enabled) }, true))
  profile.value.client_secret = ''; profile.value.client_id = ''
}
function saveShop(shop) {
  const values = Object.fromEntries(Object.entries(shop).filter(([key]) => key.startsWith('cashfree_')))
  values.cashfree_enabled = Number(!!values.cashfree_enabled)
  values.cashfree_auto_reconcile = Number(!!values.cashfree_auto_reconcile)
  return run(() => call('cashfree.save_shop', { shop: shop.name, values }, true), { savedShop: shop.name })
}
async function prepareCredit(order) {
  await run(async () => {
    const result = await call('cashfree.prepare_credit', { order: order.name }, true)
    details.value[order.name] = { credit_note: result.credit_note }
  })
}
function offerAccounts(order) {
  const company = data.value.shops.find(s => s.name === order.shop)?.company
  return data.value.accounts.filter(a => a.company === company && a.root_type === 'Asset' && !['Bank', 'Cash', 'Receivable', 'Payable'].includes(a.account_type))
}
function accounts(shop, type) { return data.value.accounts.filter(a => a.company === shop.company && a.root_type === type && (type !== 'Asset' || a.account_type === 'Bank')) }
</script>
<template>
  <div class="cashfree-settings">
    <p v-if="error" class="lc-notice" role="alert">{{ error }}</p>
    <p v-if="message" role="status">{{ message }}</p>
    <template v-if="data">
      <section class="admin-card">
        <h2>Cashfree gateway</h2>
        <p>Use a separate profile for Sandbox and Production. Keep old profiles for payment history. Disabling a profile stops new checkout sessions; existing payments can still be verified.</p>
        <p><strong>Webhook URL</strong><br><code class="gateway-url">{{ data.webhook_url }}</code></p>
        <div class="button-row"><button v-for="row in data.profiles" :key="row.name" :disabled="busy" @click="edit(row)">{{ row.name }} · {{ row.environment }} · {{ row.enabled ? 'Enabled' : 'Disabled' }}</button></div>
        <form @submit.prevent="saveProfile">
          <fieldset :disabled="busy">
            <div class="form-columns">
              <label>Profile name<input v-model="profile.name" required maxlength="80" placeholder="Cashfree Sandbox"></label>
              <label>Environment<select v-model="profile.environment"><option value="sandbox">Sandbox — test payments</option><option value="production">Production — real payments</option></select></label>
              <label>Client ID<input v-model="profile.client_id" autocomplete="off" placeholder="Leave blank to retain existing ID"></label>
              <label>Client secret<input v-model="profile.client_secret" type="password" autocomplete="new-password" placeholder="Leave blank to retain existing secret"></label>
            </div>
            <label class="check-label"><input v-model="profile.enabled" type="checkbox">Enable profile</label>
            <label class="check-label"><input v-model="profile.marketplace_hold_confirmed" type="checkbox">Cashfree is configured with no static vendor splits, merchant-borne gateway fees, and a split window covering delivery</label>
            <label class="check-label"><input v-model="profile.marketplace_policy_enabled" type="checkbox">Enable marketplace cancellation policy for new orders (7% commission)</label>
            <p>Confirm these settings with Cashfree first. Vendor splits are sent only after delivery; cancellation compensation is handled separately. Existing orders retain their original policy.</p>
            <button class="lc-primary">Save gateway</button>
          </fieldset>
        </form>
      </section>
      <section class="admin-card"><h2>Commission &amp; GST setup</h2><p>Set vendor commission and GST separately, and preview the vendor split here. Save each section before returning to payment settings. Settings apply to new orders.</p><button type="button" :disabled="busy" @click="toggleGst">{{ showGst ? 'Close GST setup and refresh payment settings' : 'Open commission & GST setup' }}</button><GstSettings v-if="showGst" /></section>
      <CancellationDashboard />
      <EasySplitManager :profiles="data.profiles" />
      <section v-for="shop in data.shops" :key="shop.name" class="admin-card">
        <h3>{{ shop.shop_name }}</h3><p>{{ shop.company }}</p>
        <form @submit.prevent="saveShop(shop)">
          <fieldset :disabled="busy">
            <label class="check-label"><input v-model="shop.cashfree_enabled" type="checkbox">Offer Cashfree at checkout</label>
            <div class="form-columns">
              <label>Gateway profile<select v-model="shop.cashfree_gateway"><option value="">Select profile</option><option v-for="row in data.profiles" :key="row.name">{{ row.name }}</option></select></label>
              <label>Receive payments into<select v-model="shop.cashfree_settlement_mode"><option value="Direct merchant">Main merchant account — my own shop</option><option value="Easy Split">Vendor account — Easy Split</option></select></label>
              <label v-if="shop.cashfree_settlement_mode === 'Easy Split'">Easy Split vendor ID<input v-model="shop.cashfree_vendor_id" placeholder="Approved vendor ID from Cashfree"></label>
              <label v-if="shop.cashfree_settlement_mode === 'Easy Split' && !shop.gst_enabled">Legacy commission type<select v-model="shop.cashfree_commission_type"><option>Percentage</option><option>Fixed</option></select></label>
              <label v-if="shop.cashfree_settlement_mode === 'Easy Split' && !shop.gst_enabled">Legacy commission<input v-model.number="shop.cashfree_commission" type="number" min="0" step="0.01"></label>
            </div>
            <AccountingSettings :values="shop" :accounts="data.accounts" :fields="[['cashfree_clearing_account', 'Cashfree clearing'], ...(shop.cashfree_settlement_mode === 'Easy Split' ? [['cashfree_commission_account', 'Commission expense']] : []), ['cashfree_bank_account', 'Settlement receiving bank'], ['cashfree_fee_account', 'Gateway charges'], ['cashfree_fee_tax_account', 'GST on gateway charges'], ['cashfree_mode_of_payment', 'Mode of payment']]">
              <div class="form-columns">
              <label>Cashfree clearing account<select v-model="shop.cashfree_clearing_account"><option value="">Select asset account</option><option v-for="account in accounts(shop, 'Asset')" :key="account.name" :value="account.name">{{ accountLabel(account) }}</option></select></label>
              <label v-if="shop.cashfree_settlement_mode === 'Easy Split'">Commission expense account<select v-model="shop.cashfree_commission_account"><option value="">Select expense account</option><option v-for="account in accounts(shop, 'Expense')" :key="account.name" :value="account.name">{{ accountLabel(account) }}</option></select></label>
              <label>Settlement receiving bank<select v-model="shop.cashfree_bank_account"><option value="">Select actual bank account</option><option v-for="account in accounts(shop, 'Asset').filter(a => a.name !== shop.cashfree_clearing_account)" :key="account.name" :value="account.name">{{ accountLabel(account) }}</option></select></label>
              <label>Gateway fee expense<select v-model="shop.cashfree_fee_account"><option value="">Select expense account</option><option v-for="account in accounts(shop, 'Expense')" :key="account.name" :value="account.name">{{ accountLabel(account) }}</option></select></label>
              <label>Gateway fee tax expense<select v-model="shop.cashfree_fee_tax_account"><option value="">Select expense account</option><option v-for="account in accounts(shop, 'Expense')" :key="account.name" :value="account.name">{{ accountLabel(account) }}</option></select></label>
              <label>Mode of Payment<select v-model="shop.cashfree_mode_of_payment"><option value="">Select bank payment mode</option><option v-for="mode in data.modes" :key="mode">{{ mode }}</option></select></label>
              </div>
            </AccountingSettings>
            <p v-if="shop.gst_enabled">This shop uses the separate commission and GST model. Edit it in Commission &amp; GST setup above. Vendor payouts exclude retained commission and Section 9(5) GST; gateway fees must be merchant-borne.</p><p v-else-if="shop.cashfree_settlement_mode === 'Easy Split'">Commission applies to the full order total, including delivery and taxes. The remainder goes to this vendor. Changes apply to new orders only. Complete vendor onboarding and KYC in Cashfree before enabling.</p>
            <p v-else>Payments use the merchant account linked to the selected gateway profile. No vendor ID or marketplace commission is needed. Cashfree fees still apply in production. Changes apply to new orders only.</p>
            <label class="check-label"><input v-model="shop.cashfree_auto_reconcile" type="checkbox">Automatically reconcile paid orders and bank settlements every hour</label><button class="lc-primary">Save shop payment settings</button>
            <p>Save your choices before checking vendor status.</p>
            <button v-if="shop.cashfree_settlement_mode === 'Easy Split'" type="button" @click="run(async () => { details[shop.name] = await call('cashfree.vendor_status', { shop: shop.name }, true) }, { refresh: false, success: 'Vendor status checked using saved shop settings.' })">Check vendor status</button><pre v-if="details[shop.name] && shop.cashfree_settlement_mode === 'Easy Split'">{{ details[shop.name] }}</pre>
          </fieldset>
        </form>
      </section>
      <section class="admin-card">
        <h2>Recent Cashfree payments</h2>
        <p>Verified settlements create a bank journal for the order amount and provider charges. Fee tax is expensed; no input tax credit is claimed automatically. Match the journal against your bank statement in ERPNext. Existing manual postings must be reviewed before enabling automatic reconciliation.</p>
        <article v-for="order in data.orders" :key="order.name" class="order-rating">
          <RouterLink :to="{ path: '/admin/orders', query: { shop: order.shop } }">{{ order.gateway_order_id }}</RouterLink>
          <p>{{ order.payment_status }} · {{ order.status }}</p><p v-if="order.gateway_accounting_error">{{ order.gateway_accounting_error }}</p><p v-if="order.gateway_settlement_error">{{ order.gateway_settlement_error }}</p>
          <OrderFinancialSummary :order="order" />
          <section v-if="Number(order.offerData.payment_evidence?.discount_amount) > 0" class="offer-review">
            <h3>Checkout offer reconciliation</h3>
            <p>Order value: ₹{{ order.offerData.payment_evidence.order_amount }} · Customer paid: ₹{{ order.offerData.payment_evidence.payment_amount }} · Offer discount: ₹{{ order.offerData.payment_evidence.discount_amount }}</p>
            <p>Offer IDs: {{ order.offerData.payment_evidence.offers.map(o => o.offer_id).join(', ') }}</p>
            <p><strong>{{ order.offerData.offer_reimbursement ? 'Reimbursement journal linked' : 'Reimbursement unconfirmed' }}</strong> · {{ order.offerData.offer_funding?.provider || 'Funder unknown' }}</p>
            <p>The discount is separate from commission. Do not treat it as earned margin or reduce a vendor payout without confirming the funding agreement.</p>
            <button :disabled="busy" @click="run(async () => { details[order.name] = await call('cashfree.check_offer_settlement', { order: order.name }, true) })">Check offer settlement evidence</button>
            <details v-if="!order.payment_entry && order.status !== 'Cancelled'">
              <summary>Record confirmed third-party funding</summary>
              <p>For direct merchant orders without marketplace GST only. Confirm the funder's written agreement before creating a receivable. Unknown funding remains under review.</p>
              <label>Confirmed funder<input v-model="fundingForms[order.name].provider" maxlength="140" placeholder="Bank or offer provider"></label>
              <label>Funding agreement / support reference<textarea v-model="fundingForms[order.name].evidence" maxlength="1000"></textarea></label>
              <label>Separate offer receivable account<select v-model="fundingForms[order.name].account"><option value="">Select account</option><option v-for="account in offerAccounts(order)" :key="account.name" :value="account.name">{{ accountLabel(account) }}</option></select></label>
              <button :disabled="busy" @click="run(() => call('cashfree.approve_offer_funding', { order: order.name, ...fundingForms[order.name] }, true))">Confirm documented funding</button>
              <p>Then select Retry verification to post the customer payment and offer receivable separately.</p>
            </details>
            <details v-if="order.payment_entry && order.offerData.offer_funding">
              <summary>Link received reimbursement</summary>
              <p>Create a dedicated submitted journal in ERPNext: debit the actual bank, credit the offer receivable, enter the bank reference, and include this LC Order ID in remarks: {{ order.name }}. Partial payments and combined settlements require manual allocation review.</p>
              <label>Submitted reimbursement journal<input v-model="reimbursements[order.name]" placeholder="ACC-JV-…"></label>
              <button :disabled="busy" @click="run(() => call('cashfree.link_offer_reimbursement', { order: order.name, journal: reimbursements[order.name] }, true))">Validate and link reimbursement</button>
            </details>
          </section>
          <button :disabled="busy" @click="run(() => call('cashfree.verify', { order: order.name }, true))">Retry verification</button>
          <button :disabled="busy" @click="run(async () => { details[order.name] = await call('cashfree.settlements', { order: order.name }, true) })">Refunds & accounting entries</button>
          <button :disabled="busy" @click="run(async () => { details[order.name] = await call('cashfree.reconcile_settlement', { order: order.name }, true) })">Reconcile bank settlement</button>
          <button v-if="order.sales_invoice" :disabled="busy" @click="prepareCredit(order)">Prepare partial refund credit note</button><p v-if="details[order.name]?.credit_note"><a :href="'/app/sales-invoice/' + encodeURIComponent(details[order.name].credit_note)" target="_blank" rel="noopener">Edit credit note in ERPNext ↗</a> — choose the returned items and charges, then submit. This does not put goods back in stock.</p>
          <div v-for="refund in details[order.name]?.refunds || []" :key="refund.cf_refund_id">
            <template v-if="refund.refund_status === 'SUCCESS'">
              <p>Refund {{ refund.cf_refund_id }} · ₹{{ refund.refund_amount }}</p>
              <label>Submitted credit note<input v-model="credits[refund.cf_refund_id]" placeholder="ACC-SINV-…"></label>
              <button :disabled="busy || !credits[refund.cf_refund_id]" @click="run(() => call('cashfree.link_refund_credit', { order: order.name, refund_id: refund.cf_refund_id, credit_note: credits[refund.cf_refund_id] }, true))">Link credit note</button>
              <small>After linking, select Retry verification to post the refund payment.</small>
            </template>
          </div><pre v-if="details[order.name]">{{ details[order.name] }}</pre>
        </article>
      </section>
    </template>
  </div>
</template>
<style scoped>
.cashfree-settings { display: grid; gap: 20px; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; }
.gateway-url { overflow-wrap: anywhere; }
fieldset { border: 0; padding: 0; min-width: 0; }
label { display: block; }
</style>
