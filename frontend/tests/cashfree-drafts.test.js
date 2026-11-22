import test from 'node:test'
import assert from 'node:assert/strict'
import { gatewayDraft, mergeShopDrafts } from '../src/cashfreeDrafts.js'

test('gateway editing preserves all saved checkbox selections without copying credentials', () => {
  for (const value of [1, '1', true]) {
    const row = { enabled: value, marketplace_hold_confirmed: value, marketplace_policy_enabled: value, client_secret: 'hidden' }
    const draft = gatewayDraft(row)
    assert.equal(draft.enabled, true)
    assert.equal(draft.marketplace_hold_confirmed, true)
    assert.equal(draft.marketplace_policy_enabled, true)
    assert.equal(draft.client_secret, '')
    assert.equal(row.client_secret, 'hidden')
  }
  for (const value of [0, '0', false, null, undefined]) {
    const draft = gatewayDraft({ enabled: value, marketplace_hold_confirmed: value, marketplace_policy_enabled: value })
    assert.equal(draft.enabled, false)
    assert.equal(draft.marketplace_hold_confirmed, false)
    assert.equal(draft.marketplace_policy_enabled, false)
  }
})

test('refresh preserves unsaved choices, while saved shop uses server values', () => {
  const fresh = [{ name: 'a', cashfree_gateway: 'old' }, { name: 'b', cashfree_gateway: 'saved', shop_name: 'Updated' }]
  const drafts = [{ name: 'a', cashfree_gateway: 'chosen' }, { name: 'b', cashfree_gateway: 'draft' }]
  const result = mergeShopDrafts(fresh, drafts, 'b')
  assert.equal(result[0].cashfree_gateway, 'chosen')
  assert.equal(result[1].cashfree_gateway, 'saved')
  assert.equal(result[1].shop_name, 'Updated')
  assert.equal(fresh[0].cashfree_gateway, 'old')
})

test('empty selections and numeric checkboxes have explicit UI values', () => {
  const [shop] = mergeShopDrafts([{ name: 'a', cashfree_gateway: null, cashfree_enabled: '0', cashfree_auto_reconcile: 1 }])
  assert.equal(shop.cashfree_gateway, '')
  assert.equal(shop.cashfree_enabled, false)
  assert.equal(shop.cashfree_auto_reconcile, true)
  assert.equal(shop.cashfree_commission_type, 'Percentage')
})
