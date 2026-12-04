import test from 'node:test'
import assert from 'node:assert/strict'
import { accountLabel } from '../src/accountLabels.js'

test('ledger labels show full Company while keeping document identity intact', () => {
  const account = { name: 'LC Commission on Sales - LCDEF0800C', account_name: 'LC Commission on Sales', company: 'Aldona Kitchen — Demo' }
  assert.equal(accountLabel(account), 'LC Commission on Sales · Aldona Kitchen — Demo')
  assert.equal(account.name, 'LC Commission on Sales - LCDEF0800C')
})

test('missing metadata preserves the original identifier', () => {
  assert.equal(accountLabel({ name: 'Existing ledger - STW' }), 'Existing ledger - STW')
  assert.equal(accountLabel(null), '')
})
