from sqlalchemy import create_engine, text, inspect
from sqlalchemy.pool import NullPool
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from sqlalchemy.types import TypeDecorator, TEXT
from sqlalchemy.dialects.postgresql import JSONB
from backend.core.config import settings
import logging
import json

logger = logging.getLogger("backend.database")

# Custom database-agnostic JSON-Text type decorator
class JSONText(TypeDecorator):
    """
    SQLAlchemy custom type that stores JSON as TEXT on SQLite and JSONB on PostgreSQL,
    but always exposes it as a JSON string to Python code to maintain backward compatibility.
    """
    impl = TEXT
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == 'postgresql':
            return dialect.type_descriptor(JSONB())
        return dialect.type_descriptor(TEXT())

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if dialect.name == 'postgresql':
            try:
                # Value comes from application as a JSON string
                return json.loads(value)
            except Exception:
                return value
        return value

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if dialect.name == 'postgresql':
            # DB returns dict/list, application expects a JSON string
            return json.dumps(value)
        return value

# Engine Creation with Connection Pooling configured conditionally
if "postgresql" in settings.DATABASE_URL:
    logger.info("📡 Database: Configuring PostgreSQL connection engine with pooling...")
    engine = create_engine(
        settings.DATABASE_URL,
        pool_size=20,
        max_overflow=30,
        pool_pre_ping=True
    )
