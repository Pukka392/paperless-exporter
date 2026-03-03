# Paperless-ngx Exporter

A custom dashboard for filtering, selecting, and exporting documents from **Paperless-ngx**. This tool bridges the gap between document storage and data analysis by flattening custom fields and mapping correspondent IDs to names.

## 🚀 Features
* **Faceted Search:** Real-time filtering by Title, Correspondent, Tags, and Types.
* **Flattened Exports:** CSV and Excel files include human-readable Correspondent names and individual columns for every Custom Field.
* **Surgical Export:** Toggle individual documents via checkboxes to export a custom selection.
* **HTMX Powered:** Fast, no-refresh pagination and searching.
* **Direct Links:** Jump straight back to the original document in Paperless-ngx.

---

# Setup Guide

Follow these steps to deploy and use your custom exporter tool.

---

## 1. Prerequisites
* **Docker & Docker Compose**: Installed on your host machine.
* **Paperless-ngx API Token**: Found in your Paperless settings under **Settings -> API Access**.

---

## 2. Directory Structure
Ensure your files are arranged as follows:

```text
project-folder/
├── app/
│   ├── database.py
│   ├── main.py
│   └── templates/
│       ├── index.html
│       └── table_rows.html
├── .env
├── docker-compose.yml
├── Dockerfile
└── requirements.txt
```
## 3. Configuration
Update the environment section in your docker-compose.yml file:
environment:
  - PAPERLESS_URL=http://your-paperless-ip:8000
  - PAPERLESS_TOKEN=your_secret_api_token

## 4. Deployment
Run these commands in your terminal from the root folder to build and launch the application:
### Build and start the exporter
```docker-compose up -d --build```

### If you update your files and need to force a refresh:
```docker-compose up -d --build --force-recreate```

## 5. Usage
The exporter follows these logic rules for searching and downloading data:
* **Access:** Navigate to http://localhost:3003.
* **Filtering:** Sidebar changes trigger automatic table updates via HTMX.
* **Selection:** Check boxes to "cherry-pick" documents for export.
* **Export Logic:**
*    If items are CHECKED: The app exports only those specific IDs.
*    If items are UNCHECKED: The app exports every document matching your current filters across all pages.
* **Data Mapping:** Correspondent IDs and Custom Field IDs are automatically converted to human-readable Names in the final CSV/Excel file.

# Disclaimer

I vibe-coded this to enable me to export stuff from paperless-ngx.  I make no warranties as to the performance or security of this software, nor do I make any commitments to maintain it beyond my own needs.