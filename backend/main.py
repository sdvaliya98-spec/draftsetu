from fastapi import FastAPI, Request, Depends, status, Response
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text, or_
from sqlalchemy.orm import Session
import os
import sys
import logging
from datetime import datetime
from dotenv import load_dotenv
from backend.utils.maintenance import backup_database, cleanup_old_outputs, cleanup_temp_previews
from backend.utils.slug import get_template_slug

from backend.core.config import settings
from backend.core.constants import DEMO_DATASET_DIR

"""
DraftSetu Backend Application Main Entrypoint.
Production-ready FastAPI application with Razorpay payment gateway integration.
Last updated: 2024-05-22
"""
# Ensure backend directory is in sys.path
BASE_DIR = settings.BASE_DIR
if BASE_DIR not in sys.path:
    sys.path.append(BASE_DIR)

# Load Environment
load_dotenv()

# Local Imports
from backend import models, database
from backend.routers import auth, documents, templates, menu, pages, admin, demo_datasets, wallet, jantri

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger("backend")
START_TIME = datetime.utcnow()

# Initialize Database (serialized across processes; skipped in forked workers when Gunicorn master initialized schema)
if os.getenv("DRAFTSETU_SCHEMA_READY") != "1":
    database.initialize_database_schema(database.engine)