else:
    logger.info("📡 Database: Configuring SQLite connection engine with NullPool...")
    engine = create_engine(
        settings.DATABASE_URL,
        poolclass=NullPool,
        connect_args={
            "check_same_thread": False,
            "timeout": 30
        }
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Immediately after opening SQLite connection, enable WAL mode
try:
    if "sqlite" in settings.DATABASE_URL:
        with engine.connect() as conn:
            conn.execute(text("PRAGMA journal_mode=WAL;"))
            conn.execute(text("PRAGMA synchronous=NORMAL;"))
            conn.commit()
        logger.info("✅ SQLite WAL mode enabled")
except Exception as e:
    logger.error(f"❌ Failed to enable WAL mode: {e}")

Base = declarative_base()

def checkpoint_sqlite_wal():
    """Checkpoints the SQLite WAL log, flushing all transactions to the main database file."""
    try:
        if "sqlite" in settings.DATABASE_URL:
            with engine.connect() as conn:
                conn.execute(text("PRAGMA wal_checkpoint(TRUNCATE);"))
                conn.commit()
            logger.info("✅ SQLite WAL checkpoint (TRUNCATE) completed successfully.")
    except Exception as e:
        logger.warning(f"⚠️ SQLite WAL checkpoint warning: {e}")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def ensure_schema_up_to_date(target_engine=None):
    """Safely adds missing columns and default system entries to SQLite or PostgreSQL database if they don't exist."""
    db_engine = target_engine or engine
    try:
        inspector = inspect(db_engine)
        table_names = inspector.get_table_names()
        
        # Check db_templates
        if "db_templates" in table_names:
            columns = [col["name"] for col in inspector.get_columns("db_templates")]
            missing_cols = {
                "header": "TEXT DEFAULT ''",
                "footer": "TEXT DEFAULT ''",
                "content2": "TEXT DEFAULT ''",
                "menu_item_id": "INTEGER",
                "status": "VARCHAR DEFAULT 'ACTIVE'",
                "document_identity_field": "VARCHAR",
                "document_secondary_field": "VARCHAR",
                "credit_cost": "INTEGER DEFAULT 10"
            }
            with db_engine.begin() as conn:
                for col, col_type in missing_cols.items():
                    if col not in columns:
                        logger.info(f"🛠️ Adding missing column '{col}' to db_templates table...")
                        conn.execute(text(f"ALTER TABLE db_templates ADD COLUMN {col} {col_type}"))

            # Check and migrate legacy templates where 100% of fields were automatically marked required:true
            try:
                with db_engine.begin() as conn:
                    rows = conn.execute(text("SELECT id, fields_json FROM db_templates WHERE fields_json IS NOT NULL AND fields_json != ''")).fetchall()
                    for row_id, f_json in rows:
                        if not f_json:
                            continue
                        try:
                            fields_data = json.loads(f_json) if isinstance(f_json, str) else f_json
                            if isinstance(fields_data, dict) and fields_data:
                                total_fields = len(fields_data)
                                req_true_count = sum(1 for v in fields_data.values() if isinstance(v, dict) and v.get("required") is True)
                                if total_fields > 0 and req_true_count == total_fields:
                                    for v in fields_data.values():
                                        if isinstance(v, dict):
                                            v["required"] = False
                                    conn.execute(
                                        text("UPDATE db_templates SET fields_json = :fj WHERE id = :tid"),
                                        {"fj": json.dumps(fields_data), "tid": row_id}
                                    )
                                    logger.info(f"🔄 Migrated template ID {row_id}: reset legacy automatic required:true to required:false")
                        except Exception as parse_e:
                            logger.warning(f"Could not check legacy fields_json for template {row_id}: {parse_e}")
            except Exception as mig_e:
                logger.warning(f"Legacy required fields migration warning: {mig_e}")
            
        # Check document_submissions
        if "document_submissions" in table_names:
            columns = [col["name"] for col in inspector.get_columns("document_submissions")]
            
            is_postgres = "postgresql" in settings.DATABASE_URL
            ds_missing_cols = {
                "final_pdf_path": "TEXT",
                "final_docx_path": "TEXT",
                "pdf_ready": "BOOLEAN DEFAULT FALSE" if is_postgres else "BOOLEAN DEFAULT 0",
                "pdf_generation_in_progress": "BOOLEAN DEFAULT FALSE" if is_postgres else "BOOLEAN DEFAULT 0",
                "template_id": "VARCHAR",
                "document_name": "VARCHAR"
            }
            with db_engine.begin() as conn:
                for col, col_type in ds_missing_cols.items():
                    if col not in columns:
                        logger.info(f"🛠️ Adding missing column '{col}' to document_submissions table...")
                        conn.execute(text(f"ALTER TABLE document_submissions ADD COLUMN {col} {col_type}"))
            
        # Check menu_items
        if "menu_items" in table_names:
            columns = [col["name"] for col in inspector.get_columns("menu_items")]
            menu_missing_cols = {
                "type": "TEXT DEFAULT 'page'",
                "template_id": "TEXT"
            }
            with db_engine.begin() as conn:
                for col, col_type in menu_missing_cols.items():
                    if col not in columns:
                        logger.info(f"🛠️ Adding missing column '{col}' to menu_items table...")
                        conn.execute(text(f"ALTER TABLE menu_items ADD COLUMN {col} {col_type}"))

            # Ensure 'જંત્રી (Jantri Rate)' is present under HELP CENTER
            try:
                with db_engine.begin() as conn:
                    # 1. Locate HELP CENTER parent by stable name/label (with fallback to id=5 if label altered)
                    help_center_row = conn.execute(
                        text(
                            "SELECT id, label FROM menu_items "
                            "WHERE parent_id IS NULL AND (UPPER(label) LIKE '%HELP CENTER%' OR id = 5) "
                            "ORDER BY CASE WHEN UPPER(label) LIKE '%HELP CENTER%' THEN 0 ELSE 1 END, id ASC"
                        )
                    ).first()

                    if help_center_row:
                        help_center_id = help_center_row[0]

                        # 2. Check for an existing Jantri menu item under that parent
                        existing_jantri = conn.execute(
                            text(
                                "SELECT id, is_active FROM menu_items "
                                "WHERE parent_id = :parent_id AND (url IN ('jantri', '/jantri') OR label LIKE '%જંત્રી%')"
                            ),
                            {"parent_id": help_center_id}
                        ).first()

                        if not existing_jantri:
                            logger.info(
                                f"🛠️ [Migration] Inserting missing 'જંત્રી (Jantri Rate)' menu item under HELP CENTER (parent_id={help_center_id})..."
                            )
                            conn.execute(
                                text(
                                    "INSERT INTO menu_items (label, url, icon, parent_id, order_index, is_active, type) "
                                    "VALUES (:label, :url, :icon, :parent_id, :order_index, :is_active, :type)"
                                ),
                                {
                                    "label": "જંત્રી (Jantri Rate)",
                                    "url": "jantri",
                                    "icon": "📑",
                                    "parent_id": help_center_id,
                                    "order_index": 3,
                                    "is_active": True,
                                    "type": "page",
                                }
                            )
                        else:
                            j_id, is_act = existing_jantri[0], existing_jantri[1]
                            if not is_act:
                                logger.warning(
                                    f"⚠️ [Migration] Found inactive 'જંત્રી (Jantri Rate)' menu item (id={j_id}) under HELP CENTER; reactivating safely without duplicate..."
                                )
                                conn.execute(
                                    text("UPDATE menu_items SET is_active = :is_active WHERE id = :id"),
                                    {"is_active": True, "id": j_id}
                                )
                            else:
                                logger.debug(
                                    f"✅ [Migration] Active 'જંત્રી (Jantri Rate)' menu item already present (id={j_id}). No duplicate created."
                                )
                    else:
                        logger.warning("⚠️ [Migration] HELP CENTER parent menu item not found; skipping Jantri menu item insertion.")
            except Exception as menu_mig_err:
                logger.error(f"⚠️ [Migration] Error ensuring Jantri menu item: {menu_mig_err}", exc_info=True)

        # Check users
        if "users" in table_names:
            columns = [col["name"] for col in inspector.get_columns("users")]
            is_postgres = "postgresql" in settings.DATABASE_URL
            if "is_active" not in columns:
                logger.info("🛠️ Adding missing column 'is_active' to users table...")
                col_type = "BOOLEAN DEFAULT TRUE" if is_postgres else "BOOLEAN DEFAULT 1"
                with db_engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE users ADD COLUMN is_active {col_type}"))
            if "birth_date" not in columns:
                logger.info("🛠️ Adding missing column 'birth_date' to users table...")
                with db_engine.begin() as conn:
                    conn.execute(text("ALTER TABLE users ADD COLUMN birth_date VARCHAR"))
            if "mobile_number" not in columns:
                logger.info("🛠️ Adding missing column 'mobile_number' to users table...")
                with db_engine.begin() as conn:
                    conn.execute(text("ALTER TABLE users ADD COLUMN mobile_number VARCHAR"))
            if "full_name" not in columns:
                logger.info("🛠️ Adding missing column 'full_name' to users table...")
                with db_engine.begin() as conn:
                    conn.execute(text("ALTER TABLE users ADD COLUMN full_name VARCHAR"))
            if "city" not in columns:
                logger.info("🛠️ Adding missing column 'city' to users table...")
                with db_engine.begin() as conn:
                    conn.execute(text("ALTER TABLE users ADD COLUMN city VARCHAR"))
            if "email" not in columns:
                logger.info("🛠️ Adding missing column 'email' to users table...")
                with db_engine.begin() as conn:
                    conn.execute(text("ALTER TABLE users ADD COLUMN email VARCHAR"))
            if "google_sub" not in columns:
                logger.info("🛠️ Adding missing column 'google_sub' to users table...")
                with db_engine.begin() as conn:
                    conn.execute(text("ALTER TABLE users ADD COLUMN google_sub VARCHAR"))
            if "auth_provider" not in columns:
                logger.info("🛠️ Adding missing column 'auth_provider' to users table...")
                with db_engine.begin() as conn:
                    conn.execute(text("ALTER TABLE users ADD COLUMN auth_provider VARCHAR DEFAULT 'local'"))
            if "avatar_url" not in columns:
                logger.info("🛠️ Adding missing column 'avatar_url' to users table...")
                with db_engine.begin() as conn:
                    conn.execute(text("ALTER TABLE users ADD COLUMN avatar_url VARCHAR"))
            if "email_verified" not in columns:
                logger.info("🛠️ Adding missing column 'email_verified' to users table...")
                col_type = "BOOLEAN DEFAULT FALSE" if is_postgres else "BOOLEAN DEFAULT 0"
                with db_engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE users ADD COLUMN email_verified {col_type}"))
            if "document_limit" not in columns:
                logger.info("🛠️ Adding missing column 'document_limit' to users table...")
                with db_engine.begin() as conn:
                    conn.execute(text("ALTER TABLE users ADD COLUMN document_limit INTEGER DEFAULT 10"))
                    conn.execute(text("UPDATE users SET document_limit = 10 WHERE document_limit IS NULL"))

        # Check activity_logs
        if "activity_logs" in table_names:
            columns = [col["name"] for col in inspector.get_columns("activity_logs")]
            if "template_name" not in columns:
                logger.info("🛠️ Adding missing column 'template_name' to activity_logs table...")
                with db_engine.begin() as conn:
                    conn.execute(text("ALTER TABLE activity_logs ADD COLUMN template_name VARCHAR"))

        # Check / Create payment_orders table
        if "payment_orders" not in table_names:
            logger.info("🛠️ Creating 'payment_orders' table...")
            with db_engine.begin() as conn:
                is_postgres = "postgresql" in settings.DATABASE_URL
                if is_postgres:
                    conn.execute(text("""
                        CREATE TABLE IF NOT EXISTS payment_orders (
                            id SERIAL PRIMARY KEY,
                            user_id INTEGER NOT NULL REFERENCES users(id),
                            order_id VARCHAR NOT NULL UNIQUE,
                            payment_id VARCHAR UNIQUE,
                            signature VARCHAR,
                            plan_id VARCHAR NOT NULL,
                            amount INTEGER NOT NULL,
                            currency VARCHAR NOT NULL DEFAULT 'INR',
                            credits INTEGER NOT NULL,
                            status VARCHAR NOT NULL DEFAULT 'CREATED',
                            error_code VARCHAR,
                            error_description VARCHAR,
                            wallet_transaction_id INTEGER REFERENCES wallet_transactions(id),
                            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                            updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                        );
                        CREATE INDEX IF NOT EXISTS ix_payment_orders_user_id ON payment_orders(user_id);
                        CREATE INDEX IF NOT EXISTS ix_payment_orders_order_id ON payment_orders(order_id);
                        CREATE INDEX IF NOT EXISTS ix_payment_orders_payment_id ON payment_orders(payment_id);
                        CREATE INDEX IF NOT EXISTS ix_payment_orders_status ON payment_orders(status);
                    """))
                else:
                    conn.execute(text("""
                        CREATE TABLE IF NOT EXISTS payment_orders (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            user_id INTEGER NOT NULL,
                            order_id VARCHAR NOT NULL UNIQUE,
                            payment_id VARCHAR UNIQUE,
                            signature VARCHAR,
                            plan_id VARCHAR NOT NULL,
                            amount INTEGER NOT NULL,
                            currency VARCHAR NOT NULL DEFAULT 'INR',
                            credits INTEGER NOT NULL,
                            status VARCHAR NOT NULL DEFAULT 'CREATED',
                            error_code VARCHAR,
                            error_description VARCHAR,
                            wallet_transaction_id INTEGER,
                            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                            FOREIGN KEY(user_id) REFERENCES users(id),
                            FOREIGN KEY(wallet_transaction_id) REFERENCES wallet_transactions(id)
                        );
                        CREATE INDEX IF NOT EXISTS ix_payment_orders_user_id ON payment_orders(user_id);
                        CREATE UNIQUE INDEX IF NOT EXISTS ix_payment_orders_order_id ON payment_orders(order_id);
                        CREATE UNIQUE INDEX IF NOT EXISTS ix_payment_orders_payment_id ON payment_orders(payment_id);
                        CREATE INDEX IF NOT EXISTS ix_payment_orders_status ON payment_orders(status);
                    """))
            logger.info("✅ 'payment_orders' table created successfully.")
        else:
            # Table exists, ensure all columns and indexes exist
            po_cols = [col["name"] for col in inspector.get_columns("payment_orders")]
            with db_engine.begin() as conn:
                if "error_code" not in po_cols:
                    conn.execute(text("ALTER TABLE payment_orders ADD COLUMN error_code VARCHAR"))
                if "error_description" not in po_cols:
                    conn.execute(text("ALTER TABLE payment_orders ADD COLUMN error_description VARCHAR"))
                if "wallet_transaction_id" not in po_cols:
                    conn.execute(text("ALTER TABLE payment_orders ADD COLUMN wallet_transaction_id INTEGER"))

        # Check and ensure high-value performance indexes exist
        indexes_to_ensure = [
            ("users", "ix_users_is_active", "is_active"),
            ("document_submissions", "ix_document_submissions_user_id", "user_id"),
            ("document_submissions", "ix_document_submissions_template_id", "template_id"),
            ("document_submissions", "ix_document_submissions_created_at", "created_at"),
            ("document_submissions", "ix_document_submissions_is_locked", "is_locked"),
            ("wallet_transactions", "ix_wallet_transactions_user_id", "user_id"),
            ("wallet_transactions", "ix_wallet_transactions_wallet_id", "wallet_id"),
            ("wallet_transactions", "ix_wallet_transactions_created_at", "created_at"),
            ("wallets", "ix_wallets_user_id", "user_id"),
            ("db_templates", "ix_db_templates_is_active", "is_active"),
            ("db_templates", "ix_db_templates_status", "status"),
            ("static_pages", "ix_static_pages_is_active", "is_active"),
            ("payment_orders", "ix_payment_orders_created_at", "created_at"),
            ("menu_items", "ix_menu_items_parent_id", "parent_id"),
            ("menu_items", "ix_menu_items_is_active", "is_active"),
        ]

        with db_engine.begin() as conn:
            for tbl, idx_name, col in indexes_to_ensure:
                if tbl in table_names:
                    existing_indices = [idx["name"] for idx in inspector.get_indexes(tbl)]
                    if idx_name not in existing_indices:
                        try:
                            logger.info(f"⚡ Creating index '{idx_name}' on {tbl}({col})...")
                            conn.execute(text(f"CREATE INDEX IF NOT EXISTS {idx_name} ON {tbl}({col})"))
                        except Exception as idx_err:
                            logger.warning(f"Could not create index {idx_name}: {idx_err}")

        if "users" in table_names:
            user_cols = [col["name"] for col in inspector.get_columns("users")]
            with db_engine.begin() as conn:
                if "role" not in user_cols:
                    conn.execute(text("ALTER TABLE users ADD COLUMN role VARCHAR NOT NULL DEFAULT 'user'"))
                if "can_publish_jantri" not in user_cols:
                    conn.execute(text("ALTER TABLE users ADD COLUMN can_publish_jantri BOOLEAN NOT NULL DEFAULT 0"))
                    # Grant role='admin' and can_publish_jantri=1 only to verified primary admin id=1 (never to automated test_* accounts)
                    conn.execute(text("UPDATE users SET role='admin', can_publish_jantri=1 WHERE id = 1 AND is_admin = 1"))

        if "jantri_audit_logs" in table_names:
            jal_cols = [col["name"] for col in inspector.get_columns("jantri_audit_logs")]
            with db_engine.begin() as conn:
                if "performed_by_id" not in jal_cols:
                    conn.execute(text("ALTER TABLE jantri_audit_logs ADD COLUMN performed_by_id INTEGER"))
                if "performed_by_role" not in jal_cols:
                    conn.execute(text("ALTER TABLE jantri_audit_logs ADD COLUMN performed_by_role VARCHAR"))

        logger.info("✅ Schema check completed successfully.")
    except Exception as e:
        logger.error(f"❌ Schema check failed: {e}")
