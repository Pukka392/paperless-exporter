import csv
import io
import os
import requests
import pandas as pd
import math
import logging
import jwt
from datetime import datetime, timedelta
from typing import Optional, List
from fastapi import FastAPI, Request, Form, HTTPException, Depends, status, Response
from fastapi.responses import HTMLResponse, FileResponse, RedirectResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from sqlmodel import Session, select, SQLModel, Field
from passlib.context import CryptContext
from .database import engine, SavedSearch, User, create_db_and_tables
from dotenv import load_dotenv

# --- Configuration & Logging ---
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY", "p@perless-ex_porter-v1-secret-$(date +%s)")
ALGORITHM = "HS256"
PAPERLESS_URL = os.getenv("PAPERLESS_URL", "http://localhost:8000").rstrip('/')
PAPERLESS_TOKEN = os.getenv("PAPERLESS_TOKEN", "")

# Import your existing engine/models from your database file
from .database import engine, SavedSearch, create_db_and_tables

# --- Security Setup ---
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
app = FastAPI()
templates = Jinja2Templates(directory="app/templates")

# --- Startup ---
@app.on_event("startup")
def on_startup():
    if not os.path.exists("./data"):
        os.makedirs("./data")
    
    # Create all tables (SavedSearch AND User)
    SQLModel.metadata.create_all(engine)
    
    # Initialize default admin if not exists
    with Session(engine) as session:
        admin = session.exec(select(User).where(User.username == "admin")).first()
        if not admin:
            session.add(User(
                username="admin", 
                hashed_password=pwd_context.hash("admin"), 
                is_first_login=True
            ))
            session.commit()

# --- Auth Dependencies ---
async def get_current_user(request: Request):
    token = request.cookies.get("access_token")
    if not token:
        # We raise a custom error code (e.g., 401)
        raise HTTPException(status_code=401, detail="Not logged in")
    
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise HTTPException(status_code=401, detail="Invalid session")
        return username
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Session expired")

def get_headers():
    return {"Authorization": f"Token {PAPERLESS_TOKEN}"}

# --- Auth Routes ---

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})

@app.post("/login")
async def login(response: Response, username: str = Form(...), password: str = Form(...)):
    with Session(engine) as session:
        user = session.exec(select(User).where(User.username == username)).first()
        if not user or not pwd_context.verify(password, user.hashed_password):
            return RedirectResponse(url="/login?error=1", status_code=303)

        token = jwt.encode({"sub": username, "exp": datetime.utcnow() + timedelta(hours=24)}, SECRET_KEY, algorithm=ALGORITHM)
        target = "/setup-password" if user.is_first_login else "/"
        resp = RedirectResponse(url=target, status_code=303)
        resp.set_cookie(key="access_token", value=token, httponly=True)
        return resp

@app.get("/setup-password", response_class=HTMLResponse)
async def setup_page(request: Request, user = Depends(get_current_user)):
    # Redirect if not logged in
    if isinstance(user, RedirectResponse):
        return user
    return templates.TemplateResponse("setup_password.html", {"request": request})

@app.post("/setup-password")
async def update_password(
    request: Request, 
    new_password: str = Form(...), 
    confirm_password: str = Form(...),
    username = Depends(get_current_user)
):
    # CRITICAL: If get_current_user redirected us, we can't process the form.
    if isinstance(username, RedirectResponse):
        return username

    # 1. Check if passwords match
    if new_password != confirm_password:
        return templates.TemplateResponse("setup_password.html", {
            "request": request, 
            "error": "Passwords do not match! Please try again."
        })

    # 2. Save to Database
    with Session(engine) as session:
        # We use 'username' (the string) to find the user
        db_user = session.exec(select(User).where(User.username == username)).first()
        if db_user:
            db_user.hashed_password = pwd_context.hash(new_password)
            db_user.is_first_login = False
            session.add(db_user)
            session.commit()
            
            # Create a fresh token so they stay logged in
            return RedirectResponse(url="/", status_code=303)
            
    return RedirectResponse(url="/login", status_code=303)

@app.get("/logout")
async def logout():
    response = RedirectResponse(url="/login", status_code=302)
    response.delete_cookie("access_token")
    return response

