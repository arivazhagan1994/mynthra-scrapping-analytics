import unittest

from bs4 import BeautifulSoup

from scraper import _discount, _extract_reviews, _parse_listing, _product_from_json, validate_myntra_url


class ScraperParsingTests(unittest.TestCase):
    def test_only_myntra_urls_are_accepted(self):
        self.assertEqual(validate_myntra_url("https://www.myntra.com/men-tshirts"), "https://www.myntra.com/men-tshirts")
        with self.assertRaises(ValueError):
            validate_myntra_url("https://example.com/")
        with self.assertRaises(ValueError):
            validate_myntra_url("file:///etc/passwd")
        with self.assertRaises(ValueError):
            validate_myntra_url(None)

    def test_discount_is_calculated_when_not_supplied(self):
        self.assertEqual(_discount("750", "1000"), "25")
        self.assertEqual(_discount("", "1000"), "")

    def test_structured_product_fields_and_review_are_extracted(self):
        product = _product_from_json(
            {
                "name": "Cotton T-shirt",
                "description": "A crew neck tee",
                "price": "799",
                "mrp": "999",
                "aggregateRating": {"ratingValue": "4.2"},
            }
        )
        self.assertEqual(product["Product Name"], "Cotton T-shirt")
        self.assertEqual(product["Discount Percentage"], "20.02")
        self.assertEqual(product["Customer Rated Rating"], "4.2")

        review = {
            "reviewBody": "Good fit",
            "author": {"name": "public-user"},
            "datePublished": "2026-01-02",
            "image": ["https://example.com/review.jpg"],
        }
        parsed = _extract_reviews(BeautifulSoup("", "html.parser"), [review])
        self.assertEqual(parsed[0]["Customer Review Text"], "Good fit")
        self.assertEqual(parsed[0]["Reviewer's Username"], "public-user")
        self.assertEqual(parsed[0]["Reviewers Product Images"], "https://example.com/review.jpg")

    def test_listing_product_cards_are_parsed(self):
        html = """
        <div class="product-base">
          <a href="/tshirt/123/buy"></a><h3 class="product-brand">Brand</h3>
          <h4 class="product-product">Printed Tee</h4>
          <span class="product-discountedPrice">Rs. 700</span>
          <span class="product-strike">Rs. 1000</span>
          <span class="product-discountPercentage">(30% OFF)</span>
        </div>
        """
        products = _parse_listing(BeautifulSoup(html, "html.parser"), [])
        self.assertEqual(len(products), 1)
        self.assertEqual(products[0]["Product Name"], "Brand Printed Tee")
        self.assertEqual(products[0]["Discount Percentage"], "30")


if __name__ == "__main__":
    unittest.main()
