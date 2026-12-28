import unittest

from bs4 import BeautifulSoup

from scraper import (
    _discount,
    _extract_reviews,
    _parse_listing,
    _product_from_html,
    _product_from_json,
    validate_myntra_url,
)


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
        <div class="product-base"><a data-refreshpage="true"
          href="tshirts/being-human/being-human-men-typography-printed-t-shirt/48523504/buy">
          <h3 class="product-brand">Being Human</h3>
          <h4 class="product-product">Men Typography Printed T-shirt</h4>
          <span class="product-discountedPrice">Rs. 296</span>
          <span class="product-strike">Rs. 899</span>
          <span class="product-discountPercentage">(67% OFF)</span>
        </a></div>
        """
        products = _parse_listing(BeautifulSoup(html, "html.parser"), [])
        self.assertEqual(len(products), 1)
        self.assertEqual(
            products[0]["Product Name"],
            "Being Human Men Typography Printed T-shirt",
        )
        self.assertEqual(
            products[0]["url"],
            "https://www.myntra.com/tshirts/being-human/being-human-men-typography-printed-t-shirt/48523504/buy",
        )
        self.assertEqual(products[0]["Discounted Price"], "296")
        self.assertEqual(products[0]["Original Price"], "899")
        self.assertEqual(products[0]["Discount Percentage"], "67")

    def test_myntra_product_page_fields_are_parsed(self):
        html = """
        <h1 class="pdp-title">Being Human</h1>
        <h1 class="pdp-name">Men Typography Printed T-shirt</h1>
        <span class="pdp-price"><strong>₹296</strong></span>
        <span class="pdp-mrp"><s>₹899</s></span>
        <span class="pdp-discount">(67% OFF)</span>
        <div class="index-flexRow index-averageRating"><span>4.4</span></div>
        """
        product = _product_from_html(BeautifulSoup(html, "html.parser"))
        self.assertEqual(product["Product Name"], "Being Human")
        self.assertEqual(product["Product Description"], "Men Typography Printed T-shirt")
        self.assertEqual(product["Discounted Price"], "296")
        self.assertEqual(product["Original Price"], "899")
        self.assertEqual(product["Discount Percentage"], "67")
        self.assertEqual(product["Customer Rated Rating"], "4.4")

    def test_myntra_review_markup_extracts_user_date_and_photo(self):
        html = """
        <div class="user-review-card">
          <div class="user-review-starWrapper"></div>
          <div class="user-review-reviewTextWrapper">
            It's amazing t shirt, The quality of t shirt is amazing
          </div>
          <div class="user-review-left">
            <span>Prasan Santak</span><span>11 June 2026</span>
          </div>
          <div class="user-review-photo"
               style="background-image: url(&quot;https://assets.myntassets.com/review.jpg&quot;);">
          </div>
        </div>
        """
        reviews = _extract_reviews(BeautifulSoup(html, "html.parser"), [])
        self.assertEqual(len(reviews), 1)
        self.assertEqual(
            reviews[0]["Customer Review Text"],
            "It's amazing t shirt, The quality of t shirt is amazing",
        )
        self.assertEqual(reviews[0]["Reviewer's Username"], "Prasan Santak")
        self.assertEqual(reviews[0]["Date of Review"], "11 June 2026")
        self.assertEqual(
            reviews[0]["Reviewers Product Images"],
            "https://assets.myntassets.com/review.jpg",
        )


if __name__ == "__main__":
    unittest.main()
