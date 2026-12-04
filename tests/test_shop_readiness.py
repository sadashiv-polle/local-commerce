import importlib.util
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.frappe = Mock()
        self.frappe.ValidationError = ValueError
        self.guard = Mock()
        self.doc = SimpleNamespace(company='Company', status='Active', accepting_orders=1,
            service_radius_km=5, warehouse='Warehouse', cost_center='Cost', stock_adjustment_account='Expense',
            selling_price_list='Prices', cod_enabled=1, cod_cash_account='Cash', cod_mode_of_payment='Cash',
            upi_enabled=0, cashfree_enabled=0, delivery_enabled=1, scheduled_enabled=0, opening_hours_json='')
        self.frappe.get_doc.return_value = self.doc
        self.doc.get = lambda key: getattr(self.doc, key, None)
        self.cashfree = SimpleNamespace(validate_shop=Mock(), available=Mock(return_value=True))
        self.gst = Mock()
        self.frappe.get_all.return_value = ['owner']
        self.frappe.get_roles.return_value = ['LC Shop Owner', 'LC Delivery Person']
        self.frappe.db.exists.return_value = True
        catalog = Mock(return_value={'items': [{'lc_sold_out': False, 'stock': {'available': 2}, 'price': 50}], 'total': 1})
        modules = {'frappe': self.frappe, 'local_commerce.permissions.scope': SimpleNamespace(require_shop=self.guard),
            'frappe.utils': SimpleNamespace(now_datetime=lambda: __import__('datetime').datetime(2026, 12, 4, 12)),
            'local_commerce.services.payments': SimpleNamespace(cashfree=self.cashfree),
            'local_commerce.services.manual_upi': SimpleNamespace(validate=Mock()),
            'local_commerce.services.gst.config': SimpleNamespace(validate_shop=self.gst),
            'local_commerce.services.locations': SimpleNamespace(shop_location=lambda d: {'latitude': 1}),
            'local_commerce.services.owner': SimpleNamespace(catalog=catalog)}
        self.patch = patch.dict(sys.modules, modules)
        self.patch.start(); self.addCleanup(self.patch.stop)
        spec = importlib.util.spec_from_file_location('readiness_test', Path('local_commerce/services/shop_readiness.py'))
        self.module = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.module)

    def test_shop_write_access_required_before_reading_shop(self):
        self.guard.side_effect = PermissionError
        with self.assertRaises(PermissionError): self.module.readiness('shop')
        self.frappe.get_doc.assert_not_called()

    def test_ready_configuration(self):
        result = self.module.readiness('shop')
        self.assertEqual(result['passed'], result['total'])

    def test_disabled_modes_and_payment_are_flagged(self):
        self.doc.cod_enabled = 0; self.doc.delivery_enabled = 0
        result = self.module.readiness('shop')
        flags = {row['label']: row['ready'] for row in result['checks']}
        self.assertFalse(flags['Usable payment method'])
        self.assertFalse(flags['Delivery mode enabled'])

    def test_cashfree_disabled_profile_blocks_only_when_no_other_method(self):
        self.doc.cashfree_enabled = 1
        self.cashfree.available.return_value = False
        for cod in (0, 1):
            self.doc.cod_enabled = cod
            rows = self.module.checkout_checks(self.doc)
            flags = {row['label']: row['ready'] for row in rows}
            self.assertFalse(flags['Cashfree'])
            self.assertEqual(flags['Usable payment method'], bool(cod))

    def test_validation_errors_are_actionable_without_writes(self):
        self.doc.cashfree_enabled = 1
        self.cashfree.validate_shop.side_effect = ValueError('Select a Bank type Mode of Payment')
        self.doc.gst_enabled = 1
        self.gst.side_effect = ValueError('Select the GST supply treatment before enabling')
        rows = self.module.checkout_checks(self.doc)
        gst = next(row for row in rows if row['label'] == 'GST configuration')
        self.assertTrue(gst['blocking'])
        self.assertFalse(gst['ready'])
        self.assertIn('supply treatment', gst['detail'])
        self.frappe.db.set_value.assert_not_called()

    def test_unexpected_validator_failure_is_not_reported_as_ready(self):
        self.doc.cashfree_enabled = 1
        self.cashfree.validate_shop.side_effect = RuntimeError('Database unavailable')
        with self.assertRaises(RuntimeError):
            self.module.checkout_checks(self.doc)

    def test_invalid_cash_account_is_not_usable(self):
        self.frappe.db.exists.return_value = False
        rows = self.module.checkout_checks(self.doc)
        self.assertFalse(next(row['ready'] for row in rows if row['label'] == 'Usable payment method'))

    def test_closed_normal_hours_do_not_block_scheduled_ordering(self):
        from local_commerce.services.shop_hours import DAYS
        self.doc.opening_hours_json = [dict(day=day, enabled=True, opens='18:00', closes='21:00') for day in DAYS]
        for scheduled in (0, 1):
            self.doc.scheduled_enabled = scheduled
            rows = self.module.checkout_checks(self.doc)
            hours = next(row for row in rows if row['label'] == 'Normal ordering right now')
            self.assertFalse(hours['ready'])
            self.assertEqual(hours['blocking'], not scheduled)
