import ast
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock


class SetupReviewTests(TestCase):
    def setUp(self):
        self.auth = Mock()
        self.config = Mock()
        self.config.profile.return_value = {'company': 'Platform'}
        self.frappe = Mock()
        self.frappe.ValidationError = ValueError
        tree = ast.parse(Path('local_commerce/api/gst.py').read_text())
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'review_setup')
        fn.decorator_list = []
        scope = dict(frappe=self.frappe, config=self.config, require_platform=self.auth)
        exec(compile(ast.Module(body=[fn], type_ignores=[]), 'review', 'exec'), scope)
        self.review = scope['review_setup']

    def test_requires_platform_before_reading(self):
        self.auth.side_effect = PermissionError
        with self.assertRaises(PermissionError):
            self.review()
        self.config.profile.assert_not_called()

    def test_incomplete_platform_returns_issue_without_reviewing_shops(self):
        self.config.profile.side_effect = ValueError('Select a platform bank')
        result = self.review()
        self.assertFalse(result['checks'][0]['ready'])
        self.frappe.get_all.assert_not_called()

    def test_shop_drafts_checked_without_saving_or_enabling_in_database(self):
        self.frappe.get_all.return_value = [SimpleNamespace(name='vendor', shop_name='Vendor', company='Vendor')]
        doc = Mock(company='Vendor', gst_enabled=0)
        self.frappe.get_doc.return_value = doc
        self.config.validate_shop.side_effect = ValueError('Missing prepaid account')
        result = self.review()
        self.assertFalse(result['checks'][1]['ready'])
        self.config.validate_shop.assert_called_once_with(doc)
        doc.save.assert_not_called()
        self.frappe.db.set_value.assert_not_called()
