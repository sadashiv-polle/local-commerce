<script setup>
import { acceptanceBlock, requestedOrderMessage } from './orderAcceptance.js'
import CheckoutSummary from './CheckoutSummary.vue'
import RefundTimeline from './RefundTimeline.vue'
import CancellationRequest from './CancellationRequest.vue'
import ReturnRequest from './ReturnRequest.vue'
import { displayTime } from './display-time.js'
import LocationFreshness from './LocationFreshness.vue'
import GatewayPayment from './GatewayPayment.vue'
import ManualUpiPayment from './ManualUpiPayment.vue'
import OrderReference from './OrderReference.vue'
import { computed, inject, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { writeCart } from './cart.js'
import AuthChoices from './AuthChoices.vue'
import { call } from './api.js'
import { reconcileOrders } from './orderUpdates.js'
import MapView from './MapView.vue'

const session = inject('session'), router = useRouter(), route = useRoute()
const reorderDialog = ref(null), reorder = ref(null), reorderBusy = ref(false), reorderError = ref('')
async function reviewReorder(order) {
  reorderBusy.value = true; error.value = ''; reorderError.value = ''
  try {
    reorder.value = await call('orders.reorder_preview', { order: order.name })
    await nextTick()
    reorderDialog.value.showModal()
  } catch (e) { error.value = e.message }
  finally { reorderBusy.value = false }
}
function confirmReorder() {
  try {
    if (sessionStorage.getItem(`lc-delivery:${session.value.user}:${reorder.value.shop}`)) {
      reorderError.value = 'Your last order request is not confirmed. Open this shop and resolve it before replacing your cart.'
      return
    }
    const cart = Object.fromEntries(reorder.value.items.map(item => [item.item, item]))
    writeCart(localStorage, reorder.value.shop, cart)
    reorderDialog.value.close()
    router.push({ name: 'customer-shop', params: { shop: reorder.value.shop }, query: { cart: '1' } })
  } catch { reorderError.value = 'Your cart could not be saved. Please try again.' }
}
const props = defineProps({ shop: { type: String, default: '' }, editable: Boolean })
const deliveryTab = computed(() => route.query.order_type === 'scheduled' ? 'Scheduled' : 'Normal')
const statusTabs = ['All', 'Requested', 'Accepted', 'Preparing', 'Ready', 'Picked Up', 'Out for Delivery', 'Delivered']
const activeStatus = computed(() => statusTabs.includes(route.query.status) ? route.query.status : 'All')
const customerTab = computed(() => ['delivered', 'attention', 'cancelled'].includes(route.query.view) ? route.query.view : 'pending')
const customerTotal = ref(0)
const customerCounts = ref({ pending: 0, delivered: 0, attention: 0, cancelled: 0 })
const customerStatuses = computed(() => customerTab.value === 'delivered' ? ['All', 'Delivered'] : customerTab.value === 'cancelled' ? ['All', 'Cancelled'] : statusTabs.filter(status => status !== 'Delivered'))
const customerStatus = computed(() => customerStatuses.value.includes(route.query.filter) ? route.query.filter : 'All')
const searchText = ref(typeof route.query.search === 'string' ? route.query.search : '')
const customerSearch = computed(() => typeof route.query.search === 'string' ? route.query.search : '')
function applyCustomerFilters(status = customerStatus.value, search = searchText.value) {
  const query = { ...route.query }
  if (status === 'All') delete query.filter
  else query.filter = status
  if (search.trim()) query.search = search.trim()
  else delete query.search
  router.replace({ query })
}
function needsPaymentReview(order) {
  return ['Failed', 'Payment Rejected', 'Refunded'].includes(order.payment_status) || order.accounting_pending || (order.status === 'Cancelled' && ['Paid', 'Reconciled', 'Awaiting Verification'].includes(order.payment_status))
}
const visibleOrders = computed(() => route.query.order || !props.shop || activeStatus.value === 'All' ? orders.value : orders.value.filter(order => order.status === activeStatus.value))
function selectCustomerTab(view) {
  if (busy.value || view === customerTab.value) return
  const query = { ...route.query, view }
  delete query.filter
  router.replace({ query })
}
function statusCount(status) { return status === 'All' ? orders.value.length : orders.value.filter(order => order.status === status).length }
const workflowSummary = computed(() => [
  { label: 'New', status: 'Requested', hint: 'Need a response' },
  { label: 'Preparing', status: 'Preparing', hint: 'Being packed' },
  { label: 'Ready', status: 'Ready', hint: 'Awaiting pickup' },
  { label: 'On delivery', status: 'Out for Delivery', hint: 'With customers' },
  { label: 'Delivered', status: 'Delivered', hint: 'Completed' },
])
function selectStatus(status) {
  if (busy.value || status === activeStatus.value) return
  const query = { ...route.query }
  if (status === 'All') delete query.status
  else query.status = status
  router.replace({ query })
}
function selectDeliveryTab(mode) {
  if (busy.value || mode === deliveryTab.value) return
  router.replace({ query: { ...route.query, order_type: mode.toLowerCase() } })
}
const orders = ref([]), drivers = ref([]), selectedDrivers = ref({}), start = ref(0)
const ratingForms = ref({}), ratingBusy = ref({})
const error = ref(''), loading = ref(false), busy = ref(false), reasons = ref({})
const routes = ref({}), routeErrors = ref({})
const routeRequests = new Set()
const next = { Requested: 'Accepted', Accepted: 'Preparing', Preparing: 'Ready' }
const nextLabel = { Requested: 'Accept order', Accepted: 'Start preparing', Preparing: 'Mark ready' }
const cancellable = new Set(['Requested', 'Accepted', 'Preparing', 'Ready'])
const steps = ['Requested', 'Accepted', 'Preparing', 'Ready', 'Picked Up', 'Out for Delivery', 'Delivered']
let generation = 0
let refreshTimer
let backgroundLoading = false

function money(value, currency) { return new Intl.NumberFormat(undefined, { style: 'currency', currency }).format(value) }
function deliveryEstimate(order) {
  if (order.status === 'Delivered') return 'Delivered'
  if (order.status === 'Cancelled') return 'Cancelled'
  if (order.status === 'Out for Delivery' && order.arrived_at) return 'Your delivery person has arrived — please meet them'
  if (order.status === 'Out for Delivery') return 'Arriving soon — follow the live map below'
  if (order.status === 'Picked Up') return 'On the way to your address'
  if (order.status === 'Ready') return order.delivery_user ? 'Ready for pickup — delivery person assigned' : 'Ready — waiting for delivery assignment'
  if (order.status === 'Preparing') return 'The shop is preparing your order'
  if (order.status === 'Accepted') return 'Confirmed by the shop'
  return requestedOrderMessage(order)
}
function supportNumber(phone) {
  const digits = String(phone || '').replace(/\D/g, '')
  return digits.length === 10 ? `91${digits}` : digits
}
function shopSupportMessage(order) {
  return `Hello ${order.shop_name}, I need help with order ${order.name.slice(0, 8).toUpperCase()}.`
}
function mapPoints(order) {
  const points = []
  if (order.shop_location) points.push({ ...order.shop_location, kind: 'shop', label: order.shop_name })
  if (order.destination_location) points.push({ ...order.destination_location, kind: 'customer', label: order.recipient })
  if (order.driver_location) points.push({ ...order.driver_location, kind: 'rider', label: order.delivery_name || 'Rider' })
  return points
}
async function ensureRoute(order) {
  if (!['Picked Up', 'Out for Delivery'].includes(order.status) || routes.value[order.name] || routeErrors.value[order.name] || routeRequests.has(order.name)) return
  routeRequests.add(order.name)
  try {
    const result = await call('orders.delivery_route', { order: order.name })
    routes.value = { ...routes.value, [order.name]: result }
  } catch (e) { routeErrors.value = { ...routeErrors.value, [order.name]: e.message } }
  finally { routeRequests.delete(order.name) }
}
function loadRoutes(rows) { for (const order of rows) ensureRoute(order) }
async function load(delta = 0, { background = false } = {}) {
  if (session.value.user === 'Guest') return
  if (background && (backgroundLoading || loading.value || busy.value)) return
  const current = ++generation
  if (background) backgroundLoading = true
  else {
    start.value = Math.max(0, start.value + delta); loading.value = true; error.value = ''
  }
  try {
    const focusedOrder = typeof route.query.order === 'string' ? route.query.order : ''
    const requests = [focusedOrder ? call('orders.detail', { order: focusedOrder }).then(order => [order]) : call('orders.list_orders', { ...(props.shop ? { shop: props.shop, delivery_mode: deliveryTab.value } : { customer_view: customerTab.value, status: customerStatus.value === 'All' ? '' : customerStatus.value, search: customerSearch.value }), start: start.value })]
    if (props.shop && props.editable) requests.push(call('orders.drivers', { shop: props.shop }))
    const [response, availableDrivers = []] = await Promise.all(requests)
    const result = !props.shop && !focusedOrder ? response.orders : response
    if (current === generation) {
      if (!props.shop && !focusedOrder) { customerCounts.value = response.counts; customerTotal.value = response.total }
      orders.value = reconcileOrders(orders.value, props.shop ? result.filter(order => order.shop === props.shop) : result)
      loadRoutes(result)
      drivers.value = availableDrivers
      if (!background) selectedDrivers.value = Object.fromEntries(result.map(order => [order.name, order.delivery_user || '']))
    }
  } catch (e) { if (current === generation && !background) error.value = e.message }
  finally {
    if (background) backgroundLoading = false
    if (current === generation && !background) loading.value = false
  }
}
async function change(order, target) {
  busy.value = true; error.value = ''
  try { await call('orders.change', { order: order.name, target, reason: reasons.value[order.name] || '' }, true); await load() }
  catch (e) { error.value = e.message }
  finally { busy.value = false }
}
async function repack(order) {
  if (!window.confirm('Confirm you will repack this order with fresh stock. Expired reservations will be replaced only if sufficient fresh stock is available.')) return
  busy.value = true; error.value = ''
  try {
    const result = await call('orders.repack', { order: order.name }, true)
    await load()
    window.alert(result.changed ? 'Fresh stock reserved. Repack the items before marking ready.' : 'The current reservations are still valid. No stock change was needed.')
  } catch (e) { error.value = e.message } finally { busy.value = false }
}
const assignmentHistory = ref({})
async function showAssignmentHistory(order) {
  try { assignmentHistory.value[order.name] = await call('orders.assignment_history', { order: order.name }) }
  catch (e) { error.value = e.message }
}
async function unassign(order) {
  if (busy.value || !window.confirm('Remove the rider from this order? It will wait for a new assignment.')) return
  busy.value = true; error.value = ''
  try { await call('orders.assign_driver', { order: order.name, delivery_user: '' }, true); await load(); await showAssignmentHistory(order) }
  catch (e) { error.value = e.message }
  finally { busy.value = false }
}
async function assign(order) {
  const deliveryUser = selectedDrivers.value[order.name]
  if (!deliveryUser) return
  busy.value = true; error.value = ''
  try { await call('orders.assign_driver', { order: order.name, delivery_user: deliveryUser }, true); await load(); await showAssignmentHistory(order) }
  catch (e) { error.value = e.message }
  finally { busy.value = false }
}
function ratingForm(order) {
  if (!ratingForms.value[order.name]) ratingForms.value[order.name] = { shop: 5, products: 5, delivery: 5, comment: '' }
  return ratingForms.value[order.name]
}
async function submitRating(order) {
  const form = ratingForm(order)
  ratingBusy.value = { ...ratingBusy.value, [order.name]: true }; error.value = ''
  try {
    await call('orders.submit_rating', { order: order.name, shop_rating: form.shop, product_rating: form.products, delivery_rating: form.delivery, comment: form.comment }, true)
    await load()
  } catch (e) { error.value = e.message }
  finally { ratingBusy.value = { ...ratingBusy.value, [order.name]: false } }
}
function refreshOrders() { load(0, { background: true }) }
function paymentStarted() {
  const query = { ...route.query }
  delete query.pay
  router.replace({ query })
}
watch(customerSearch, value => { searchText.value = value })
watch([() => props.shop, () => props.shop ? deliveryTab.value : customerTab.value, () => props.shop ? null : customerStatus.value, () => props.shop ? null : customerSearch.value, () => route.query.order], () => { start.value = 0; orders.value = []; load() }, { immediate: true })
onMounted(() => {
  window.addEventListener('lc-orders-change', refreshOrders)
  refreshTimer = window.setInterval(() => { if (!props.shop && !document.hidden && orders.value.some(order => !['Delivered', 'Cancelled'].includes(order.status))) refreshOrders() }, 10000)
})
onBeforeUnmount(() => {
  generation++ // Ignore responses that finish after leaving this screen.
  window.removeEventListener('lc-orders-change', refreshOrders)
  window.clearInterval(refreshTimer)
})
</script>

<template>
  <AuthChoices v-if="session.user === 'Guest'" />
  <section v-else class="orders-page">
    <div class="inventory-heading"><div><span class="eyebrow">DELIVERY ORDERS</span><h2>{{ shop ? 'Your orders' : 'My orders' }}</h2><p>{{ shop ? 'Prepare each order, assign a rider, and follow it through delivery.' : 'Track every step from shop confirmation to delivery.' }}</p></div><button :disabled="loading || busy" @click="load()">Refresh orders</button></div>
    <div v-if="shop" class="shop-order-tabs" role="group" aria-label="Delivery booking type">
      <button v-for="mode in ['Normal', 'Scheduled']" :key="mode" type="button" :class="{ active: deliveryTab === mode }" :aria-pressed="deliveryTab === mode" :disabled="busy" @click="selectDeliveryTab(mode)"><strong>{{ mode }} orders</strong><small>{{ mode === 'Normal' ? 'Individual deliveries' : 'Time slots & delivery batches' }}</small></button>
    </div>
    <div v-if="!shop && !route.query.order" class="shop-order-tabs customer-order-tabs" role="group" aria-label="My order delivery status">
      <button type="button" :class="{ active: customerTab === 'pending' }" :aria-pressed="customerTab === 'pending'" :disabled="busy" @click="selectCustomerTab('pending')"><strong>Not delivered <span>{{ customerCounts.pending }}</span></strong><small>New & ongoing orders</small></button>
      <button type="button" :class="{ active: customerTab === 'delivered' }" :aria-pressed="customerTab === 'delivered'" :disabled="busy" @click="selectCustomerTab('delivered')"><strong>Delivered <span>{{ customerCounts.delivered }}</span></strong><small>Completed orders · buy again & rate</small></button>
      <button type="button" :class="{ active: customerTab === 'attention' }" :aria-pressed="customerTab === 'attention'" :disabled="busy" @click="selectCustomerTab('attention')"><strong>Needs attention <span>{{ customerCounts.attention }}</span></strong><small>Payment issues to check</small></button>
      <button type="button" class="cancelled-tab" :class="{ active: customerTab === 'cancelled' }" :aria-pressed="customerTab === 'cancelled'" :disabled="busy" @click="selectCustomerTab('cancelled')"><strong>Cancelled <span>{{ customerCounts.cancelled }}</span></strong><small>Cancelled order history</small></button>
    </div>
    <form v-if="!shop && !route.query.order" class="customer-order-filters" @submit.prevent="applyCustomerFilters()">
      <label>Search orders<input v-model="searchText" type="search" maxlength="100" placeholder="Order ID, shop or product"></label>
      <label>Order status<select :value="customerStatus" :disabled="busy" @change="applyCustomerFilters($event.target.value, customerSearch)"><option v-for="status in customerStatuses" :key="status" :value="status">{{ status === 'All' ? 'All statuses' : status === 'Requested' ? 'Ordered / awaiting confirmation' : status }}</option></select></label>
      <button type="submit" :disabled="busy || loading">Search</button><button v-if="customerSearch || customerStatus !== 'All'" type="button" :disabled="busy" @click="searchText = ''; applyCustomerFilters('All', '')">Clear filters</button>
    </form>
    <p v-if="!shop && !route.query.order && (customerSearch || customerStatus !== 'All')" class="muted" role="status">{{ customerTotal }} matching orders · tab totals include all your orders</p>
    <div v-if="shop && !route.query.order" class="owner-workflow-summary" aria-label="Order workflow summary">
      <button v-for="card in workflowSummary" :key="card.status" type="button" :class="{ active: activeStatus === card.status }" :disabled="busy" @click="selectStatus(card.status)">
        <small>{{ card.label }}</small><strong>{{ statusCount(card.status) }}</strong><span>{{ card.hint }}</span>
      </button>
    </div>
    <div v-if="shop && !route.query.order" class="order-status-tabs" role="tablist" aria-label="Order status">
      <button v-for="status in statusTabs" :key="status" type="button" role="tab" :class="{ active: activeStatus === status }" :aria-selected="activeStatus === status" @click="selectStatus(status)"><span>{{ status }}</span><b>{{ statusCount(status) }}</b></button>
    </div>
    <template v-if="shop && deliveryTab === 'Scheduled'"><slot name="batches" :refresh="load" /><p class="muted">Accept each request below, then manage preparation and dispatch together using the batch controls.</p></template>
    <p v-if="error" class="lc-notice" role="alert">{{ error }}</p>
    <p v-if="loading && !orders.length" role="status">Loading orders…</p>
    <p v-else-if="!visibleOrders.length" class="lc-empty">{{ shop ? `No ${activeStatus === 'All' ? deliveryTab.toLowerCase() : activeStatus.toLowerCase()} orders yet.` : route.query.order ? 'Order unavailable.' : customerSearch || customerStatus !== 'All' ? 'No matching orders in this tab. Try another tab or clear the filters.' : customerTab === 'cancelled' ? 'No cancelled orders.' : customerTab === 'attention' ? 'No orders need attention.' : customerTab === 'delivered' ? 'Your delivered orders will appear here.' : 'No undelivered orders. Browse your local shops to place an order.' }}</p>
    <article v-for="order in visibleOrders" :key="order.name" class="order-card" :class="{ 'customer-order-cancelled': !shop && order.status === 'Cancelled' }">
      <OrderReference :order-id="order.name" />
      <section v-if="shop && editable && next[order.status]" class="order-next-action" aria-label="Next order action">
        <div><strong>{{ order.status }} → {{ next[order.status] }}</strong><p v-if="acceptanceBlock(order)" role="status">{{ acceptanceBlock(order) }}</p><p v-else>{{ order.status === 'Requested' ? 'Review the items and confirm this order.' : order.status === 'Accepted' ? 'Start only when you are ready to prepare the order.' : 'Confirm the order is packed and ready for pickup.' }}</p></div>
        <button type="button" class="lc-primary" :disabled="busy || !!acceptanceBlock(order)" @click="change(order, next[order.status])">{{ busy ? 'Updating…' : nextLabel[order.status] }}</button>
      </section>
      <RefundTimeline :rows="order.refund_tracking || []" :refunded="order.refunded_amount || 0" :payment-status="order.payment_status" />
      <CancellationRequest v-if="order.cancellation" :order="order" @updated="load" />
      <ReturnRequest :order="order" :customer="!shop" :reviewer="!!shop && editable" @updated="load" />
      <section v-if="!shop && needsPaymentReview(order)" class="payment-review-help" aria-label="Payment help"><strong>Payment needs review</strong><p v-if="order.payment_method === 'Cashfree' && order.payment_status !== 'Refunded'">Use “Refresh payment status” below to check for an update.</p><p>If your bank shows a debit and the order still shows failed, cancelled or unconfirmed, contact the shop with this order ID and your transaction reference before paying again.</p><p v-if="order.payment_status === 'Refunded'">This order is marked refunded. Check your bank statement and contact the shop if the credit has not arrived.</p><a v-if="supportNumber(order.shop_support_phone)" :href="`tel:${order.shop_support_phone}`">Call shop to check payment</a><p v-else>Share the order ID above with the shop owner to check the payment.</p></section>
      <div class="workspace-heading"><div><span class="eyebrow">{{ order.shop_name }}</span><h3>{{ order.recipient }}</h3><small>{{ displayTime(order.created) }}</small></div><span class="status-pill">{{ order.status }}</span></div>
      <p v-if="order.scheduled_period" class="lc-notice">Scheduled · {{ order.scheduled_period.title }} · {{ displayTime(order.scheduled_period.delivery_start) }} – {{ displayTime(order.scheduled_period.delivery_end) }} · Free delivery</p><div class="delivery-progress" :aria-label="`Order status: ${order.status}`"><span v-for="step in steps" :key="step" :class="{ complete: steps.indexOf(step) <= steps.indexOf(order.status) }">{{ step }}</span></div><div v-if="!shop" class="customer-tracking-summary"><span class="tracking-status-dot" aria-hidden="true"></span><div><small>DELIVERY UPDATE · ORDER {{ order.name.slice(0, 8).toUpperCase() }}</small><strong>{{ deliveryEstimate(order) }}</strong></div><span v-if="order.delivery_name" class="tracking-rider">{{ order.delivery_name }}</span></div>
      <ul v-if="shop || !order.bill"><li v-for="(item, index) in order.items" :key="index">{{ item.quantity }} {{ item.uom }} · {{ item.name }} <strong>{{ money(item.amount, order.currency) }}</strong><small v-if="order.selling_lines?.[index]?.option_id" class="order-option-summary">{{ order.selling_lines[index].label }} × {{ order.selling_lines[index].packs }} · {{ order.selling_lines[index].billing === 'Pack' ? `${order.selling_lines[index].stock_quantity} pieces` : order.selling_lines[index].preweighed ? `Pack weight ${order.selling_lines[index].actual_weight} kg` : order.selling_lines[index].actual_weight == null ? `Estimated stock weight ${order.selling_lines[index].estimated_weight} kg` : `Actual packed weight ${order.selling_lines[index].actual_weight} kg` }}</small></li></ul>
      <p v-if="shop || !order.bill"><strong>{{ order.estimated ? 'Estimated total' : 'Order total' }} {{ money(order.total, order.currency) }}</strong><br><small>Includes {{ money(order.taxes_and_charges, order.currency) }} in configured taxes and delivery charges.</small></p>
      <CheckoutSummary v-if="!shop && order.bill" :address="order.address" :items="order.items" :selling-lines="order.selling_lines || []" :currency="order.currency" :subtotal="order.bill.subtotal" :delivery="order.bill.delivery" :discount="order.bill.discount" :taxes="order.bill.taxes" :total="order.total" :payment="order.payment_method" :estimated="order.estimated" />
      <GatewayPayment v-if="order.payment_method === 'Cashfree'" :order="order" :customer="!shop" :auto-start="!shop && route.query.pay === '1' && route.query.order === order.name" @checkout-started="paymentStarted" @updated="load" />
      <ManualUpiPayment :order="order" :editable="!!shop && editable" @updated="load" />
      <p class="payment-summary"><span><small>PAYMENT METHOD</small><strong>{{ order.payment_method }}</strong></span><span><small>PAYMENT STATUS</small><strong :class="{ paid: ['Reconciled', 'Paid'].includes(order.payment_status) }">{{ order.payment_status }}</strong></span></p>
      <section v-if="!shop && order.delivery_otp" class="customer-delivery-otp" aria-label="Delivery confirmation code"><div><span aria-hidden="true">✓</span><div><small>DELIVERY CONFIRMATION</small><strong>{{ order.delivery_otp }}</strong></div></div><p>Share this code with the rider only after you receive your order. It is shown here instead of being sent by email.</p></section>
      <p v-if="order.delivery_proof" class="success-note">Delivery handover proof <a :href="order.delivery_proof" target="_blank" rel="noopener">View photo ↗</a>{{ order.delivery_proof_at ? ` · uploaded ${displayTime(order.delivery_proof_at)}` : '' }}</p>
      <section v-if="!shop && order.status === 'Delivered'" class="order-rating">
        <template v-if="order.rating"><strong>Thanks for your rating</strong><p>Shop {{ order.rating.shop }}/5 · Products {{ order.rating.products }}/5 · Delivery {{ order.rating.delivery }}/5</p><small v-if="order.rating.comment">“{{ order.rating.comment }}”</small></template>
        <template v-else><strong>How was this order?</strong><p>Help {{ order.shop_name }} improve.</p><div class="rating-selects"><label>Shop<select v-model.number="ratingForm(order).shop"><option v-for="score in 5" :key="score" :value="score">{{ score }} / 5</option></select></label><label>Products<select v-model.number="ratingForm(order).products"><option v-for="score in 5" :key="score" :value="score">{{ score }} / 5</option></select></label><label>Delivery<select v-model.number="ratingForm(order).delivery"><option v-for="score in 5" :key="score" :value="score">{{ score }} / 5</option></select></label></div><label>Comment <small>(optional)</small><textarea v-model="ratingForm(order).comment" maxlength="1000" rows="2" placeholder="Tell the shop what went well or what could improve" /></label><button type="button" :disabled="ratingBusy[order.name]" @click="submitRating(order)">{{ ratingBusy[order.name] ? 'Sending…' : 'Send rating' }}</button></template>
      </section>
      <div v-if="!shop && supportNumber(order.shop_support_phone)" class="customer-support" aria-label="Shop support">
        <span>Need help with this order?</span>
        <a :href="`tel:${order.shop_support_phone}`">Call {{ order.shop_name }}</a>
        <a :href="`https://wa.me/${supportNumber(order.shop_support_phone)}?text=${encodeURIComponent(shopSupportMessage(order))}`" target="_blank" rel="noopener">WhatsApp {{ order.shop_name }} ↗</a>
      </div>
      <details><summary>Delivery details</summary><p>{{ order.address.line1 }}<br>{{ order.address.city }} · {{ order.address.postal_code }}<br><a :href="`tel:${order.phone}`">{{ order.phone }}</a></p></details>
      <p v-if="order.delivery_instructions" class="delivery-instructions"><strong>Delivery note</strong>{{ order.delivery_instructions }}</p>
      <section v-if="order.destination_location && (shop || order.status === 'Out for Delivery')" class="order-tracking-panel"><div class="tracking-heading"><div><span class="eyebrow">{{ order.status === 'Out for Delivery' ? 'LIVE DELIVERY' : 'DELIVERY MAP' }}</span><h4>{{ order.status === 'Out for Delivery' ? 'Track your rider' : 'Delivery route' }}</h4></div><span v-if="routes[order.name]">{{ routes[order.name].distance_km }} km · about {{ routes[order.name].duration_minutes }} min</span><span v-else-if="order.delivery_distance_km != null">{{ Number(order.delivery_distance_km).toFixed(1) }} km from shop</span></div><MapView preserve-view :config="order.map" :points="mapPoints(order)" :route="routes[order.name]?.points || []" height="250px" /><div class="map-legend"><span><i class="legend-shop"></i>Shop</span><span><i class="legend-customer"></i>Delivery</span><span v-if="order.driver_location"><i class="legend-rider"></i>Rider</span></div><small v-if="routes[order.name]" class="route-attribution"><a :href="routes[order.name].attribution_url" target="_blank" rel="noopener">{{ routes[order.name].attribution }}</a></small><p v-if="routeErrors[order.name]" class="route-error">{{ routeErrors[order.name] }}</p><LocationFreshness v-if="order.status === 'Out for Delivery' && order.driver_location" :location="order.driver_location" /><p v-else-if="order.status === 'Out for Delivery'" class="muted">Waiting for the rider to start live location sharing. Order updates appear automatically every 10 seconds.</p></section>
      <p v-if="order.delivery_user" class="rider-summary"><span aria-hidden="true">●</span><strong>{{ order.delivery_name }}</strong> is assigned to this delivery.</p>
      <p v-if="order.reason">Cancellation: {{ order.reason }}</p>
      <p v-if="order.status === 'Requested' && order.payment_method !== 'Cashfree'" class="muted">The shop will check stock before accepting this order.</p>
      <p v-else-if="order.status === 'Ready' && !order.delivery_user" class="muted">Packed and ready. Waiting for the shop to assign a delivery person.</p>
      <p v-else-if="order.status === 'Ready'" class="muted">Your order is ready and assigned for pickup.</p>
      <p v-else-if="order.status === 'Delivered'" class="success-note">Delivered successfully{{ order.delivered_at ? ` on ${displayTime(order.delivered_at)}` : '' }}.</p>
      <button v-if="!shop && ['Delivered', 'Cancelled'].includes(order.status)" type="button" class="reorder-button" :disabled="reorderBusy" aria-haspopup="dialog" @click="reviewReorder(order)">{{ reorderBusy ? 'Checking items…' : 'Order again ↗' }}</button>
      <div v-if="order.gst_documents?.length" class="packing-label-action"><a v-for="invoice in order.gst_documents" :key="invoice.name" :href="`/api/method/local_commerce.api.gst.invoice?name=${encodeURIComponent(invoice.name)}`" target="_blank" rel="noopener">Download {{ invoice.kind }}</a></div>
      <div v-if="order.sales_invoice" class="packing-label-action"><a class="lc-primary" :href="`/api/method/local_commerce.api.orders.invoice?order=${encodeURIComponent(order.name)}`" target="_blank" rel="noopener">Download shop invoice</a><small>Local dot branding with the legal supplier and saved invoice details.</small></div>
      <div v-if="shop" class="packing-label-action"><a class="lc-primary" :href="`/api/method/local_commerce.api.orders.receipt?order=${encodeURIComponent(order.name)}`" target="_blank" rel="noopener">Print receipt</a><small>80 mm thermal receipt. Print at actual size (100%).</small></div>
      <div v-if="shop && editable && ['Ready', 'Picked Up', 'Out for Delivery', 'Delivered'].includes(order.status)" class="packing-label-action"><a class="lc-primary" :href="`/api/method/local_commerce.api.orders.packing_label?order=${encodeURIComponent(order.name)}`" target="_blank" rel="noopener">Download label · 50 × 30 mm</a><small>Print at actual size (100%). QR opens a limited order summary.</small></div>
      <div v-if="shop" class="assignment-audit">
        <button v-if="editable && order.delivery_user && ['Accepted', 'Preparing', 'Ready'].includes(order.status)" type="button" :disabled="busy" @click="unassign(order)">Unassign rider</button>
        <small v-if="order.assigned_at">Assigned on {{ displayTime(order.assigned_at) }}</small>
        <button type="button" @click="showAssignmentHistory(order)">View assignment history</button>
        <ul v-if="assignmentHistory[order.name]"><li v-for="(entry, index) in assignmentHistory[order.name]" :key="index">{{ entry.action }} · {{ entry.rider }} · By {{ entry.by }} · {{ displayTime(entry.at) }}</li><li v-if="!assignmentHistory[order.name].length">No rider assignments yet.</li></ul>
      </div>
      <div v-if="shop && editable && order.status === 'Ready'" class="driver-assignment">

        <label>Delivery person<select v-model="selectedDrivers[order.name]" :disabled="busy || !drivers.length"><option value="" disabled>Select a rider</option><option v-for="driver in drivers" :key="driver.user" :value="driver.user">{{ driver.full_name }}</option></select></label>
        <button class="lc-primary" :disabled="busy || !selectedDrivers[order.name] || selectedDrivers[order.name] === order.delivery_user" @click="assign(order)">{{ order.delivery_user ? 'Reassign this order' : 'Assign this order' }}</button>
        <small v-if="!drivers.length">No delivery people are assigned to this shop. A platform administrator can add a Delivery Person membership in Desk.</small>
      </div>
      <div v-if="(shop && editable) || (!shop && ['Requested', 'Accepted'].includes(order.status))" class="order-actions">
        <button v-if="shop && ['Accepted', 'Preparing'].includes(order.status) && order.can_repack" :disabled="busy" @click="repack(order)">Repack with fresh stock</button>
        <details v-if="!order.cancellation && cancellable.has(order.status)"><summary>Cancel order</summary><p v-if="order.payment_method === 'Cashfree'">If payment is verified, cancellation automatically queues a refund of the amount you paid. Bank credit is confirmed separately.</p><label>Reason<input v-model="reasons[order.name]" minlength="3" maxlength="500"></label><button :disabled="busy || (reasons[order.name] || '').trim().length < 3" @click="change(order, 'Cancelled')">Confirm cancellation</button></details>
      </div>
    </article>
    <dialog ref="reorderDialog" class="reorder-dialog" aria-labelledby="reorder-title">
      <template v-if="reorder"><span class="eyebrow">{{ reorder.shop_name }}</span><h2 id="reorder-title">Order your favourites again</h2><p>Current prices and stock are shown below. This replaces the cart for this shop. Delivery charges and taxes are calculated at checkout.</p><ul v-if="reorder.notices.length" class="reorder-notices"><li v-for="notice in reorder.notices" :key="notice">{{ notice }}</li></ul><div class="reorder-lines"><article v-for="item in reorder.items" :key="item.item"><img v-if="item.image" :src="item.image" :alt="item.item_name"><div><strong>{{ item.item_name }}</strong><small>{{ item.quantity }} {{ item.uom }}</small></div><strong>{{ money(item.rate * item.quantity, item.currency) }}</strong></article></div><p v-if="!reorder.items.length">These items are currently unavailable. Browse the shop for alternatives.</p><p v-if="reorderError" role="alert" class="lc-notice">{{ reorderError }}</p><div class="logout-actions"><button type="button" autofocus @click="reorderDialog.close()">Cancel</button><button v-if="reorder.items.length" type="button" class="lc-primary" @click="confirmReorder">Review cart →</button><RouterLink v-else :to="{ name: 'customer-shop', params: { shop: reorder.shop } }" class="primary" @click="reorderDialog.close()">Browse shop →</RouterLink></div></template>
    </dialog>
    <RouterLink v-if="shop && route.query.order" :to="{ path: route.path, query: { shop } }">View all shop orders →</RouterLink>
    <RouterLink v-if="!shop && route.query.order" to="/orders">View all orders →</RouterLink>
    <div v-if="!route.query.order" class="lc-pagination"><button :disabled="!start || loading || busy" @click="load(-20)">Previous</button><span>Page {{ start / 20 + 1 }}</span><button :disabled="(shop ? orders.length < 20 : start + orders.length >= customerTotal) || loading || busy" @click="load(20)">Next</button></div>
  </section>
</template>

<style scoped>
#lc-app .customer-order-tabs { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.customer-order-filters { display: flex; align-items: end; flex-wrap: wrap; gap: 12px; margin-bottom: 20px; }
.customer-order-filters label { flex: 1 1 220px; min-width: 0; }
.payment-review-help { padding: 16px; margin: 12px 0; border: 1px solid #e7cc88; border-radius: 14px; background: #fff8e5; }
.payment-review-help p { font-size: 14px; line-height: 1.5; }
@media (max-width: 600px) { #lc-app .customer-order-tabs { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
.customer-order-tabs strong { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.customer-order-tabs strong span { min-width: 24px; padding: 3px 7px; border-radius: 20px; background: #dfeade; font-size: 12px; text-align: center; }
.customer-order-tabs button.active strong span { color: white; background: #176547; }
.customer-order-tabs button:focus-visible { outline: 3px solid #267c6e; outline-offset: 2px; }
#lc-app .customer-order-cancelled { background: #fff7f6; border-color: #edc3bd; }
#lc-app .customer-order-cancelled .status-pill { color: #9b3028; background: #fbe3df; }
#lc-app .customer-order-cancelled .customer-tracking-summary { background: #fff0ed; border-color: #edc3bd; color: #9b3028; }
#lc-app .customer-order-cancelled .tracking-status-dot { background: #b84035; box-shadow: 0 0 0 6px #fbe3df; }
#lc-app .customer-order-tabs .cancelled-tab.active { background: #fff0ed; border-color: #edc3bd; color: #9b3028; }
#lc-app .customer-order-tabs .cancelled-tab.active strong span { background: #9b3028; }
</style>

<style>
#lc-app .packing-label-action { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin: 14px 0; }
#lc-app .packing-label-action a { padding: 10px 14px; border-radius: 10px; text-decoration: none; }
#lc-app .packing-label-action small { color: #657568; }
</style>

<style scoped>
.order-next-action { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 16px; margin-block: 16px; padding: 18px; border: 1px solid #c6ddcf; border-radius: 14px; background: #f2f8f3; }
.order-next-action p { margin: 8px 0 0; line-height: 1.5; }
.order-next-action button { min-height: 48px; }
</style>