@app.get("/", response_class=HTMLResponse)
async def index(request: Request, user = Depends(get_current_user)):
    if isinstance(user, RedirectResponse):
        return user

    with Session(engine) as session:
        saved_searches = session.exec(select(SavedSearch)).all()
    
    headers = get_headers()
    tags, types, corres = [], [], [] # Initialize as empty lists

    try:
        # Debugging: Let's see what Paperless is actually saying
        tags_resp = requests.get(f"{PAPERLESS_URL}/api/tags/", headers=headers)
        logger.info(f"Paperless Status: {tags_resp.status_code}")
        
        if tags_resp.status_code == 200:
            data = tags_resp.json()
            tags = data.get('results', [])
            logger.info(f"Found {len(tags)} tags")
        else:
            logger.error(f"Paperless API returned error: {tags_resp.text}")

        # Fetch other metadata
        types = requests.get(f"{PAPERLESS_URL}/api/document_types/", headers=headers).json().get('results', [])
        corres = requests.get(f"{PAPERLESS_URL}/api/correspondents/", headers=headers).json().get('results', [])
        
    except Exception as e:
        logger.error(f"Metadata Fetch Error: {e}")
        
    return templates.TemplateResponse("index.html", {
        "request": request, 
        "saved_searches": saved_searches,
        "tags": tags,
        "types": types,
        "correspondents": corres,
        "username": user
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
    page: int = Form(1),
    user: User = Depends(get_current_user)
):
    headers = get_headers()
    
    # 1. Get Correspondents to map IDs to Names
    corres_resp = requests.get(f"{PAPERLESS_URL}/api/correspondents/", headers=headers).json()
    corres_map = {c['id']: c['name'] for c in corres_resp.get('results', [])}

    # 2. Build Paperless API Parameters
    params = {"ordering": "-created", "page": page}
    if query.strip(): params["title__icontains"] = query.strip()
    if tag: params["tags__id__all"] = tag
    if doc_type: params["document_type__id"] = doc_type
    if correspondent: params["correspondent__id"] = correspondent
    if created_start: params["created__date__gte"] = created_start
    if created_end: params["created__date__lte"] = created_end

    # 3. Fetch the actual documents
    docs_resp = requests.get(f"{PAPERLESS_URL}/api/documents/", headers=headers, params=params)
    data = docs_resp.json()
    documents = data.get('results', [])

    # 4. Map the correspondent name onto the document object
    for d in documents:
        c_id = d.get('correspondent')
        d['correspondent_name'] = corres_map.get(c_id, "None")

    # 5. Build the HTML rows directly (or use a partial template)
    html_content = ""
    for doc in documents:
        html_content += f"""
        <tr class="border-b hover:bg-gray-50 transition">
            <td class="p-4"><input type="checkbox" name="selected_docs" value="{doc['id']}" class="rounded border-gray-300"></td>
            <td class="p-4 text-sm text-gray-500">{doc['id']}</td>
            <td class="p-4 text-sm font-medium text-gray-900">{doc['title']}</td>
            <td class="p-4 text-sm text-gray-600">{doc['correspondent_name']}</td>
            <td class="p-4 text-sm text-gray-500">{doc['created'][:10]}</td>
            <td class="p-4">
                <a href="{PAPERLESS_URL}/documents/{doc['id']}" target="_blank" class="text-indigo-600 hover:text-indigo-900 text-sm font-bold">View</a>
            </td>
        </tr>
        """
    
    if not documents:
        html_content = "<tr><td colspan='6' class='p-8 text-center text-gray-400'>No documents found match your filters.</td></tr>"

    return HTMLResponse(content=html_content)

@app.get("/export/{format}")
async def export_documents(
    format: str,
    query: str = "",
    tag: str = "",
    doc_type: str = "",
    correspondent: str = "",
    created_start: str = "",
    created_end: str = "",
    ids: str = None,
    user: User = Depends(get_current_user)
):
    headers = get_headers()
    
    # 1. Fetch Mapping Data (Names for IDs) - Tags removed
    cf_defs = requests.get(f"{PAPERLESS_URL}/api/custom_fields/", headers=headers).json()
    corr_defs = requests.get(f"{PAPERLESS_URL}/api/correspondents/", headers=headers).json()
    type_defs = requests.get(f"{PAPERLESS_URL}/api/document_types/", headers=headers).json()

    cf_map = {f['id']: f['name'] for f in cf_defs.get('results', [])}
    corr_map = {c['id']: c['name'] for c in corr_defs.get('results', [])}
    type_map = {t['id']: t['name'] for t in type_defs.get('results', [])}

    # 2. Build Search Params
    params = {"ordering": "-created", "page_size": 1000}
    if ids:
        params["id__in"] = ids
    else:
        if query: params["title__icontains"] = query
        if tag: params["tags__id__all"] = tag
        if doc_type: params["document_type__id"] = doc_type
        if correspondent: params["correspondent__id"] = correspondent
        if created_start: params["created__date__gte"] = created_start
        if created_end: params["created__date__lte"] = created_end

    # 3. Fetch Documents
    resp = requests.get(f"{PAPERLESS_URL}/api/documents/", headers=headers, params=params)
    docs = resp.json().get('results', [])

    # 4. Flatten Data
    export_data = []
    for d in docs:
        # Standard Fields with Name Mapping (Tags column removed)
        row = {
            "ID": d.get("id"),
            "Title": d.get("title"),
            "Correspondent": corr_map.get(d.get("correspondent"), "None"),
            "Document_Type": type_map.get(d.get("document_type"), "None"),
            "Created": d.get("created")[:10] if d.get("created") else "",
        }
        
        # Inject Custom Fields
        for cf in d.get("custom_fields", []):
            field_name = cf_map.get(cf.get("field"), f"Field_{cf.get('field')}")
            row[field_name] = cf.get("value")
            
        export_data.append(row)

    df = pd.DataFrame(export_data)

    # 5. Return File
    if format == "csv":
        stream = io.StringIO()
        df.to_csv(stream, index=False)
        return StreamingResponse(
            io.BytesIO(stream.getvalue().encode()),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=paperless_export.csv"}
        )
    
    elif format == "xlsx":
        stream = io.BytesIO()
        with pd.ExcelWriter(stream, engine='xlsxwriter') as writer:
            df.to_excel(writer, index=False)
        return StreamingResponse(
            io.BytesIO(stream.getvalue()),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=paperless_export.xlsx"}
        )

@app.exception_handler(HTTPException)
async def auth_exception_handler(request: Request, exc: HTTPException):
    if exc.status_code == 401:
        return RedirectResponse(url="/login")
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})