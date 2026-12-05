<script setup>
import { categoryDetails } from './product-category.js'
import FoodTypeBadge from './FoodTypeBadge.vue'
import PurchaseFunding from './PurchaseFunding.vue'
import { displayTime } from './display-time.js'
import { computed, inject, nextTick, onMounted, ref, watch } from 'vue'
import { call, upload } from './api.js'
import StockPurchaseHistory from './StockPurchaseHistory.vue'
import SellingOptionsEditor from './SellingOptionsEditor.vue'
const props = defineProps({ shop: { type: String, required: true }, editable: Boolean, fishShop: Boolean })
const items = ref([]), total = ref(0), summary = ref({ products: 0, paused: 0, archived: 0 })
const choices = ref({ groups: [], uoms: [] }), config = ref({ warehouses: [], accounts: [], cost_centers: [] })
const loading = ref(false), saving = ref(false), error = ref(''), success = ref(''), start = ref(0)
const search = ref(''), status = ref('All'), warehouse = ref(''), configured = ref(false)
const showSetup = ref(false), showCreate = ref(false), form = ref({ lc_food_type: '', item_name: '', item_group: props.fishShop ? 'Fish' : '', stock_uom: props.fishShop ? 'Kg' : '' })
const deleteConfirm = ref(false)
const selected = ref(null), edit = ref({}), panel = ref('details'), editor = ref(null)
const imageFile = ref(null), imageInput = ref(null)
const historyRows = ref([]), historyStart = ref(0), historyLoading = ref(false)
const adjustment = ref({ action: 'Add', stock_source: '', quantity: '', unit_cost: '', reason: '' })
const pending = ref(null)
const showPurchases = ref(false)
const session = inject('session')
const pendingStorageKey = `lc-stock-pending:${session.value.user}:${props.shop}`
function savePending(value) {
  if (value) sessionStorage.setItem(pendingStorageKey, JSON.stringify(value))
  else sessionStorage.removeItem(pendingStorageKey)
  pending.value = value
}
const lowCount = computed(() => items.value.filter(i => i.stock.available <= Number(i.lc_low_stock || 0) && !i.disabled).length)
let sequence = 0
function key() { return Array.from(crypto.getRandomValues(new Uint8Array(24)), b => b.toString(16).padStart(2, '0')).join('') }
const creationKey = ref(key())
const fishPack = ref(false), pieces = ref(''), approximateWeight = ref('')
const portionCreation = computed(() => form.value.item_group.trim().toLowerCase() === 'fast food' && form.value.stock_uom === 'Nos')
const fishCategory = computed(() => ['fish', 'seafood'].includes(form.value.item_group.trim().toLowerCase()))
const fishCreation = computed(() => props.fishShop && fishCategory.value)
const categoryProfile = computed(() => categoryDetails(form.value.item_group))
const productExample = computed(() => `e.g. ${categoryProfile.value.example}`)
const suggestedUnits = computed(() => categoryProfile.value.units.filter(u => choices.value.uoms.includes(u)))
const otherUnits = computed(() => choices.value.uoms.filter(u => !suggestedUnits.value.includes(u)))
const unitHelp = computed(() => {
  const unit = form.value.stock_uom
  if (unit === 'Kg') return 'Receive stock in kilograms and set the price per kg.'
  if (portionCreation.value) return 'Count stock in half portions: 20 units can supply 20 halves or 10 full portions. After creation, add Half plate and Full plate selling options and enter their prices.'
  if (unit === 'Nos') return 'Receive stock in pieces and set the price per piece. For eggs, 30 received and 6 sold leaves 24.'
  if (unit === 'Pack') return 'Each pack is one stock unit. Create each pack size separately and set its price per pack.'
  return unit ? `Receive stock in ${unit} and set the price per ${unit}.` : 'Choose the unit you use to count stock and price this product.'
})
watch(() => form.value.item_group, () => {
  // A new category must not inherit a hidden fish pack configuration or unit.
  selectFishUnit(fishCreation.value ? 'Kg' : (suggestedUnits.value[0] || ''))
})
function selectFishUnit(unit) { form.value.stock_uom = unit; fishPack.value = false; pieces.value = ''; approximateWeight.value = '' }
function money(value, currency) { return value == null ? 'Not priced' : new Intl.NumberFormat(undefined, { style: 'currency', currency }).format(value) }
async function load(reset = false) {
  if (reset) start.value = 0
  const request = ++sequence
  loading.value = true; error.value = ''
  try {
    const result = await call('owner.catalog', { shop: props.shop, start: start.value, search: search.value, status: status.value })
    if (request !== sequence) return
    items.value = result.items; total.value = result.total; summary.value = result.summary
    warehouse.value = result.warehouse; configured.value = result.configured
  } catch (e) { if (request === sequence) error.value = e.message }
  finally { if (request === sequence) loading.value = false }
}
async function init() {
  try { pending.value = JSON.parse(sessionStorage.getItem(pendingStorageKey) || 'null') }
  catch { error.value = 'Browser storage is unavailable. Stock adjustments require retry storage.' }
  await load()
  if (props.editable) {
    try {
      const [options, settings] = await Promise.all([call('products.options', { shop: props.shop }), call('owner.setup_options', { shop: props.shop })])
      choices.value = options; config.value = settings
    } catch (e) { error.value = e.message }
  }
}
async function configure() {
  saving.value = true; error.value = ''
  try {
    config.value = await call('owner.configure', { shop: props.shop, warehouse: config.value.warehouse, account: config.value.account, cost_center: config.value.cost_center }, true)
    showSetup.value = false; await load(); success.value = 'Inventory and pricing setup saved.'
  } catch (e) { error.value = e.message }
  finally { saving.value = false }
}
async function create() {
  saving.value = true; error.value = ''; success.value = ''
  try {
    const item = await call('products.create_item', { shop: props.shop, ...form.value, ...(fishCreation.value && fishPack.value ? { stock_uom: 'Kg', pieces: pieces.value, approximate_weight: approximateWeight.value } : {}), request_key: creationKey.value }, true)
    creationKey.value = key(); form.value.item_name = ''; form.value.lc_food_type = ''; pieces.value = ''; approximateWeight.value = ''; showCreate.value = false
    await load(true); success.value = `${item.item_name} created. Add a selling price and stock to get it ready.`
  } catch (e) { error.value = e.message; if (e.status === 417) creationKey.value = key() }
  finally { saving.value = false }
}
function applyItem(item) {
  selected.value = item
  edit.value = { lc_food_type: item.lc_food_type || '', item_name: item.item_name, description: item.lc_description || '', low_stock: item.lc_low_stock || 0, sold_out: !!item.lc_sold_out, archived: !!item.disabled, price: item.price ?? '', ...(item.fish_inventory ? { validity_hours: item.validity_hours || '' } : {}), selling_options: (item.selling_options || []).map(row => ({ ...row })) }
}
function chooseImage(event) {
  imageFile.value = event.target.files?.[0] || null
  error.value = ''
}
async function uploadImage() {
  if (!imageFile.value) { error.value = 'Choose a JPG, PNG or WebP image first.'; return }
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(imageFile.value.type) || imageFile.value.size > 5 * 1024 * 1024) { error.value = 'Choose a JPG, PNG or WebP image up to 5 MB.'; return }
  saving.value = true; error.value = ''
  try {
    applyItem(await upload('owner.upload_product_image', { shop: props.shop, item: selected.value.name }, imageFile.value))
    imageFile.value = null
    if (imageInput.value) imageInput.value.value = ''
    await load(); success.value = 'Product image updated.'
  } catch (e) { error.value = e.message }
  finally { saving.value = false }
}
async function open(item) {
  deleteConfirm.value = false
  if (pending.value && pending.value.item !== item.name) { error.value = 'Resolve the pending stock adjustment before opening another product.'; return }
  imageFile.value = null
  if (imageInput.value) imageInput.value.value = ''
  error.value = ''; saving.value = true
  try {
    applyItem(await call('owner.detail', { shop: props.shop, item: item.name }))
    panel.value = pending.value ? 'stock' : 'details'; historyRows.value = []; historyStart.value = 0
    adjustment.value = { action: 'Add', stock_source: '', quantity: '', unit_cost: '', reason: '', ...(selected.value.fish_inventory ? { validity_hours: selected.value.validity_hours || '' } : {}) }
    await nextTick(); editor.value.showModal()
  } catch (e) { error.value = e.message }
  finally { saving.value = false }
}
async function deleteUnused() {
  saving.value = true; error.value = ''
  try {
    const item = selected.value
    await call('products.delete_unused', { shop: props.shop, item: item.name, modified: item.modified, confirmation: item.name }, true)
    editor.value.close(); selected.value = null; deleteConfirm.value = false
    await load(true); success.value = 'Unused product deleted.'
  } catch (e) { error.value = e.message }
  finally { saving.value = false }
}
async function saveProduct() {
  saving.value = true; error.value = ''
  try {
    applyItem(await call('owner.update_product', { shop: props.shop, item: selected.value.name, modified: selected.value.modified, ...edit.value, sold_out: Number(edit.value.sold_out), archived: Number(edit.value.archived) }, true))
    await load(); success.value = 'Product updated.'; editor.value.close()
  } catch (e) { error.value = e.message }
  finally { saving.value = false }
}
async function moveStock() {
  saving.value = true; error.value = ''; success.value = ''
  try {
    if (!pending.value) savePending({ shop: props.shop, item: selected.value.name, ...adjustment.value, stock_source: adjustment.value.action === 'Add' ? adjustment.value.stock_source : '', payment_account: adjustment.value.action === 'Add' ? adjustment.value.payment_account || '' : '', supplier: adjustment.value.action === 'Add' ? adjustment.value.supplier || '' : '', unit_cost: adjustment.value.action === 'Add' ? adjustment.value.unit_cost : 0, request_key: key() })
    const result = await call('owner.adjust_stock', pending.value, true)
    savePending(null)
    applyItem(await call('owner.detail', { shop: props.shop, item: selected.value.name }))
    await load(); success.value = `Stock updated · ${result.stock_entry}`; editor.value.close()
  } catch (e) {
    error.value = e.message
    if ([400, 403, 417].includes(e.status)) savePending(null)
  } finally { saving.value = false }
}
async function history(delta = 0) {
  panel.value = 'history'; historyStart.value = Math.max(0, historyStart.value + delta); historyLoading.value = true
  try { historyRows.value = await call('owner.history', { shop: props.shop, item: selected.value.name, start: historyStart.value }) }
  catch (e) { error.value = e.message }
  finally { historyLoading.value = false }
}
function close(event) { if (saving.value || pending.value) event?.preventDefault(); else { imageFile.value = null; editor.value.close() } }
onMounted(init)
</script>

