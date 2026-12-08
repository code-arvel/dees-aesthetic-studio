import unittest
from unittest.mock import patch

from app import create_app
from app.catalog import CATALOG
from app.extensions import mongo


class ShopPageTests(unittest.TestCase):
    def setUp(self):
        with patch.object(mongo, 'init_app'):
            self.app = create_app({'TESTING': True, 'SECRET_KEY': 'test-key'})
        self.client = self.app.test_client()

    def test_shop_links_to_each_product(self):
        response = self.client.get('/shop')
        self.assertEqual(response.status_code, 200)
        for id in CATALOG:
            self.assertIn(f'href="/shop/{id}"'.encode(), response.data)

    def test_each_product_has_correct_details_and_quantity_controls(self):
        for id, product in CATALOG.items():
            with self.subTest(product=id):
                response = self.client.get(f'/shop/{id}')
                self.assertEqual(response.status_code, 200)
                self.assertIn(f'<h1 id="product-title">{product["name"]}</h1>'.encode(), response.data)
                self.assertIn(f'₦{product["price"]:,}'.encode(), response.data)
                self.assertIn(b'id="product-quantity"', response.data)
                self.assertIn(f'data-add="{id}"'.encode(), response.data)
                self.assertIn(b'id="shop-catalog"', response.data)

    def test_unknown_product_returns_not_found(self):
        self.assertEqual(self.client.get('/shop/not-a-product').status_code, 404)