from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup logic
    logger.info("🚀 Backend server starting up...")
    
    # 1. Automatic Backup
    backup_database()
    
    # 2. Cleanup Old Files
    cleanup_old_outputs(days=7)
    cleanup_temp_previews(all_files=True)
    
    # 2.5 Jantri Scan Job Startup Recovery (Lease & Heartbeat Safe)
    try:
        from backend.services.jantri_scanner import (
            reset_jantri_worker_shutdown,
            recover_stale_jantri_jobs,
            kick_worker_dispatcher,
        )
        reset_jantri_worker_shutdown()
        with database.SessionLocal() as recovery_db:
            rec_stats = recover_stale_jantri_jobs(recovery_db)
            if rec_stats["recovered_jobs"] or rec_stats["recovered_docs"] or rec_stats["skipped_live_jobs"]:
                logger.info(f"✅ Jantri startup recovery summary: {rec_stats}")
            has_queued = recovery_db.query(models.JantriScanJob.id).filter(
                models.JantriScanJob.status.in_(["QUEUED", "PENDING"])
            ).first()
            if has_queued:
                kick_worker_dispatcher()
    except Exception as rec_err:
        logger.warning(f"⚠️ Jantri startup recovery warning: {rec_err}")
    
    # Directory Diagnostics
    logger.info("--- Directory Diagnostics ---")
    for d in settings.ALL_DIRS:
        exists = os.path.exists(d)
        logger.info(f"{'✅' if exists else '📁'} {d}")
        if not exists:
            os.makedirs(d)
            logger.info(f"   Created missing directory.")

    # Demo Dataset Diagnostics & Validation
    logger.info("[INFO] Demo Dataset Directory:")
    logger.info(str(DEMO_DATASET_DIR))
    logger.info("--- Demo Dataset Validation ---")
    if DEMO_DATASET_DIR.exists() and DEMO_DATASET_DIR.is_dir():
        import json
        dataset_files = sorted(list(DEMO_DATASET_DIR.glob("*.json")))
        logger.info(f"Discovered {len(dataset_files)} dataset files.")
        for f in dataset_files:
            try:
                with open(f, "r", encoding="utf-8") as file_obj:
                    json.load(file_obj)
                logger.info(f"✅ {f.name}: Valid JSON")
            except Exception as e:
                logger.error(f"❌ {f.name}: Invalid JSON or read error: {e}")
    else:
        logger.warning(f"⚠️ Demo dataset directory does not exist or is not a directory: {DEMO_DATASET_DIR}")

    # Database Diagnostics
    logger.info("--- Database Diagnostics ---")
    try:
        db = database.SessionLocal()
        db.execute(text("SELECT 1"))
        
        is_postgres = "postgresql" in settings.DATABASE_URL
        if not is_postgres:
            # Query SQLite-specific configurations
            mode_res = db.execute(text("PRAGMA journal_mode;")).fetchone()
            journal_mode = mode_res[0] if mode_res else "unknown"
            db_path = settings.DATABASE_URL.split('///')[-1]
            wal_enabled = (journal_mode.lower() == "wal")
            
            logger.info(f"✅ SQLite Database connected: {db_path}")
            logger.info(f"📊 SQLite Journal Mode: {journal_mode}")
            logger.info(f"📊 SQLite WAL Enabled Status: {wal_enabled}")
        else:
            db_host = settings.DATABASE_URL.split("@")[-1] if "@" in settings.DATABASE_URL else "PostgreSQL"
            logger.info(f"✅ PostgreSQL Database connected: {db_host}")
        
        # Migration logic (Fallback manual updates if ensure_schema_up_to_date failed)
        try:
            db.execute(text("ALTER TABLE db_templates ADD COLUMN file_path VARCHAR"))
            db.commit()
            logger.info("✅ Added file_path column to db_templates.")
        except Exception:
            db.rollback()

        try:
            db.execute(text("ALTER TABLE db_templates ADD COLUMN category TEXT DEFAULT 'General'"))
            db.commit()
            logger.info("✅ Added category column to db_templates.")
        except Exception:
            db.rollback()

        try:
            db.execute(text("ALTER TABLE db_templates ADD COLUMN status VARCHAR DEFAULT 'ACTIVE'"))
            db.commit()
            logger.info("✅ Added status column to db_templates.")
        except Exception:
            db.rollback()
            
        try:
            db.execute(text("ALTER TABLE document_submissions ADD COLUMN file_path VARCHAR"))
            db.commit()
            logger.info("✅ Added file_path column to document_submissions.")
        except Exception:
            db.rollback()

        try:
            default_val = "FALSE" if is_postgres else "0"
            db.execute(text(f"ALTER TABLE document_submissions ADD COLUMN pdf_ready BOOLEAN DEFAULT {default_val}"))
            db.commit()
            logger.info("✅ Added pdf_ready column to document_submissions.")
        except Exception:
            db.rollback()

        try:
            default_val = "FALSE" if is_postgres else "0"
            db.execute(text(f"ALTER TABLE document_submissions ADD COLUMN pdf_generation_in_progress BOOLEAN DEFAULT {default_val}"))
            db.commit()
            logger.info("✅ Added pdf_generation_in_progress column to document_submissions.")
        except Exception:
            db.rollback()

        try:
            db.execute(text("ALTER TABLE menu_items ADD COLUMN type TEXT DEFAULT 'page'"))
            db.commit()
            logger.info("✅ Added type column to menu_items.")
        except Exception:
            db.rollback()

        try:
            db.execute(text("ALTER TABLE menu_items ADD COLUMN template_id TEXT"))
            db.commit()
            logger.info("✅ Added template_id column to menu_items.")
        except Exception:
            db.rollback()

        try:
            db.execute(text("ALTER TABLE users ADD COLUMN birth_date VARCHAR"))
            db.commit()
            logger.info("✅ Added birth_date column to users.")
        except Exception:
            db.rollback()

        try:
            db.execute(text("ALTER TABLE users ADD COLUMN mobile_number VARCHAR"))
            db.commit()
            logger.info("✅ Added mobile_number column to users.")
        except Exception:
            db.rollback()

        try:
            db.execute(text("ALTER TABLE activity_logs ADD COLUMN template_name VARCHAR"))
            db.commit()
            logger.info("✅ Added template_name column to activity_logs.")
        except Exception:
            db.rollback()

        # Recovery Logic: Reset broken stale states for document generation
        try:
            stale_docs = db.query(models.DocumentSubmission).filter(
                models.DocumentSubmission.pdf_generation_in_progress == True,
                models.DocumentSubmission.pdf_ready == False,
                or_(
                    models.DocumentSubmission.final_pdf_path == None,
                    models.DocumentSubmission.final_pdf_path == ""
                )
            ).all()
            if stale_docs:
                logger.info(f"🛠️ Startup Recovery: Found {len(stale_docs)} stale documents. Resetting pdf_generation_in_progress=False...")
                for doc in stale_docs:
                    doc.pdf_generation_in_progress = False
                db.commit()
                logger.info("✅ Startup Recovery complete.")
        except Exception as recover_err:
            logger.error(f"❌ Failed to run startup recovery: {recover_err}")
            db.rollback()
            
        db.close()
    except Exception as e:
        logger.error(f"❌ Database connection failed: {e}")
    logger.info("-----------------------------")

    yield

    # Shutdown logic
    logger.info("👋 Backend server shutting down gracefully...")
    try:
        from backend.services.jantri_scanner import (
            signal_jantri_worker_shutdown,
            wait_for_jantri_worker_idle,
        )
        signal_jantri_worker_shutdown()
        wait_for_jantri_worker_idle(timeout=5.0)
    except Exception as sd_err:
        logger.warning(f"⚠️ Jantri worker graceful shutdown warning: {sd_err}")
    database.checkpoint_sqlite_wal()
    logger.info("-----------------------------")

