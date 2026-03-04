# Paperless-ngx Exporter

A custom dashboard for filtering, selecting, and exporting document info from **Paperless-ngx**. This tool bridges the gap between document storage and data analysis by flattening custom fields and mapping correspondent IDs to names.

## 🚀 Features
* **Secure Auth:** JWT-based authentication with a "First Login" password setup flow.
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
│       ├── login.html
│       └── setup_password.html
├── data/              # Created automatically (SQLite DB location)
├── .env               # Secrets and Configuration
├── docker-compose.yml
├── Dockerfile
└── requirements.txt
```
## 3. Configuration
Create a .env file in the root directory and populate with your value. **Do not wrap values in quotes.**
```text
PAPERLESS_URL=http://your_paperless_ip_here:8000
PAPERLESS_TOKEN=your_secret_api_token_here
SECRET_KEY=a_long_random_string_for_security
```

## 4. Deployment
Run these commands in your terminal from the root folder to build and launch the application:
### Build and start the exporter
```docker-compose up -d --build```

### View logs to confirm connection
```docker-compose logs -f exporter```

### If you update your files and need to force a refresh:
```docker-compose up -d --build --force-recreate```

## 5. Usage
The exporter follows these logic rules for searching and downloading data:
* **Access:** Navigate to http://localhost:3003.
* **Initial Login:** Use username **admin** and password **admin**. You will be prompted to set a secure password immediately.
* **Filtering:** Sidebar changes trigger automatic table updates via HTMX.
* **Selection:** Check boxes to "cherry-pick" documents for export.
* **Export Logic:**
*  If items are CHECKED: The app exports only those specific IDs.
*  If items are UNCHECKED: The app exports every document matching your current filters across all pages.
* **Data Mapping:** Correspondent IDs and Custom Field IDs are automatically converted to human-readable Names in the final CSV/Excel file.

# Disclaimer

I vibe-coded this to enable me to export stuff from paperless-ngx.  I make no warranties as to the performance or security of this software, nor do I make any commitments to maintain it beyond my own needs.
