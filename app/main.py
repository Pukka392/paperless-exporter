import os
import requests
import pandas as pd
import math
import logging
from typing import Optional, List
from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.templating import Jinja2Templates
from sqlmodel import Session, select
from .database import engine, SavedSearch, create_db_and_tables

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
app = FastAPI()
templates = Jinja2Templates(directory="app/templates")

PAPERLESS_URL = os.getenv("PAPERLESS_URL", "http://localhost:8000").rstrip('/')
PAPERLESS_TOKEN = os.getenv("PAPERLESS_TOKEN", "")

@app.on_event("startup")
def on_startup():
    if not os.path.exists("./data"):
        os.makedirs("./data")
    create_db_and_tables()

def get_headers():
    return {"Authorization": f"Token {PAPERLESS_TOKEN}"}

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    with Session(engine) as session:
        saved_searches = session.exec(select(SavedSearch)).all()
    
    headers = get_headers()
    try:
        tags = requests.get(f"{PAPERLESS_URL}/api/tags/", headers=headers).json().get('results', [])
        types = requests.get(f"{PAPERLESS_URL}/api/document_types/", headers=headers).json().get('results', [])
        corres = requests.get(f"{PAPERLESS_URL}/api/correspondents/", headers=headers).json().get('results', [])
    except Exception as e:
        print(f"Metadata Fetch Error: {e}")
        tags, types, corres = [], [], []
        
    return templates.TemplateResponse("index.html", {
        "request": request, 
        "saved_searches": saved_searches,
        "tags": tags,
        "types": types,
        "correspondents": corres
    })

@app.post("/search")
async def search(
    request: Request, 
    query: str = Form(""), 
    tag: str = Form(""),
    doc_type: str = Form(""),
    correspondent: str = Form(""),
    created_start: str = Form(""),
    created_end: str = Form(""),
    page: int = Form(1)
):
    headers = get_headers()
    
    # 1. Fetch Correspondents first to create a Name Map
    corres_resp = requests.get(f"{PAPERLESS_URL}/api/correspondents/", headers=headers).json()
    corres_map = {c['id']: c['name'] for c in corres_resp.get('results', [])}

    # 2. Build Search Params
    params = {"ordering": "-created", "page": page}
    if query.strip(): params["title__icontains"] = query.strip()
    if tag: params["tags__id__all"] = tag
    if doc_type: params["document_type__id"] = doc_type
    if correspondent: params["correspondent__id"] = correspondent
    if created_start: params["created__date__gte"] = created_start
    if created_end: params["created__date__lte"] = created_end
    
    # 3. Get Documents
    resp = requests.get(f"{PAPERLESS_URL}/api/documents/", headers=headers, params=params)
    data = resp.json()
    docs = data.get('results', [])
    
    # 4. Inject the Name into each doc object manually
    for doc in docs:
        c_id = doc.get('correspondent')
        doc['correspondent_name'] = corres_map.get(c_id, "None")

    total_count = data.get('count', 0)
    total_pages = math.ceil(total_count / 50)
    
    return templates.TemplateResponse("table_rows.html", {
        "request": request, 
        "docs": docs,
        "current_page": page,
        "total_pages": total_pages,
        "PAPERLESS_URL": PAPERLESS_URL
    })

