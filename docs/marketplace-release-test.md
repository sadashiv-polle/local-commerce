# Marketplace order lifecycle verification

Local tests use provider/database doubles. They do not verify a deployed site,
real ERPNext accounting, Cashfree credentials, webhooks or bank settlement.

## Local regression checks

From the app repository:

```bash
python3 -m unittest discover -s tests
npm test
npm run lint
npm run build
```

## ERPNext integration checks

Use a disposable ERPNext test site with Local Commerce installed and the test
Company accounts required by the existing test fixtures. Do not run these on a
site containing business data. Replace `disposable-test-site` with its name:

```bash
bench --site disposable-test-site run-tests --app local_commerce
```

The portion integration test in `test_packed_weights` checks a real quotation,
Sales Order, reservation, duplicate request replay and cancellation release.
The delivery integration tests cover acceptance, preparation, assignment,
stock posting, delivery OTP and COD handover.

## Shared full/half portions

1. Create a Fast Food product and select **Use shared full / half portions**.
   This uses the existing Nos stock unit; one stock unit represents one half portion.
2. Open the product and choose **Add Half plate & Full plate** in Selling options.
3. Set Half plate to ₹95.50 and Full plate to ₹180. Save.
4. Receive 10 half-portion stock units. Do not also receive full plates into the same stock.
5. In the customer app select one half and one full. Item subtotal must be ₹275.50,
   with 3 stock units reserved and 7 remaining. Delivery and GST are separate.
6. Cancel before preparation; reservations must release back to 10. Repeating the
   same request must not create a second order or stock reservation.
7. Place a fresh order and complete delivery. Stock deduction must be 3 units.

Existing Plate products retain their original unit and history. Create a new
shared-portion product rather than changing the meaning of existing stock.
Other Nos products can keep their ordinary piece options.

## Cashfree sandbox lifecycle

Use a sandbox gateway profile and an approved test vendor. Confirm the existing
hold/deferred settlement configuration before enabling the marketplace policy.
Use separate customer, owner and administrator users. Record the order ID,
Cashfree payment/refund references and accounting journals for each scenario.

| Scenario | Expected result |
| --- | --- |
| Successful delivery | Payment verifies once. No vendor release before delivery. Delivery releases the configured allocation once. Reconcile the eventual settlement and its UTR. |
| Customer cancels before Preparing | Refund equals paid amount minus verified actual gateway charges. Missing fee evidence stays under review, never silently becomes zero. |
| Shop cancels | Customer gets the full paid amount. Shop cancellation cost is recorded separately. |
| Customer requests cancellation after Preparing | Fulfilment pauses. Both shop and a separate admin must approve before cancellation proceeds. |
| Approved post-preparation cancellation | Customer gets 85%; preparation compensation is 15% minus actual gateway charges, with no marketplace commission deducted from compensation. |
| Rejected cancellation | No refund is submitted; the order can continue under its existing fulfilment rules. |
| Retry / delayed webhook | Existing operation keys and provider references are reused. No duplicate refund, split, ledger event or stock deduction. |

Check the financial activity timeline and provider dashboard together. A submitted
or accepted refund is not a confirmed bank credit. A split acknowledgement is not
a bank settlement. Review native GST/commission credit notes separately where the
existing cancellation workflow requires accounting review.

## UI checks

- Check mobile and desktop customer portion selection, cart labels and prices.
- Owner sees Accept, Start preparing and Mark ready at the top of the order.
- Pending approval or payment accounting explains why the primary action is disabled.
- Delivery remains with the assigned rider and retains OTP/cash collection checks.
- Owners see financial events; only admins see provider operations and retry controls.
- Fish, vegetables, rice, eggs and beverages retain their category units and stock rules.

Do not mark sandbox/ERPNext checks as passed based only on the local regression suite.
