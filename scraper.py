"""Extract product and review information from publicly rendered page HTML."""

from __future__ import annotations

import json
import re
import time
from urllib.parse import urljoin, urlparse

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup

BASE_HOST = "myntra.com"
USER_AGENT = "MyntraScrappingAnalytics/1.0 (local EDA; respectful rate-limited requests)"
CSV_COLUMNS = [
    "Product Name",
    "Product Description",
    "Discounted Price",
    "Original Price",
    "Discount Percentage",
    "Customer Rated Rating",
    "Customer Review Text",
    "Reviewer's Username",
    "Date of Review",
    "Reviewers Product Images",
]
REVIEW_COLUMNS = CSV_COLUMNS[6:]


class ScrapeError(RuntimeError):
    """Raised when a page cannot be fetched or parsed for products."""


def validate_myntra_url(url: str) -> str:
    """Return a normalized Myntra URL, rejecting other hosts."""
    if not isinstance(url, str):
        raise ValueError("Enter a complete http(s) URL on myntra.com.")
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or parsed.hostname is None:
        raise ValueError("Enter a complete http(s) URL on myntra.com.")
    hostname = parsed.hostname.lower().rstrip(".")
    if hostname != BASE_HOST and not hostname.endswith("." + BASE_HOST):
        raise ValueError("Only myntra.com URLs can be scraped.")
    return parsed.geturl()


def _text(node) -> str:
    return " ".join(node.stripped_strings) if node else ""


def _money(value) -> str:
    if value is None:
        return ""
    if isinstance(value, dict):
        value = value.get("price", value.get("amount", ""))
    if isinstance(value, (int, float)):
        return str(value)
    found = re.search(r"\d[\d,]*(?:\.\d+)?", str(value))
    return found.group(0).replace(",", "") if found else ""


def _discount(discounted: str, original: str, provided: str = "") -> str:
    if provided:
        match = re.search(r"\d+(?:\.\d+)?", str(provided))
        if match:
            return match.group(0)
    try:
        current, previous = float(discounted), float(original)
        if previous > 0 and current <= previous:
            return str(round((previous - current) / previous * 100, 2)).rstrip("0").rstrip(".")
    except (TypeError, ValueError):
        pass
    return ""