@app.post("/save-search")
async def save_search(
    name: str = Form(...), 
    query: str = Form(""), 
    tag: str = Form(""),
    doc_type: str = Form(""),
    correspondent: str = Form(""),
    created_start: str = Form(""),
    created_end: str = Form("")
):
    with Session(engine) as session:
        new_search = SavedSearch(
            name=name, query_string=query, tag_filter=tag,
            doc_type=doc_type, correspondent=correspondent,
            created_start=created_start, created_end=created_end
        )
        session.add(new_search)
        session.commit()
        session.refresh(new_search)
    
    # Return sidebar item
    return HTMLResponse(content=f"""
        <li class="group flex justify-between items-center p-2 hover:bg-slate-800 rounded cursor-pointer transition text-sm" id="search-{new_search.id}">
            <div onclick="applySearch('{new_search.query_string or ''}', '{new_search.tag_filter or ''}', '{new_search.doc_type or ''}', '{new_search.correspondent or ''}', '{new_search.created_start or ''}', '{new_search.created_end or ''}')">
                <strong class="block">{new_search.name}</strong>
            </div>
            <button hx-delete="/delete-search/{new_search.id}" hx-target="#search-{new_search.id}" hx-swap="outerHTML" class="opacity-0 group-hover:opacity-100 text-slate-400 hover:text-red-400 px-2 text-lg transition">&times;</button>
        </li>
    """)

@app.delete("/delete-search/{search_id}")
async def delete_search(search_id: int):
    with Session(engine) as session:
        item = session.get(SavedSearch, search_id)
        if item:
            session.delete(item)
            session.commit()
    return HTMLResponse(content="")

@app.get("/export/{format}")
async def export(
    format: str, 
    ids: Optional[str] = None, 
    query: str = "", 
    tag: str = "", 
    doc_type: str = "", 
    correspondent: str = "", 
    created_start: str = "", 
    created_end: str = ""
):
    headers = get_headers()
    
    # 1. Fetch Mappings for Names (Correspondents & Custom Fields)
    # This ensures "ID 5" becomes "Amazon" and "ID 1" becomes "Invoice Number"
    corres_resp = requests.get(f"{PAPERLESS_URL}/api/correspondents/", headers=headers).json()
    corres_map = {c['id']: c['name'] for c in corres_resp.get('results', [])}
    
    field_resp = requests.get(f"{PAPERLESS_URL}/api/custom_fields/", headers=headers).json()
    field_map = {f['id']: f['name'] for f in field_resp.get('results', [])}

    # 2. Gather Document Data (same as before)
    all_data = []
    if ids:
        for doc_id in ids.split(','):
            resp = requests.get(f"{PAPERLESS_URL}/api/documents/{doc_id}/", headers=headers)
            if resp.status_code == 200: all_data.append(resp.json())
    else:
        params = {"ordering": "-created", "page": 1}
        # ... (filter logic remains the same) ...
        if query.strip(): params["title__icontains"] = query.strip()
        if tag: params["tags__id__all"] = tag
        if doc_type: params["document_type__id"] = doc_type
        if correspondent: params["correspondent__id"] = correspondent
        if created_start: params["created__date__gte"] = created_start
        if created_end: params["created__date__lte"] = created_end

        while True:
            resp = requests.get(f"{PAPERLESS_URL}/api/documents/", headers=headers, params=params)
            data = resp.json()
            all_data.extend(data.get('results', []))
            if not data.get('next'): break
            params["page"] += 1

    # 3. Process data for the Spreadsheet
    processed_list = []
    for doc in all_data:
        # Basic Info
        row = {
            "ID": doc.get("id"),
            "Title": doc.get("title"),
            "Correspondent": corres_map.get(doc.get("correspondent"), "None"),
            "Created Date": doc.get("created", "")[:10],
            "Added Date": doc.get("added", "")[:10],
        }
        
        # Add Custom Fields
        # Paperless returns custom_fields as a list: [{"field": 1, "value": "123"}, ...]
        for cf in doc.get("custom_fields", []):
            field_name = field_map.get(cf['field'], f"Field_{cf['field']}")
            row[field_name] = cf['value']
            
        processed_list.append(row)

    if not processed_list:
        raise HTTPException(status_code=404, detail="No data found")

    # 4. Create File
    df = pd.DataFrame(processed_list)
    file_path = f"export.{format}"
    
    if format == "csv":
        df.to_csv(file_path, index=False)
    else:
        df.to_excel(file_path, index=False)
        
    return FileResponse(file_path, filename=f"paperless_export.{format}")