<template>
  <section class="products-panel">
    <div class="inventory-heading"><div><span class="eyebrow">YOUR SHOP, IN STOCK</span><h2>Products & inventory</h2><p class="muted">Keep your shelves ready for the neighbourhood.</p></div><div class="button-row"><button v-if="editable" :disabled="saving" @click="showSetup = !showSetup">Inventory setup</button><button v-if="editable" class="lc-primary" :disabled="saving" @click="showCreate = !showCreate">＋ Add product</button></div></div>
    <button @click="showPurchases = !showPurchases">{{ showPurchases ? 'Hide purchases & stock history' : 'Purchases & stock history' }}</button>
    <StockPurchaseHistory v-if="showPurchases" :shop="shop" />
    <div class="inventory-metrics"><div><small>YOUR PRODUCTS</small><strong>{{ summary.products }}</strong><span>Across your shop</span></div><div><small>MANUALLY SOLD OUT</small><strong>{{ summary.paused }}</strong><span>Availability paused</span></div><div><small>NEEDS ATTENTION</small><strong>{{ lowCount }}</strong><span>Low stock on this page</span></div><div><small>ARCHIVED</small><strong>{{ summary.archived }}</strong><span>Safely kept in history</span></div></div>
    <p v-if="error && !editor?.open" class="lc-notice" role="alert">{{ error }}</p>
    <p v-if="success" class="success-note" role="status">✓ {{ success }}</p>
    <div v-if="pending && !editor?.open" class="setup-callout"><strong>A stock adjustment needs confirmation</strong><p>Resume the saved request to confirm its result without recording it twice.</p><button @click="open({ name: pending.item })">Resume adjustment</button></div>
    <div v-if="!configured" class="setup-callout"><strong>Get your inventory ready</strong><p>Select your Company warehouse and adjustment accounts to start recording stock. A dedicated selling price list will be created for this shop.</p><button v-if="editable" @click="showSetup = true">Complete setup →</button></div>
    <form v-if="showSetup && editable" class="inventory-form" @submit.prevent="configure">
      <h3>Inventory & pricing setup</h3><p class="muted">Only locations and accounts belonging to your shop's Company are available.</p>
      <div class="form-columns"><label>Warehouse<select v-model="config.warehouse" required :disabled="saving"><option value="">Select warehouse</option><option v-for="w in config.warehouses" :key="w">{{ w }}</option></select></label><label>Stock adjustment account<select v-model="config.account" required :disabled="saving"><option value="">Select account</option><option v-for="a in config.accounts" :key="a">{{ a }}</option></select></label><label>Cost center<select v-model="config.cost_center" required :disabled="saving"><option value="">Select cost center</option><option v-for="c in config.cost_centers" :key="c">{{ c }}</option></select></label></div>
      <p v-if="!config.warehouses?.length || !config.accounts?.length || !config.cost_centers?.length" class="muted">Ask your ERPNext administrator to create the missing warehouse, Stock Adjustment account or cost center for this Company.</p>
      <button class="lc-primary" :disabled="saving">{{ saving ? 'Saving…' : 'Save setup' }}</button>
    </form>
    <form v-if="showCreate && editable" class="inventory-form" @submit.prevent="create">
      <h3>{{ fishCreation ? 'Add a fish or seafood product' : 'Add a product' }}</h3>
      <label>Category<select v-model="form.item_group" required :disabled="saving"><option value="">Select category</option><option v-for="g in choices.groups" :key="g">{{ g }}</option></select></label>
      <div v-if="!fishCreation && suggestedUnits.length" class="category-units" role="group" aria-label="Suggested selling units"><button v-for="unit in suggestedUnits" :key="unit" type="button" :aria-pressed="form.stock_uom === unit" :disabled="saving" @click="selectFishUnit(unit)">{{ unit }}</button></div>
      <button v-if="form.item_group.trim().toLowerCase() === 'fast food'" type="button" :disabled="saving" @click="selectFishUnit('Nos')">Use shared full / half portions</button>
      <template v-if="fishCreation"><div class="fish-selling-mode" role="group" aria-label="How will this product be sold?"><button type="button" :class="{ selected: form.stock_uom === 'Kg' }" :aria-pressed="form.stock_uom === 'Kg'" :disabled="saving" @click="selectFishUnit('Kg')"><strong>By weight</strong><span>Stock in kg · price per kg</span></button><button type="button" :class="{ selected: form.stock_uom === 'Nos' }" :aria-pressed="form.stock_uom === 'Nos'" :disabled="saving" @click="selectFishUnit('Nos')"><strong>By pieces</strong><span>Stock in pieces · price per piece</span></button><button type="button" :class="{ selected: form.stock_uom === 'Pack' }" :aria-pressed="form.stock_uom === 'Pack'" :disabled="saving" @click="selectFishUnit('Pack')"><strong>By prepared packs</strong><span>Separate stock · price per pack</span></button></div><p class="muted">{{ form.stock_uom === 'Pack' ? 'Create each prepared fish or seafood pack size as its own product. Receive and sell whole packs at a price per pack.' : form.stock_uom === 'Nos' ? 'Receive and sell fish or seafood by the piece. Set a price per piece without weighing or later price adjustment.' : 'Receive and sell fish or seafood in kilograms. Set weighed pack options such as 0.500, 0.530 or 0.600 kg.' }} Each product has its own stock. Allocate received stock between products without counting it twice.</p></template><div class="form-columns"><label>Product name<input v-model="form.item_name" required maxlength="140" :placeholder="productExample" :disabled="saving"></label><label>Food type<select v-model="form.lc_food_type" :disabled="saving"><option value="">Not specified / not a food product</option><option value="Veg">Veg</option><option value="Non-veg">Non-veg</option></select></label><label v-if="!fishCreation">Unit<select v-model="form.stock_uom" required :disabled="saving"><option value="">Select unit</option><optgroup v-if="suggestedUnits.length" label="Suggested for this category"><option v-for="u in suggestedUnits" :key="u">{{ u }}</option></optgroup><optgroup label="Other available units"><option v-for="u in otherUnits" :key="u">{{ u }}</option></optgroup></select></label></div><p v-if="!fishCreation" class="muted">{{ categoryProfile.help }} {{ unitHelp }}</p><template v-if="fishCreation && form.stock_uom === 'Kg'"><label class="check-label"><input v-model="fishPack" type="checkbox" :disabled="saving">Sell as a pack billed by weight</label><div v-if="fishPack" class="form-columns"><label>Number of pieces<input v-model="pieces" type="number" min="1" step="1" placeholder="6" required :disabled="saving"></label><label>Approx. pack weight (kg)<input v-model="approximateWeight" type="number" min="0.000001" step="any" placeholder="0.5" required :disabled="saving"></label></div><p v-if="fishPack" class="muted">This is one pack, not stock received. Set your price per kg after creating it. The final bill uses the actual packed weight.</p></template><button class="lc-primary" :disabled="saving">{{ saving ? 'Creating…' : 'Create product' }}</button>
    </form>
    <form class="inventory-toolbar" @submit.prevent="load(true)"><label class="search-label"><span class="sr-only">Search product names</span><input v-model="search" type="search" placeholder="Search your products…" maxlength="140"></label><select v-model="status" aria-label="Filter products" @change="load(true)"><option>All</option><option>Active</option><option>Sold out</option><option>Archived</option></select><button :disabled="loading">Search</button><button type="button" :disabled="loading" @click="load()">Refresh</button></form>
    <div class="warehouse-caption"><span>{{ warehouse || 'No warehouse configured' }}</span><span>{{ total }} matching products</span></div>
    <p v-if="loading" role="status" class="lc-empty">Loading your inventory…</p>
    <div v-else-if="!items.length" class="inventory-empty"><span aria-hidden="true">▦</span><h3>Your shelves have room for something good.</h3><p>Add a product or change your search to get started.</p></div>
    <div v-else class="inventory-table-wrap"><table class="inventory-table"><thead><tr><th>Product</th><th>Selling price</th><th>Inventory</th><th>Status</th><th><span class="sr-only">Actions</span></th></tr></thead><tbody><tr v-for="item in items" :key="item.name"><td><div class="product-identity"><span class="product-letter"><img v-if="item.image" :src="item.image" :alt="item.item_name" loading="lazy" decoding="async" @error="item.image = ''"><span v-else aria-hidden="true">{{ item.item_name.slice(0, 1).toUpperCase() }}</span></span><div><strong>{{ item.item_name }}</strong><FoodTypeBadge :value="item.lc_food_type || ''" /><small>{{ item.item_group }} · {{ item.stock_uom }}</small></div></div></td><td data-label="Selling price">{{ money(item.price, item.currency) }}<small>per {{ item.stock_uom }}</small></td><td data-label="Inventory"><strong>{{ item.stock.available }}</strong> {{ item.stock_uom }} <small>sellable</small><small>{{ item.stock.actual }} on hand · {{ item.stock.reserved }} reserved<span v-if="item.stock.order_reserved"> ({{ item.stock.order_reserved }} in new orders)</span></small><span v-if="item.stock.available <= Number(item.lc_low_stock || 0) && !item.disabled" class="low-stock">Low stock</span></td><td data-label="Status"><span class="inventory-badge" :class="{ unavailable: item.availability !== 'In stock' }">{{ item.availability }}</span></td><td><button :disabled="saving" @click="open(item)">{{ editable ? 'Manage →' : 'View →' }}</button></td></tr></tbody></table></div>
    <div class="lc-pagination"><span>Page {{ Math.floor(start / 20) + 1 }}</span><button :disabled="loading || !start" @click="start -= 20; load()">Previous</button><button :disabled="loading || start + 20 >= total" @click="start += 20; load()">Next</button></div>
    <dialog ref="editor" class="product-dialog" aria-labelledby="product-dialog-title" @cancel="close">
      <template v-if="selected">
        <div class="dialog-heading"><div><span class="eyebrow">PRODUCT WORKSPACE</span><h2 id="product-dialog-title">{{ selected.item_name }}</h2></div><button aria-label="Close product" :disabled="saving || !!pending" @click="close">✕</button></div>
        <div class="panel-tabs"><button :aria-pressed="panel === 'details'" :disabled="saving || !!pending" @click="panel = 'details'">Details & price</button><button :aria-pressed="panel === 'stock'" :disabled="saving || !!pending" @click="panel = 'stock'">Adjust stock</button><button :aria-pressed="panel === 'history'" :disabled="saving || !!pending" @click="history()">History</button></div>
        <p v-if="error" class="lc-notice" role="alert">{{ error }}</p>
        <form v-if="panel === 'details'" @submit.prevent="saveProduct"><fieldset :disabled="!editable || saving"><div class="product-image-editor"><div class="product-image-preview"><img v-if="selected.image" :src="selected.image" :alt="selected.item_name" @error="selected.image = ''"><span v-else aria-hidden="true">{{ selected.item_name.slice(0, 1).toUpperCase() }}</span></div><div><strong>Product photo</strong><small>Shown on the storefront and in the cart. JPG, PNG or WebP up to 5 MB.</small><input ref="imageInput" type="file" accept="image/jpeg,image/png,image/webp" @change="chooseImage"><button type="button" :disabled="!imageFile || saving" @click="uploadImage">{{ saving ? 'Uploading…' : 'Upload photo' }}</button></div></div><label>Food type<select v-model="edit.lc_food_type" :disabled="saving"><option value="">Not specified / not a food product</option><option value="Veg">Veg</option><option value="Non-veg">Non-veg</option></select></label><label>Product name<input v-model="edit.item_name" required maxlength="140"></label><label>Description<textarea v-model="edit.description" maxlength="5000" rows="3"></textarea></label><div class="form-columns"><label>Selling price per {{ selected.stock_uom === 'Nos' ? 'piece' : selected.stock_uom }} ({{ selected.currency }})<input v-model="edit.price" type="number" min="0" step="0.000001" placeholder="Not priced"></label><label>Low-stock threshold ({{ selected.stock_uom === 'Nos' ? 'pieces' : selected.stock_uom }})<input v-model="edit.low_stock" type="number" min="0" step="0.000001" required></label></div><p v-if="selected.fish_inventory && selected.stock_uom === 'Nos'" class="muted">Fixed price per piece. Customers choose how many pieces they want; size and weight may vary. New prices apply to future orders only. Stock and receipt costs are per piece, not per kg.</p><label v-if="selected.fish_inventory">Default stock validity (hours)<input v-model="edit.validity_hours" type="number" min="0.000001" max="8760" step="any" required><small>Applies to new receipts only. Existing lots keep their original expiry.</small></label><p v-if="selected.stock_uom === 'Pack'" class="muted">Price and receipt cost are per whole pack. Add the number of prepared packs, not the fish inside them. Loose fish and other pack sizes have their own stock.</p><SellingOptionsEditor v-if="['Kg', 'Nos'].includes(selected.stock_uom)" v-model="edit.selling_options" :uom="selected.stock_uom" :category="selected.item_group" :disabled="!editable || saving" /><label class="check-label"><input v-model="edit.sold_out" type="checkbox"><span>Mark as sold out<small>Pause availability without changing physical stock.</small></span></label><label class="check-label"><input v-model="edit.archived" type="checkbox"><span>Archive product<small>Disable the item; preserve stock and transaction history. Uncheck to restore.</small></span></label><p class="muted">Stock unit stays {{ selected.stock_uom }}. Taxes follow the shop’s checkout configuration.</p><button v-if="editable" class="lc-primary" :disabled="saving">{{ saving ? 'Saving…' : 'Save product' }}</button><section v-if="session.platform_admin" class="product-delete-panel"><h3>Delete an unused product</h3><p>Only products without stock, transactions or linked records can be deleted. Otherwise, use Archive product.</p><button v-if="!deleteConfirm" type="button" class="fish-waste-button" :disabled="saving || !!pending" @click="deleteConfirm = true">Delete unused product</button><div v-else role="alert"><p>Permanently delete <strong>{{ selected.item_name }}</strong>? This removes the product from your catalog.</p><div class="button-row"><button type="button" :disabled="saving" @click="deleteConfirm = false">Keep product</button><button type="button" class="fish-waste-button" :disabled="saving || !!pending" @click="deleteUnused">{{ saving ? 'Deleting…' : 'Yes, delete product' }}</button></div></div></section></fieldset></form>
        <form v-else-if="panel === 'stock'" @submit.prevent="moveStock"><div class="stock-total"><span>SELLABLE IN {{ selected.warehouse || 'UNCONFIGURED WAREHOUSE' }}</span><strong>{{ selected.stock.available }} <small>{{ selected.stock_uom }}</small></strong><small>{{ selected.stock.actual }} on hand · {{ selected.stock.reserved }} reserved<span v-if="selected.stock.order_reserved"> · {{ selected.stock.order_reserved }} awaiting shop response</span></small></div><p class="muted">{{ selected.fish_inventory ? 'Receive fresh fish or remove unexpired stock. Use Fish inventory to mark expired lots as wastage.' : 'Record received stock or remove damaged, wasted or missing stock. Sales must go through orders and invoices.' }}</p><fieldset :disabled="!editable || saving || !!pending"><label>Operation<select v-model="adjustment.action"><option>Add</option><option>Remove</option></select></label><PurchaseFunding v-if="adjustment.action === 'Add'" v-model="adjustment" :shop="shop" /><div class="form-columns"><label>Quantity ({{ selected.stock_uom }})<input v-model="adjustment.quantity" type="number" :min="selected.fish_inventory && ['Nos', 'Pack'].includes(selected.stock_uom) ? 1 : 0.000001" :step="selected.fish_inventory && ['Nos', 'Pack'].includes(selected.stock_uom) ? 1 : 0.000001" required></label><label v-if="adjustment.action === 'Add'">Purchase cost per unit ({{ selected.currency }})<input v-model="adjustment.unit_cost" type="number" min="0.000001" step="0.000001" required></label></div><label v-if="selected.fish_inventory && adjustment.action === 'Add'">Stock validity (hours)<input v-model="adjustment.validity_hours" type="number" min="0.000001" max="8760" step="any" required><small>Applies only to this new receipt.</small></label><label>Reason<textarea v-model="adjustment.reason" required minlength="3" maxlength="500" placeholder="e.g. Received stock, damaged packaging or stock count shortage"></textarea></label></fieldset><p v-if="pending" class="lc-notice">The result is not confirmed. Retry this same adjustment before starting another one.</p><button v-if="editable" class="lc-primary" :disabled="saving || !configured">{{ saving ? 'Recording…' : pending ? 'Retry same adjustment' : adjustment.action === 'Add' && ['Personal funds', 'Shop cash or bank', 'Supplier credit'].includes(adjustment.stock_source) ? 'Record purchase & receive stock' : 'Record stock adjustment' }}</button></form>
        <section v-else><p class="muted">Adjustments made through this workspace. Each entry links to an ERPNext stock transaction.</p><p v-if="historyLoading" role="status">Loading history…</p><p v-else-if="!historyRows.length" class="lc-empty">No adjustments on this page.</p><article v-for="row in historyRows" :key="row.name" class="history-row"><strong>{{ row.action === 'Add' ? '+' : '−' }}{{ row.quantity }} {{ selected.stock_uom }}</strong><p>{{ row.reason }}</p><small>{{ displayTime(row.creation) }} · {{ row.owner }}</small><small>{{ row.stock_entry }} · {{ row.warehouse }}</small><small v-if="row.action === 'Add'">Cost {{ money(row.unit_cost, row.currency) }} per unit · Receipt total {{ money(Number(row.quantity) * Number(row.unit_cost), row.currency) }}</small><small v-if="row.stock_source">{{ row.stock_source }}<span v-if="row.funding_journal"> · Funding journal {{ row.funding_journal }}</span></small></article><div class="lc-pagination"><button :disabled="historyLoading || !historyStart" @click="history(-20)">Previous</button><button :disabled="historyLoading || historyRows.length < 20" @click="history(20)">Next</button></div></section>
      </template>
    </dialog>
  </section>
</template>

<style scoped>
.category-units { display: flex; flex-wrap: wrap; gap: 10px; margin-block: 16px; }
.category-units button { min-height: 44px; padding: 10px 18px; border-radius: 12px; }
.category-units button[aria-pressed=true] { background: #176547; color: white; border-color: #176547; }
</style>
