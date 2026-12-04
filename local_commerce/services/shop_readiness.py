"""Read-only setup checks; never enable a shop or bypass checkout validation."""
import frappe
from local_commerce.permissions.scope import require_shop
from local_commerce.services.shop_hours import normalize
from local_commerce.services.locations import shop_location


def checkout_checks(doc):
    """Use checkout's validators without saving settings or contacting the gateway."""
    from local_commerce.services.payments import cashfree
    from local_commerce.services.manual_upi import validate as validate_upi
    from local_commerce.services.gst.config import validate_shop as validate_gst
    from local_commerce.services.shop_hours import availability
    rows, methods = [], []
    for field, label, validator, target in (
        ('upi_enabled', 'Manual UPI', validate_upi, 'settings'),
        ('cashfree_enabled', 'Cashfree', cashfree.validate_shop, 'cashfree'),
    ):
        if not doc.get(field):
            continue
        try:
            validator(doc)
            ready = field != 'cashfree_enabled' or cashfree.available(doc)
            detail = 'Configuration checked. Complete a test payment separately.' if ready else 'The Cashfree profile is disabled. Ask the platform admin to review it.'
        except frappe.ValidationError as exc:
            ready, detail = False, str(exc)
        rows.append(dict(label=label, ready=ready, detail=detail, target=target, blocking=False))
        if ready:
            methods.append(label)
    if doc.get('cod_enabled'):
        ready = bool(doc.get('cod_cash_account') and doc.get('cod_mode_of_payment') and
            frappe.db.exists('Account', {'name': doc.cod_cash_account, 'company': doc.company,
                'is_group': 0, 'disabled': 0, 'account_type': 'Cash'}) and
            frappe.db.exists('Mode of Payment', {'name': doc.cod_mode_of_payment, 'type': 'Cash'}))
        rows.append(dict(label='Cash on Delivery', ready=ready,
            detail='Cash account and payment mode checked.' if ready else 'Select an active Company cash account and a Cash mode of payment.',
            target='settings', blocking=False))
        if ready:
            methods.append('Cash on Delivery')
    rows.append(dict(label='Usable payment method', ready=bool(methods),
        detail='Configured methods: ' + ', '.join(methods) if methods else 'No usable payment method. Configure Cash on Delivery, Manual UPI or Cashfree.',
        target='cashfree' if doc.get('cashfree_enabled') else 'settings', blocking=True))
    if doc.get('gst_enabled'):
        try:
            validate_gst(doc)
            ready, detail = True, 'Saved GST configuration passed validation. Tax classification still needs accountant confirmation.'
        except frappe.ValidationError as exc:
            ready, detail = False, str(exc)
        rows.append(dict(label='GST configuration', ready=ready, detail=detail, target='gst', blocking=True))
    if doc.get('delivery_enabled'):
        try:
            hours = availability(doc)
            rows.append(dict(label='Normal ordering right now', ready=hours['open'], detail=hours['message'],
                target='settings', blocking=not doc.get('scheduled_enabled')))
        except (ValueError, TypeError):
            rows.append(dict(label='Normal ordering right now', ready=False, detail='Correct the saved opening hours.', target='settings', blocking=True))
    return rows


def readiness(shop):
    require_shop(shop, "write")
    doc = frappe.get_doc("LC Shop", shop)
    checks = []

    def add(label, ready, detail, target="settings", blocking=False):
        checks.append(dict(label=label, ready=bool(ready), detail=detail, target=target, blocking=blocking))

    def account(name, root):
        return bool(name and frappe.db.exists("Account", {
            "name": name, "company": doc.company, "is_group": 0,
            "disabled": 0, "root_type": root,
        }))

    def member(role, user_role):
        users = frappe.get_all("LC Shop Member", filters={"shop": shop, "enabled": 1,
                                                       "membership_role": role}, pluck="user")
        return any(frappe.db.get_value("User", user, "enabled") and
                   user_role in frappe.get_roles(user) for user in users)

    add("Shop active and accepting orders", doc.status == "Active" and doc.accepting_orders,
        "Both Active status and Accept new orders must be enabled.", blocking=True)
    add("Owner assigned", member("Owner", "LC Shop Owner"),
        "Needs an enabled owner login, role and shop membership.", "people")
    add("Delivery person assigned", member("Delivery Person", "LC Delivery Person") or member("Owner", "LC Shop Owner"),
        "An enabled shop owner or rider can deliver. Assign orders separately.", "people")
    add("Location and delivery radius", shop_location(doc) and float(doc.service_radius_km or 0) > 0,
        "Save a valid shop map pin and a positive delivery radius.", blocking=True)
    warehouse = doc.warehouse and frappe.db.exists("Warehouse", {"name": doc.warehouse,
        "company": doc.company, "disabled": 0, "is_group": 0})
    cost = doc.cost_center and frappe.db.exists("Cost Center", {"name": doc.cost_center,
        "company": doc.company, "disabled": 0, "is_group": 0})
    add("Inventory accounts and warehouse", warehouse and cost and
        account(doc.stock_adjustment_account, "Expense") and doc.selling_price_list,
        "Needs a same-company warehouse, cost center, stock adjustment expense account and price list.", "inventory")
    checks.extend(checkout_checks(doc))
    add("Delivery mode enabled", doc.delivery_enabled or doc.scheduled_enabled,
        "Enable Normal delivery, Scheduled delivery, or both.", blocking=True)
    if doc.delivery_enabled:
        try:
            hours = normalize(doc.opening_hours_json)
            valid_hours = not hours or any(row["enabled"] for row in hours)
        except (ValueError, TypeError):
            valid_hours = False
        add("Normal ordering hours", valid_hours,
            "At least one day must allow ordering. No saved hours means unrestricted hours; this does not mean open right now.")
    if doc.scheduled_enabled:
        daily = frappe.db.exists("LC Delivery Schedule", {"shop": shop, "enabled": 1})
        dated = frappe.db.exists("LC Delivery Slot", {"shop": shop, "enabled": 1,
            "archived": 0, "ordering_end": [">", frappe.utils.now_datetime()]})
        add("Scheduled slots configured", daily or dated,
            "Needs an enabled daily schedule or future booking slot. Capacity and generation still need checking.")
    from local_commerce.services.owner import catalog
    # Bound the inspection; don't claim that unchecked products are unavailable.
    result = catalog(shop, status="Active")
    items = result["items"]
    usable = any(not row["lc_sold_out"] and float(row["stock"]["available"] or 0) > 0
                 and row["price"] is not None and float(row["price"]) > 0 for row in items)
    add("Priced product with sellable stock", usable,
        f"Checked {len(items)} of {result['total']} active products using stock reservations and fish expiry rules. "
        "Review remaining products and selling options in Products & stock.", "inventory")
    return {"checks": checks, "passed": sum(row["ready"] for row in checks), "total": len(checks)}