app = FastAPI(title="Dynamic Document Generator API", lifespan=lifespan)

# Middleware: Request Logging
@app.middleware("http")
async def log_requests(request: Request, call_next):
    client_host = request.client.host if request.client else "unknown"
    start_time = datetime.utcnow()
    try:
        response = await call_next(request)
        duration = (datetime.utcnow() - start_time).total_seconds()
        logger.info(f"[{client_host}] {request.method} {request.url.path} -> {response.status_code} ({duration:.3f}s)")
        return response
    except Exception as e:
        duration = (datetime.utcnow() - start_time).total_seconds()
        logger.error(f"[{client_host}] {request.method} {request.url.path} -> ERROR: {e} ({duration:.3f}s)")
        # We don't re-raise here; we let the global exception handler handle it or return a response
        import traceback
        logger.error(traceback.format_exc())
        return JSONResponse(
            status_code=500,
            content={"success": False, "detail": "Internal Server Error", "error": str(e)}
        )

# Middleware: CORS
# Hardened CORS with exact allowed origins and credentials support
# (Prevents browser "Failed to fetch" error caused by wildcard origins when credentials: 'include' is used)
_configured_origins = [
    "http://localhost:5500",
    "http://127.0.0.1:5500",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:8080",
    "http://127.0.0.1:8080",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "https://draftsetu.com",
    "https://www.draftsetu.com",
    "https://thelegalsetu.com",
    "https://www.thelegalsetu.com",
]

for _orig in (settings.CORS_ORIGINS or []):
    if _orig != "*" and _orig not in _configured_origins:
        _configured_origins.append(_orig)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_configured_origins,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH", "HEAD"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "Content-Length"],
    max_age=600,
)

# Health & Debug Routes
@app.get("/health")
@app.get("/api/health")
def health_check(db: Session = Depends(database.get_db)):
    db_name = "unknown"
    if "postgresql" in settings.DATABASE_URL:
        db_name = settings.DATABASE_URL.split("@")[-1] if "@" in settings.DATABASE_URL else "postgresql"
    elif "sqlite" in settings.DATABASE_URL:
        db_name = settings.DATABASE_URL.split("///")[-1]

    health_status = {
        "status": "online",
        "timestamp": datetime.utcnow().isoformat(),
        "uptime_seconds": (datetime.utcnow() - START_TIME).total_seconds(),
        "services": {
            "database": "down",
            "storage": "ok"
        },
        "diagnostics": {
            "db_path": db_name,
            "total_templates": 0
        }
    }
    
    # 1. Check Database
    try:
        db.execute(text("SELECT 1"))
        health_status["services"]["database"] = "ok"
        health_status["diagnostics"]["total_templates"] = db.query(models.DBTemplate).count()
    except Exception as e:
        health_status["status"] = "degraded"
        health_status["services"]["database"] = f"error: {str(e)}"

    # 2. Check Storage
    for d in settings.ALL_DIRS:
        if not os.path.exists(d):
            health_status["status"] = "degraded"
            health_status["services"]["storage"] = "error: missing directories"

    return health_status

@app.get("/debug/routes")
def get_all_routes():
    url_list = [{"path": route.path, "name": route.name, "methods": list(route.methods)} for route in app.routes]
    return url_list