def _walk_json(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk_json(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_json(child)


def _json_objects(soup: BeautifulSoup):
    for script in soup.find_all("script"):
        content = script.string or script.get_text()
        if not content:
            continue
        content = content.strip()
        if script.get("type") == "application/ld+json":
            try:
                yield from _walk_json(json.loads(content))
            except (json.JSONDecodeError, TypeError):
                continue
        elif "product" in content.lower() or "review" in content.lower():
            # Embedded application state is often an assignment rather than standalone JSON.
            candidates = re.findall(r"(\{.*\}|\[.*\])", content, re.DOTALL)
            for candidate in candidates:
                try:
                    yield from _walk_json(json.loads(candidate))
                except (json.JSONDecodeError, RecursionError):
                    continue


def _first(mapping: dict, *keys):
    for key in keys:
        value = mapping.get(key)
        if value not in (None, ""):
            return value
    return ""


def _product_from_json(item: dict) -> dict:
    name = _first(item, "name", "productName", "title")
    description = _first(item, "description", "productDescription")
    discounted = _money(_first(item, "lowPrice", "price", "discountedPrice", "sellingPrice"))
    original = _money(_first(item, "highPrice", "mrp", "originalPrice", "listPrice"))
    rating_value = item.get("aggregateRating", {})
    if isinstance(rating_value, dict):
        rating_value = _first(rating_value, "ratingValue", "rating")
    rating = _first(item, "rating", "averageRating", "ratingValue") or rating_value
    return {
        "Product Name": str(name).strip() if name else "",
        "Product Description": str(description).strip() if description else "",
        "Discounted Price": discounted,
        "Original Price": original,
        "Discount Percentage": _discount(
            discounted, original, _first(item, "discountPercent", "discountPercentage")
        ),
        "Customer Rated Rating": str(rating) if rating else "",
    }


def _extract_reviews(soup: BeautifulSoup, objects: list[dict]) -> list[dict]:
    reviews = []
    seen = set()
    for item in objects:
        review_body = _first(item, "reviewBody", "reviewText", "text", "comment")
        if not review_body:
            continue
        author = item.get("author", "")
        if isinstance(author, dict):
            author = _first(author, "name", "username")
        date = _first(item, "datePublished", "dateCreated", "reviewDate", "date")
        images = item.get("image", item.get("images", ""))
        if isinstance(images, list):
            images = ", ".join(str(image.get("url", "")) if isinstance(image, dict) else str(image) for image in images)
        row = {
            "Customer Review Text": str(review_body).strip(),
            "Reviewer's Username": str(author).strip(),
            "Date of Review": str(date).strip(),
            "Reviewers Product Images": str(images).strip(),
        }
        key = tuple(row.values())
        if key not in seen:
            reviews.append(row)
            seen.add(key)

    for text_node in soup.select(".user-review-reviewTextWrapper"):
        body = _text(text_node)
        if not body:
            continue

        review_card = None
        for ancestor in text_node.parents:
            review_texts = ancestor.select(".user-review-reviewTextWrapper")
            if len(review_texts) == 1 and ancestor.select_one(".user-review-left"):
                review_card = ancestor
                break

        reviewer_info = review_card.select_one(".user-review-left") if review_card else None
        reviewer_parts = reviewer_info.find_all("span", recursive=False) if reviewer_info else []
        author = _text(reviewer_parts[0]) if reviewer_parts else ""
        date = _text(reviewer_parts[1]) if len(reviewer_parts) > 1 else ""
        images = []
        if review_card:
            for image in review_card.select("img[src], img[data-src]"):
                image_url = image.get("src") or image.get("data-src")
                if image_url:
                    images.append(urljoin("https://www.myntra.com", image_url))
            for image in review_card.select("[style*='background-image']"):
                match = re.search(r"""url\(\s*['"]?(https?://[^'")]+)""", image.get("style", ""))
                if match:
                    images.append(match.group(1))

        row = {
            "Customer Review Text": body,
            "Reviewer's Username": author,
            "Date of Review": date,
            "Reviewers Product Images": ", ".join(dict.fromkeys(images)),
        }
        key = tuple(row.values())
        if key not in seen:
            reviews.append(row)
            seen.add(key)

    selectors = [
        ".detailed-reviews-user",
        "[data-testid='review-card']",
        ".review-card",
    ]
    cards = []
    for selector in selectors:
        cards.extend(soup.select(selector))
    for card in cards:
        body = _text(
            card.select_one(
                ".user-review-reviewTextWrapper, .user-review-reviewText, "
                "[itemprop='reviewBody'], .review-text"
            )
        ) or _text(card)
        if not body:
            continue
        author = _text(
            card.select_one(
                ".user-review-left span:first-child, .user-review-userInfo, "
                "[itemprop='author'], .reviewer-name"
            )
        )
        date_node = card.select_one(
            "time, .user-review-date, .user-review-left span:nth-child(2), "
            "[itemprop='datePublished']"
        )
        date = date_node.get("datetime", "") if date_node and date_node.name == "time" else _text(date_node)
        images = [
            urljoin("https://www.myntra.com", image.get("src") or image.get("data-src"))
            for image in card.select("img")
            if image.get("src") or image.get("data-src")
        ]
        row = {
            "Customer Review Text": body,
            "Reviewer's Username": author,
            "Date of Review": date,
            "Reviewers Product Images": ", ".join(images),
        }
        key = tuple(row.values())
        if key not in seen:
            reviews.append(row)
            seen.add(key)
    return reviews


def _product_from_html(soup: BeautifulSoup) -> dict:
    name = _text(soup.select_one("h1.pdp-title, h1.pdp-name, h1"))
    description = _text(
        soup.select_one(".pdp-product-description-content, .pdp-description-container, [itemprop='description']")
    ) or _text(soup.select_one("h1.pdp-name"))
    discounted = _money(
        _text(soup.select_one(".pdp-price strong, .pdp-price, [itemprop='price'], .product-discountedPrice"))
    )
    original = _money(_text(soup.select_one(".pdp-mrp s, .pdp-price s, .product-strike")))
    discount_text = _text(soup.select_one(".pdp-discount, .product-discountPercentage"))
    rating = _text(
        soup.select_one(
            ".index-averageRating span, .index-overallRating, .pdp-rating, "
            "[itemprop='ratingValue'], .product-ratingsContainer"
        )
    )
    return {
        "Product Name": name,
        "Product Description": description,
        "Discounted Price": discounted,
        "Original Price": original,
        "Discount Percentage": _discount(discounted, original, discount_text),
        "Customer Rated Rating": rating,
    }


def _parse_listing(soup: BeautifulSoup, json_objects: list[dict]) -> list[dict]:
    products = []
    seen_urls = set()
    for card in soup.select(".product-base, [data-testid='product-card'], .product-card"):
        link = card.select_one("a[href]")
        if not link:
            continue
        product_url = urljoin("https://www.myntra.com", link["href"])
        if product_url in seen_urls:
            continue
        seen_urls.add(product_url)
        name = _text(card.select_one(".product-product, h3.product-product, h4.product-product"))
        if not name:
            name = _text(card.select_one("h3, h2"))
        brand = _text(card.select_one(".product-brand"))
        if brand and name and not name.lower().startswith(brand.lower()):
            name = f"{brand} {name}"
        discounted = _money(_text(card.select_one(".product-discountedPrice, .product-price")))
        original = _money(_text(card.select_one(".product-strike")))
        discount_text = _text(card.select_one(".product-discountPercentage"))
        rating = _text(card.select_one(".product-ratingsContainer, .product-rating"))
        products.append(
            {
                "url": product_url,
                "Product Name": name,
                "Product Description": "",
                "Discounted Price": discounted,
                "Original Price": original,
                "Discount Percentage": _discount(discounted, original, discount_text),
                "Customer Rated Rating": rating,
            }
        )

    for item in json_objects:
        product = _product_from_json(item)
        product_url = _first(item, "url", "productUrl")
        if not product_url or not product["Product Name"]:
            continue
        product_url = urljoin("https://www.myntra.com", str(product_url))
        if product_url in seen_urls:
            continue
        seen_urls.add(product_url)
        products.append({"url": product_url, **product})
    return products


class MyntraScraper:
    def __init__(
        self,
        delay_seconds: float = 1.0,
        timeout_seconds: float = 20.0,
        render_wait_ms: int = 2500,
    ):
        self.delay_seconds = delay_seconds
        self.timeout_seconds = timeout_seconds
        self.render_wait_ms = render_wait_ms

    def _get_html(self, page, url: str) -> str:
        try:
            response = page.goto(
                validate_myntra_url(url),
                wait_until="domcontentloaded",
                timeout=int(self.timeout_seconds * 1000),
            )
        except PlaywrightError as error:
            raise ScrapeError(f"Could not load Myntra page in Chromium: {error}") from error
        if response and response.status >= 400:
            raise ScrapeError(f"Myntra returned HTTP {response.status}.")
        try:
            validate_myntra_url(page.url)
        except ValueError as error:
            raise ScrapeError("Myntra redirected outside myntra.com; navigation stopped.") from error
        page.wait_for_timeout(self.render_wait_ms)
        return page.content()

    def _load_review_page(self, page, review_url: str) -> BeautifulSoup:
        self._get_html(page, review_url)
        previous_height = -1
        stable_scrolls = 0
        for _ in range(12):
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(600)
            height = page.evaluate("document.body.scrollHeight")
            if height == previous_height:
                stable_scrolls += 1
                if stable_scrolls >= 2:
                    break
            else:
                stable_scrolls = 0
                previous_height = height
        return BeautifulSoup(page.content(), "html.parser")

    def scrape(self, listing_url: str, max_products: int = 10) -> list[dict]:
        listing_url = validate_myntra_url(listing_url)
        max_products = max(1, min(int(max_products), 25))
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                try:
                    context = browser.new_context(user_agent=USER_AGENT)
                    page = context.new_page()
                    listing_html = self._get_html(page, listing_url)
                    listing_soup = BeautifulSoup(listing_html, "html.parser")
                    page_title = _text(listing_soup.title).lower()
                    page_text = _text(listing_soup.body).lower()
                    if any(message in page_title or message in page_text for message in (
                        "site maintenance",
                        "oops! something went wrong",
                        "contact your administrator",
                    )):
                        raise ScrapeError(
                            "Myntra returned a maintenance or unavailable page; no scraping was attempted."
                        )
                    json_objects = list(_json_objects(listing_soup))
                    products = _parse_listing(listing_soup, json_objects)[:max_products]
                    if not products:
                        raise ScrapeError(
                            "No product cards were found after rendering the page in Chromium."
                        )

                    rows = []
                    for index, product in enumerate(products):
                        if index:
                            time.sleep(self.delay_seconds)
                        detail_html = self._get_html(page, product["url"])
                        detail_soup = BeautifulSoup(detail_html, "html.parser")

                        detail_objects = list(_json_objects(detail_soup))
                        structured = {}
                        for item in detail_objects:
                            candidate = _product_from_json(item)
                            for key, value in candidate.items():
                                if value and not structured.get(key):
                                    structured[key] = value
                        html_product = _product_from_html(detail_soup)
                        for key in CSV_COLUMNS[:6]:
                            product[key] = product.get(key) or structured.get(key) or html_product.get(key, "")
                        reviews = _extract_reviews(detail_soup, detail_objects)

                        all_reviews_link = detail_soup.select_one(
                            "a.detailed-reviews-allReviews[href]"
                        )
                        if all_reviews_link:
                            review_url = urljoin(product["url"], all_reviews_link["href"])
                            review_soup = self._load_review_page(page, review_url)
                            all_reviews = _extract_reviews(
                                review_soup, list(_json_objects(review_soup))
                            )
                            seen_reviews = {tuple(review.values()) for review in reviews}
                            reviews.extend(
                                review for review in all_reviews
                                if tuple(review.values()) not in seen_reviews
                            )

                        if not reviews:
                            reviews = [{column: "" for column in REVIEW_COLUMNS}]
                        for review in reviews:
                            rows.append({column: product.get(column, "") for column in CSV_COLUMNS[:6]} | review)
                    return rows
                finally:
                    browser.close()
        except PlaywrightError as error:
            raise ScrapeError(
                "Could not launch Chromium. Install the browser with "
                "`.venv/bin/playwright install chromium` and, on Linux, its system "
                "libraries with `.venv/bin/playwright install-deps chromium`."
            ) from error
