# Myntra scraping analytics

A local Flask application for collecting publicly rendered Myntra men's T-shirt product details into CSV and exploring the data in an interactive dashboard.

## Setup

Python 3.10+ is recommended.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
python app.py
```

On Linux, if Chromium reports missing system libraries, run
`.venv/bin/playwright install-deps chromium` (it may require administrator privileges).

Open <http://127.0.0.1:5000>.

## Use

- Enter `https://www.myntra.com/men-tshirts` and choose a product limit (the app caps it at 25).
- Scraping uses headless Chromium (Playwright) to render JavaScript, then BeautifulSoup to parse the resulting HTML. When a product page exposes a public "View all reviews" link, the scraper follows it and scrolls the review page until its height stabilizes (up to 12 scrolls) to collect lazy-loaded reviews. It waits between product pages and does not sign in, call undocumented APIs, or bypass access controls.
- Data is saved to `data/myntra_products.csv`. Download the CSV from the dashboard or replace the data by uploading a CSV with the dashboard's column headings.
- The dashboard displays product and review rows, searchable by text, plus price, discount, and rating charts.

The scraper runs on the same machine/container as Flask. In a remote VS Code or Codespaces workspace, Chromium uses that remote environment's network, not the network of the browser where you opened Myntra. If Myntra works in your local browser but the dashboard receives an unavailable page, run the app on your local machine/network. The site may also omit review details from its rendered public HTML; unavailable fields are left blank. Respect Myntra's terms, robots instructions, and applicable privacy rules; collect only data you are permitted to use. Reviewer names and image URLs can be personal data.

## Collected columns

`Product Name`, `Product Description`, `Discounted Price`, `Original Price`, `Discount Percentage`, `Customer Rated Rating`, `Customer Review Text`, `Reviewer's Username`, `Date of Review`, `Reviewers Product Images`

Each CSV row represents a publicly parsed review; a product without a parsed review is represented by one row with the review columns blank. Product values repeat for each review.
