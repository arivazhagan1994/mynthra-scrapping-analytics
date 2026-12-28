from __future__ import annotations

import csv
import io
import os
from pathlib import Path

from flask import Flask, jsonify, render_template, request, send_file

from scraper import CSV_COLUMNS, MyntraScraper, ScrapeError

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
DATA_FILE = Path(__file__).parent / "data" / "myntra_products.csv"


def read_rows() -> list[dict]:
    if not DATA_FILE.exists():
        return []
    with DATA_FILE.open("r", encoding="utf-8-sig", newline="") as file:
        return [{column: row.get(column, "") for column in CSV_COLUMNS} for row in csv.DictReader(file)]


def write_rows(rows: list[dict]) -> None:
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    with DATA_FILE.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


@app.get("/")
def dashboard():
    return render_template("index.html")


@app.get("/api/data")
def api_data():
    return jsonify({"columns": CSV_COLUMNS, "rows": read_rows()})


@app.post("/api/scrape")
def api_scrape():
    payload = request.get_json(silent=True) or {}
    url = payload.get("url", "")
    try:
        limit = int(payload.get("limit", 10))
        if not 1 <= limit <= 25:
            raise ValueError("Product limit must be between 1 and 25.")
        new_rows = MyntraScraper().scrape(url, limit)
    except (ValueError, TypeError) as error:
        return jsonify({"error": str(error)}), 400
    except ScrapeError as error:
        return jsonify({"error": str(error)}), 502
    existing = read_rows()
    unique = {}
    for row in existing + new_rows:
        key = tuple(row.get(column, "") for column in CSV_COLUMNS)
        unique[key] = row
    saved = list(unique.values())
    write_rows(saved)
    return jsonify({"added": len(new_rows), "total": len(saved), "rows": new_rows})


@app.post("/api/upload")
def api_upload():
    uploaded = request.files.get("file")
    if not uploaded or not uploaded.filename.lower().endswith(".csv"):
        return jsonify({"error": "Choose a .csv file to upload."}), 400
    try:
        content = uploaded.stream.read().decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(content))
        if not reader.fieldnames or not set(CSV_COLUMNS).issubset(reader.fieldnames):
            return jsonify({"error": "CSV must include all dashboard column headings."}), 400
        rows = [{column: row.get(column, "") for column in CSV_COLUMNS} for row in reader]
    except (UnicodeDecodeError, csv.Error) as error:
        return jsonify({"error": f"Could not read CSV: {error}"}), 400
    write_rows(rows)
    return jsonify({"total": len(rows)})


@app.get("/download")
def download_csv():
    if not DATA_FILE.exists():
        write_rows([])
    return send_file(DATA_FILE, mimetype="text/csv", as_attachment=True, download_name="myntra_products.csv")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False)