# SEO Endpoints (sitemap.xml and robots.txt)
@app.get("/sitemap.xml", response_class=Response)
@app.get("/api/sitemap.xml", response_class=Response)
def get_sitemap_xml(db: Session = Depends(database.get_db)):
    base_url = "https://draftsetu.in"
    today = datetime.utcnow().strftime("%Y-%m-%d")

    urls = [
        {"loc": f"{base_url}/", "lastmod": today, "changefreq": "daily", "priority": "1.0"},
        {"loc": f"{base_url}/privacy-policy", "lastmod": today, "changefreq": "monthly", "priority": "0.7"},
        {"loc": f"{base_url}/terms-of-service", "lastmod": today, "changefreq": "monthly", "priority": "0.7"},
    ]

    try:
        # 1. Active Public Templates
        active_templates = db.query(models.DBTemplate).filter(
            models.DBTemplate.is_active == True,
            models.DBTemplate.status == "ACTIVE"
        ).all()
        for tpl in active_templates:
            tpl_id = tpl.template_id or str(tpl.id)
            slug = get_template_slug(tpl.name, tpl_id)
            lastmod = today
            if getattr(tpl, 'updated_at', None):
                up = tpl.updated_at
                if isinstance(up, datetime):
                    lastmod = up.strftime("%Y-%m-%d")
                elif isinstance(up, str) and len(up) >= 10:
                    lastmod = up[:10]
            elif getattr(tpl, 'created_at', None):
                cr = tpl.created_at
                if isinstance(cr, datetime):
                    lastmod = cr.strftime("%Y-%m-%d")
                elif isinstance(cr, str) and len(cr) >= 10:
                    lastmod = cr[:10]

            urls.append({
                "loc": f"{base_url}/templates/{slug}",
                "lastmod": lastmod,
                "changefreq": "weekly",
                "priority": "0.9"
            })
    except Exception as e:
        logger.error(f"Error querying active templates for sitemap: {e}")

    try:
        # 2. Active Static Pages
        static_pages = db.query(models.StaticPage).filter(models.StaticPage.is_active == True).all()
        for page in static_pages:
            if page.slug:
                raw_slug = page.slug.strip()
                clean_slug = raw_slug[5:] if raw_slug.startswith("page:") else raw_slug
                lastmod = page.updated_at.strftime("%Y-%m-%d") if page.updated_at else today
                loc = f"{base_url}/{clean_slug}"
                # Ensure no duplicate locs
                if not any(u["loc"] == loc for u in urls):
                    urls.append({
                        "loc": loc,
                        "lastmod": lastmod,
                        "changefreq": "monthly",
                        "priority": "0.8"
                    })
    except Exception as e:
        logger.error(f"Error querying static pages for sitemap: {e}")

    xml_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
    ]
    for item in urls:
        xml_lines.append('  <url>')
        xml_lines.append(f'    <loc>{item["loc"]}</loc>')
        xml_lines.append(f'    <lastmod>{item["lastmod"]}</lastmod>')
        xml_lines.append(f'    <changefreq>{item["changefreq"]}</changefreq>')
        xml_lines.append(f'    <priority>{item["priority"]}</priority>')
        xml_lines.append('  </url>')
    xml_lines.append('</urlset>')

    return Response(content="\n".join(xml_lines), media_type="application/xml")


@app.get("/robots.txt", response_class=Response)
@app.get("/api/robots.txt", response_class=Response)
def get_robots_txt():
    robots_content = """User-agent: *
Allow: /
Allow: /privacy-policy
Allow: /terms-of-service
Allow: /non-agricultural
Allow: /user-guide
Allow: /faqs
Allow: /jantri
Allow: /heirship
Allow: /relinquishment
Allow: /contact
Allow: /templates/*
Allow: /page:*
Disallow: /api/
Disallow: /debug/
Disallow: /admin
Disallow: /editor

Sitemap: https://draftsetu.in/sitemap.xml
"""
    return Response(content=robots_content, media_type="text/plain")

# Include Routers with /api prefix
app.include_router(auth.router, prefix="/api")
app.include_router(documents.router, prefix="/api")
app.include_router(templates.router, prefix="/api")
app.include_router(menu.router, prefix="/api")
app.include_router(pages.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
app.include_router(demo_datasets.router, prefix="/api")
app.include_router(wallet.router, prefix="/api")
app.include_router(jantri.router, prefix="/api")
app.include_router(jantri.admin_router, prefix="/api")

# Global Exception Handler (Final Catch-All)
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"🔥 FATAL EXCEPTION at {request.url}: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "detail": "A critical server error occurred. The process is still running.",
            "error": str(exc)
        }
    )
