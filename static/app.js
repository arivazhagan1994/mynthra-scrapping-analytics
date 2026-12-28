const columns = [
  "Product Name", "Product Description", "Discounted Price", "Original Price",
  "Discount Percentage", "Customer Rated Rating", "Customer Review Text",
  "Reviewer's Username", "Date of Review", "Reviewers Product Images",
];
let allRows = [];
const charts = {};

function number(value) {
  const parsed = Number(String(value || "").replace(/[^\d.-]/g, ""));
  return Number.isFinite(parsed) ? parsed : null;
}

function average(values) {
  const valid = values.filter((value) => value !== null);
  return valid.length ? valid.reduce((sum, value) => sum + value, 0) / valid.length : null;
}

function display(value, suffix = "") {
  return value === null ? "—" : `${value.toFixed(1)}${suffix}`;
}

function setStatus(message, isError = false) {
  const status = document.querySelector("#status");
  status.textContent = message;
  status.classList.toggle("error", isError);
}

function renderMetrics(rows) {
  document.querySelector("#metric-products").textContent = rows.length.toLocaleString();
  document.querySelector("#metric-price").textContent =
    display(average(rows.map((row) => number(row["Discounted Price"]))), " ₹");
  document.querySelector("#metric-discount").textContent =
    display(average(rows.map((row) => number(row["Discount Percentage"]))), "%");
  document.querySelector("#metric-rating").textContent =
    display(average(rows.map((row) => number(row["Customer Rated Rating"]))));
}

function createChart(id, config) {
  if (charts[id]) charts[id].destroy();
  const canvas = document.getElementById(id);
  if (window.Chart) charts[id] = new Chart(canvas, config);
}

function renderCharts(rows) {
  const products = rows.slice(0, 12);
  const labels = products.map((row) => row["Product Name"] || "Unnamed product");
  createChart("price-chart", {
    type: "bar",
    data: { labels, datasets: [
      { label: "Discounted price", data: products.map((row) => number(row["Discounted Price"])), backgroundColor: "#6154d9" },
      { label: "Original price", data: products.map((row) => number(row["Original Price"])), backgroundColor: "#c7c4f4" },
    ] },
    options: { responsive: true, maintainAspectRatio: false, scales: { y: { beginAtZero: true } } },
  });

  const discountBuckets = { "0–10%": 0, "11–20%": 0, "21–30%": 0, "31–50%": 0, "Over 50%": 0 };
  rows.forEach((row) => {
    const discount = number(row["Discount Percentage"]);
    if (discount === null) return;
    if (discount <= 10) discountBuckets["0–10%"] += 1;
    else if (discount <= 20) discountBuckets["11–20%"] += 1;
    else if (discount <= 30) discountBuckets["21–30%"] += 1;
    else if (discount <= 50) discountBuckets["31–50%"] += 1;
    else discountBuckets["Over 50%"] += 1;
  });
  createChart("discount-chart", {
    type: "doughnut",
    data: { labels: Object.keys(discountBuckets), datasets: [{ data: Object.values(discountBuckets), backgroundColor: ["#d9d7f4", "#aaa5eb", "#8179df", "#6154d9", "#372ca7"] }] },
    options: { responsive: true, maintainAspectRatio: false },
  });

  const ratings = { "1–2": 0, "2–3": 0, "3–4": 0, "4–5": 0 };
  rows.forEach((row) => {
    const rating = number(row["Customer Rated Rating"]);
    if (rating === null || rating < 1 || rating > 5) return;
    if (rating < 2) ratings["1–2"] += 1;
    else if (rating < 3) ratings["2–3"] += 1;
    else if (rating < 4) ratings["3–4"] += 1;
    else ratings["4–5"] += 1;
  });
  createChart("rating-chart", {
    type: "bar",
    data: { labels: Object.keys(ratings), datasets: [{ label: "Rows", data: Object.values(ratings), backgroundColor: "#12a88a" }] },
    options: { responsive: true, maintainAspectRatio: false, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } },
  });
}

function renderTable(rows) {
  const target = document.querySelector("#data-rows");
  target.replaceChildren();
  const query = document.querySelector("#search").value.trim().toLowerCase();
  const filtered = rows.filter((row) => columns.some((column) => String(row[column] || "").toLowerCase().includes(query)));
  filtered.forEach((row) => {
    const tr = document.createElement("tr");
    columns.forEach((column, index) => {
      const td = document.createElement("td");
      const value = row[column] || "";
      if (index === 9 && value) {
        value.split(",").map((image) => image.trim()).filter(Boolean).forEach((image) => {
          try {
            const parsed = new URL(image);
            if (parsed.protocol === "https:" || parsed.protocol === "http:") {
              const link = document.createElement("a");
              link.href = parsed.href;
              link.target = "_blank";
              link.rel = "noopener noreferrer";
              link.textContent = "View image";
              td.append(link);
              td.append(document.createTextNode(" "));
            }
          } catch { /* Ignore malformed image URLs. */ }
        });
      } else {
        td.textContent = value;
      }
      tr.append(td);
    });
    target.append(tr);
  });
  document.querySelector("#empty-state").hidden = filtered.length > 0;
  document.querySelector("#empty-state").textContent = rows.length
    ? "No rows match your search."
    : "No data loaded yet. Scrape the listing or load a CSV to begin.";
}

function render(rows) {
  allRows = rows;
  renderMetrics(rows);
  renderCharts(rows);
  renderTable(rows);
}

async function loadData() {
  const response = await fetch("/api/data");
  if (!response.ok) throw new Error("Could not load saved data.");
  const result = await response.json();
  render(result.rows);
}

document.querySelector("#scrape-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.currentTarget.querySelector("button");
  button.disabled = true;
  setStatus("Scraping public listing and product pages…");
  try {
    const response = await fetch("/api/scrape", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        url: document.querySelector("#url").value,
        limit: document.querySelector("#limit").value,
      }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Scrape failed.");
    await loadData();
    setStatus(`Scraped ${result.added} rows. ${result.total} rows are saved.`);
  } catch (error) {
    setStatus(error.message, true);
  } finally {
    button.disabled = false;
  }
});

document.querySelector("#upload-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = document.querySelector("#csv-file").files[0];
  if (!file) return;
  const form = new FormData();
  form.append("file", file);
  setStatus("Loading CSV…");
  try {
    const response = await fetch("/api/upload", { method: "POST", body: form });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "CSV upload failed.");
    await loadData();
    setStatus(`Loaded ${result.total} rows from CSV.`);
  } catch (error) {
    setStatus(error.message, true);
  }
});

document.querySelector("#search").addEventListener("input", () => renderTable(allRows));
loadData().catch((error) => setStatus(error.message, true));
