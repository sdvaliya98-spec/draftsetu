from sqlalchemy import Boolean, Column, Integer, String, Text, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from backend.database import Base, JSONText
import uuid


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=True)
    email = Column(String, unique=True, index=True, nullable=True)
    google_sub = Column(String, unique=True, index=True, nullable=True)
    auth_provider = Column(String, default="local", nullable=True)
    avatar_url = Column(String, nullable=True)
    email_verified = Column(Boolean, default=False, nullable=True)
    is_admin = Column(Boolean, default=False)
    role = Column(String, default="user", server_default="user", nullable=False)
    can_publish_jantri = Column(Boolean, default=False, server_default="0", nullable=False)
    is_active = Column(Boolean, default=True, index=True)
    birth_date = Column(String, nullable=True)
    mobile_number = Column(String, nullable=True)
    full_name = Column(String, nullable=True)
    city = Column(String, nullable=True)
    document_limit = Column(Integer, default=10, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    documents = relationship("DocumentSubmission", back_populates="user")
    wallet = relationship("Wallet", back_populates="user", uselist=False)
    payments = relationship("PaymentOrder", back_populates="user", cascade="all, delete-orphan")


class DocumentSubmission(Base):
    __tablename__ = "document_submissions"

    id = Column(Integer, primary_key=True, index=True)
    tracking_id = Column(String, unique=True, index=True, default=lambda: f"DOC-{uuid.uuid4().hex[:8].upper()}")
    survey_no = Column(String, nullable=True)
    buyer_name = Column(String, nullable=True)
    amount = Column(String, nullable=True)
    data_json = Column(JSONText, nullable=True)
    is_locked = Column(Boolean, default=False, index=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), index=True)
    file_path = Column(String, nullable=True)
    final_pdf_path = Column(String, nullable=True)
    final_docx_path = Column(String, nullable=True)
    pdf_ready = Column(Boolean, default=False, nullable=True)
    pdf_generation_in_progress = Column(Boolean, default=False, nullable=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    template_id = Column(String, nullable=True, index=True)
    document_name = Column(String, nullable=True)

    user = relationship("User", back_populates="documents")


class MenuItem(Base):
    __tablename__ = "menu_items"

    id = Column(Integer, primary_key=True, index=True)
    label = Column(String, nullable=False)
    url = Column(String, nullable=True, default="#")
    icon = Column(String, nullable=True, default="📄")
    parent_id = Column(Integer, ForeignKey("menu_items.id"), nullable=True, index=True)
    order_index = Column(Integer, default=0)
    is_active = Column(Boolean, default=True, index=True)
    type = Column(String, nullable=True, default="page")
    template_id = Column(String, nullable=True)

    children = relationship(
        "MenuItem",
        back_populates="parent",
        foreign_keys=[parent_id],
        cascade="all, delete-orphan"
    )
    parent = relationship("MenuItem", back_populates="children", remote_side=[id])


class DBTemplate(Base):
    __tablename__ = "db_templates"

    id = Column(Integer, primary_key=True, index=True)
    template_id = Column(String, unique=True, index=True, default=lambda: f"tpl_{uuid.uuid4().hex[:8]}")
    name = Column(String, nullable=False)
    header = Column(Text, nullable=True, default="")
    content = Column(Text, nullable=False, default="")
    content2 = Column(Text, nullable=True, default="")
    footer = Column(Text, nullable=True, default="")
    category = Column(String, default="General")
    fields_json = Column(JSONText, nullable=True)
    field_order_json = Column(JSONText, nullable=True)
    is_active = Column(Boolean, default=True, index=True)
    status = Column(String, default="ACTIVE", server_default="ACTIVE", index=True)
    file_path = Column(String, nullable=True)
    menu_item_id = Column(Integer, nullable=True)
    document_identity_field = Column(String, nullable=True)
    document_secondary_field = Column(String, nullable=True)
    credit_cost = Column(Integer, default=10, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class StaticPage(Base):
    __tablename__ = "static_pages"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    slug = Column(String, unique=True, index=True, nullable=False)
    content = Column(Text, nullable=False, default="")
    is_active = Column(Boolean, default=True, index=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class ActivityLog(Base):
    __tablename__ = "activity_logs"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, index=True, nullable=False)
    action = Column(String, index=True, nullable=False)
    entity_type = Column(String, nullable=True)
    entity_id = Column(String, nullable=True)
    template_name = Column(String, nullable=True)
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)


class Wallet(Base):
    __tablename__ = "wallets"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, index=True, nullable=False)
    current_balance = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    user = relationship("User", back_populates="wallet")


class WalletTransaction(Base):
    __tablename__ = "wallet_transactions"

    id = Column(Integer, primary_key=True, index=True)
    wallet_id = Column(Integer, ForeignKey("wallets.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    type = Column(String, nullable=False)  # CREDIT, DEBIT
    source = Column(String, nullable=False)  # SIGNUP, ADMIN, DOCUMENT
    credits = Column(Integer, nullable=False)
    balance_after = Column(Integer, nullable=False)
    remarks = Column(String, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)

    wallet = relationship("Wallet")
    user = relationship("User")


class PaymentOrder(Base):
    __tablename__ = "payment_orders"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    order_id = Column(String, unique=True, index=True, nullable=False)
    payment_id = Column(String, unique=True, index=True, nullable=True)
    signature = Column(String, nullable=True)
    plan_id = Column(String, nullable=False)
    amount = Column(Integer, nullable=False)  # Amount in paise (e.g., 19900 = ₹199)
    currency = Column(String, default="INR", nullable=False)
    credits = Column(Integer, nullable=False)
    status = Column(String, default="CREATED", index=True, nullable=False)  # CREATED, SUCCESS, FAILED, CANCELLED
    error_code = Column(String, nullable=True)
    error_description = Column(String, nullable=True)
    wallet_transaction_id = Column(Integer, ForeignKey("wallet_transactions.id"), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    user = relationship("User", back_populates="payments")
    wallet_transaction = relationship("WalletTransaction")


class JantriDistrict(Base):
    __tablename__ = "jantri_districts"

    id = Column(Integer, primary_key=True, index=True)
    name_gu = Column(String, nullable=False, index=True)
    name_en = Column(String, nullable=True, index=True)
    code = Column(String, nullable=True, unique=True)
    is_active = Column(Boolean, default=True, index=True)
    is_deleted = Column(Boolean, default=False, server_default="0", index=True)
    deleted_at = Column(DateTime, nullable=True)
    deleted_by = Column(String, nullable=True)
    merged_into_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    talukas = relationship("JantriTaluka", back_populates="district", cascade="all, delete-orphan")
    mappings = relationship("JantriVillageMapping", back_populates="district")


class JantriTaluka(Base):
    __tablename__ = "jantri_talukas"
    __table_args__ = (
        UniqueConstraint('district_id', 'name_gu', name='uq_district_taluka_gu'),
    )

    id = Column(Integer, primary_key=True, index=True)
    district_id = Column(Integer, ForeignKey("jantri_districts.id"), nullable=False, index=True)
    name_gu = Column(String, nullable=False, index=True)
    name_en = Column(String, nullable=True, index=True)
    aliases = Column(Text, nullable=True)  # JSON or comma-separated historical names
    is_active = Column(Boolean, default=True, index=True)
    is_deleted = Column(Boolean, default=False, server_default="0", index=True)
    deleted_at = Column(DateTime, nullable=True)
    deleted_by = Column(String, nullable=True)
    merged_into_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    district = relationship("JantriDistrict", back_populates="talukas")
    villages = relationship("JantriVillage", back_populates="taluka", cascade="all, delete-orphan")
    mappings = relationship("JantriVillageMapping", back_populates="taluka")


class JantriVillage(Base):
    __tablename__ = "jantri_villages"
    __table_args__ = (
        UniqueConstraint('taluka_id', 'name_gu', name='uq_taluka_village_gu'),
    )

    id = Column(Integer, primary_key=True, index=True)
    taluka_id = Column(Integer, ForeignKey("jantri_talukas.id"), nullable=False, index=True)
    name_gu = Column(String, nullable=False, index=True)
    name_en = Column(String, nullable=True, index=True)
    area_type = Column(String, default="RURAL", index=True)  # RURAL, NAGARPALIKA, CORPORATION
    local_body = Column(String, nullable=True)
    tp_scheme = Column(String, nullable=True)
    aliases = Column(Text, nullable=True)
    available_categories = Column(Text, nullable=True)  # Optional comma-separated category keys enabled for this area
    is_active = Column(Boolean, default=True, index=True)
    is_deleted = Column(Boolean, default=False, server_default="0", index=True)
    deleted_at = Column(DateTime, nullable=True)
    deleted_by = Column(String, nullable=True)
    merged_into_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    taluka = relationship("JantriTaluka", back_populates="villages")
    mappings = relationship("JantriVillageMapping", back_populates="village")


class JantriCategory(Base):
    __tablename__ = "jantri_categories"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String, unique=True, index=True, nullable=False)  # AGRICULTURE, NON_AGRICULTURE
    name_gu = Column(String, nullable=False)  # ખેતીની જમીન, બિનખેતીની જમીન
    name_en = Column(String, nullable=False)  # Agriculture Land, Non-Agriculture Land
    description = Column(Text, nullable=True)


class JantriDocument(Base):
    __tablename__ = "jantri_documents"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    file_name = Column(String, nullable=False)
    file_path = Column(String, nullable=False)
    file_size_bytes = Column(Integer, default=0)
    file_hash = Column(String, nullable=True, index=True)
    district_id = Column(Integer, ForeignKey("jantri_districts.id"), nullable=True, index=True)
    category_id = Column(Integer, ForeignKey("jantri_categories.id"), nullable=True, index=True)
    area_type = Column(String, default="RURAL", index=True)  # RURAL, NAGARPALIKA, CORPORATION
    local_body = Column(String, nullable=True, index=True)  # AMC, AUDA, Barwala Nagarpalika, etc.
    source_ref = Column(String, nullable=True)
    total_pages = Column(Integer, default=0)
    scanned_pages = Column(Integer, default=0)
    scan_status = Column(String, default="PENDING", index=True)  # PENDING, SCANNING, COMPLETED, FAILED
    is_published = Column(Boolean, default=False, index=True)
    version = Column(Integer, default=1)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    district = relationship("JantriDistrict")
    category = relationship("JantriCategory")
    mappings = relationship("JantriVillageMapping", back_populates="document", cascade="all, delete-orphan")
    page_checkpoints = relationship("JantriScanPageCheckpoint", back_populates="document", cascade="all, delete-orphan")


class JantriVillageMapping(Base):
    __tablename__ = "jantri_village_mappings"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("jantri_documents.id"), nullable=False, index=True)
    district_id = Column(Integer, ForeignKey("jantri_districts.id"), nullable=True, index=True)
    taluka_id = Column(Integer, ForeignKey("jantri_talukas.id"), nullable=True, index=True)
    village_id = Column(Integer, ForeignKey("jantri_villages.id"), nullable=True, index=True)
    local_body_id = Column(Integer, ForeignKey("jantri_local_bodies.id"), nullable=True, index=True)
    area_type = Column(String, default="RURAL", index=True)  # RURAL, NAGARPALIKA, CORPORATION
    area_sub_type = Column(String, default="VILLAGE")  # VILLAGE, ZONE, TIKA, LOCALITY, CITY_SURVEY_ZONE, TP_SCHEME
    local_body = Column(String, nullable=True, index=True)  # AMC, AUDA, Nagarpalika
    tp_scheme = Column(String, nullable=True, index=True)  # e.g. AMBAWADI - FINAL T.P.S. NO - 21
    ward_name = Column(String, nullable=True)
    fp_number = Column(String, nullable=True)
    survey_numbers = Column(Text, nullable=True)
    rate_details = Column(Text, nullable=True)  # JSON rates: residential, office, shop, industrial, etc.
    category_flags = Column(Text, nullable=True)  # comma-separated categories present on page
    raw_village_name = Column(String, nullable=False, index=True)
    raw_taluka_name = Column(String, nullable=True)
    raw_district_name = Column(String, nullable=True)
    raw_tp_scheme = Column(String, nullable=True)
    raw_header_text = Column(Text, nullable=True)
    admin_status = Column(String, default="ACTIVE")
    category_id = Column(Integer, ForeignKey("jantri_categories.id"), nullable=True, index=True)
    pdf_start_page = Column(Integer, nullable=False)
    pdf_end_page = Column(Integer, nullable=False)
    printed_page_number = Column(String, nullable=True)
    detection_confidence = Column(String, default="MEDIUM", index=True)  # HIGH, MEDIUM, LOW
    approval_status = Column(String, default="Auto-detected", index=True)  # Auto-detected, Pending Review, Approved, Rejected, Failed
    is_published = Column(Boolean, default=False, index=True)
    notes = Column(Text, nullable=True)
    reviewed_by = Column(String, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    published_by = Column(String, nullable=True)
    published_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    document = relationship("JantriDocument", back_populates="mappings")
    district = relationship("JantriDistrict", back_populates="mappings")
    taluka = relationship("JantriTaluka", back_populates="mappings")
    village = relationship("JantriVillage", back_populates="mappings")
    local_body_rel = relationship("JantriLocalBody")
    category = relationship("JantriCategory")
    audit_logs = relationship("JantriAuditLog", back_populates="mapping", cascade="all, delete-orphan")


class JantriAuditLog(Base):
    __tablename__ = "jantri_audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    mapping_id = Column(Integer, ForeignKey("jantri_village_mappings.id"), nullable=True, index=True)
    document_id = Column(Integer, ForeignKey("jantri_documents.id"), nullable=True, index=True)
    batch_id = Column(String, nullable=True, index=True)
    entity_type = Column(String, default="MAPPING")
    entity_id = Column(Integer, nullable=True)
    action = Column(String, nullable=False, index=True)  # APPROVED, REJECTED, PUBLISHED, UNPUBLISHED, EDITED_RANGE, UPDATED_METADATA, BULK_REMAP, ROLLBACK
    performed_by = Column(String, nullable=False, index=True)  # Admin username
    performed_by_id = Column(Integer, nullable=True, index=True)
    performed_by_role = Column(String, nullable=True)
    details = Column(Text, nullable=True)
    previous_state = Column(Text, nullable=True)
    new_state = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)

    mapping = relationship("JantriVillageMapping", back_populates="audit_logs")
    document = relationship("JantriDocument")



class JantriScanJob(Base):
    __tablename__ = "jantri_scan_jobs"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(String, unique=True, index=True, nullable=False)
    document_id = Column(Integer, ForeignKey("jantri_documents.id"), nullable=False, index=True)
    status = Column(String, default="PENDING", index=True)  # QUEUED, PENDING, PROCESSING, COMPLETED, PARTIAL, FAILED, INTERRUPTED
    total_pages = Column(Integer, default=0)
    current_page = Column(Integer, default=0)
    last_checkpoint_page = Column(Integer, default=0)
    resumed_from_page = Column(Integer, default=0)
    max_pages = Column(Integer, nullable=True)
    detected_villages_count = Column(Integer, default=0)
    progress_percent = Column(Integer, default=0)
    worker_id = Column(String, nullable=True, index=True)
    heartbeat_at = Column(DateTime, nullable=True, index=True)
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    completed_at = Column(DateTime, nullable=True)

    document = relationship("JantriDocument")


class JantriWorkerLease(Base):
    """Singleton database-backed global worker lease for cross-process scan coordination."""
    __tablename__ = "jantri_worker_leases"

    id = Column(Integer, primary_key=True)  # Always 1 for global single-active-scanner lease
    owner_worker_id = Column(String, nullable=True, index=True)
    owner_job_id = Column(String, nullable=True, index=True)
    acquired_at = Column(DateTime, nullable=True)
    heartbeat_at = Column(DateTime, nullable=True, index=True)
    lease_expires_at = Column(DateTime, nullable=True, index=True)


class JantriScanPageCheckpoint(Base):
    """Durable per-page metadata checkpoint enabling crash-safe resume from last persisted page."""
    __tablename__ = "jantri_scan_page_checkpoints"
    __table_args__ = (
        UniqueConstraint("document_id", "page_num", name="uq_jantri_scan_cp_doc_page"),
    )

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("jantri_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    page_num = Column(Integer, nullable=False, index=True)
    detection_method = Column(String, default="Native Text")
    metadata_json = Column(Text, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    document = relationship("JantriDocument", back_populates="page_checkpoints")


class JantriDistrictAvailability(Base):
    __tablename__ = "jantri_district_availability"
    __table_args__ = (
        UniqueConstraint('district_id', 'category_key', name='uq_district_category_key'),
    )

    id = Column(Integer, primary_key=True, index=True)
    district_id = Column(Integer, ForeignKey("jantri_districts.id"), nullable=False, index=True)
    category_key = Column(String, nullable=False, index=True)  # RURAL_AGRI, RURAL_NA, NAGARPALIKA_COMBINED, NAGARPALIKA_NA, CORPORATION_URBAN
    is_enabled = Column(Boolean, default=False, index=True)
    updated_by = Column(String, nullable=True)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    district = relationship("JantriDistrict")


class JantriLocalBody(Base):
    __tablename__ = "jantri_local_bodies"
    __table_args__ = (
        UniqueConstraint('district_id', 'name_gu', 'body_type', name='uq_district_local_body'),
    )

    id = Column(Integer, primary_key=True, index=True)
    district_id = Column(Integer, ForeignKey("jantri_districts.id"), nullable=False, index=True)
    name_gu = Column(String, nullable=False, index=True)
    name_en = Column(String, nullable=True, index=True)
    body_type = Column(String, default="NAGARPALIKA", nullable=False, index=True)  # NAGARPALIKA, CORPORATION, AUTHORITY
    aliases = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, index=True)
    is_deleted = Column(Boolean, default=False, server_default="0", index=True)
    deleted_at = Column(DateTime, nullable=True)
    deleted_by = Column(String, nullable=True)
    merged_into_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    district = relationship("JantriDistrict")


class JantriTPScheme(Base):
    __tablename__ = "jantri_tp_schemes"

    id = Column(Integer, primary_key=True, index=True)
    district_id = Column(Integer, ForeignKey("jantri_districts.id"), nullable=False, index=True)
    taluka_id = Column(Integer, ForeignKey("jantri_talukas.id"), nullable=True, index=True)
    local_body_id = Column(Integer, ForeignKey("jantri_local_bodies.id"), nullable=True, index=True)
    scheme_number = Column(String, nullable=True, index=True)
    name_gu = Column(String, nullable=False, index=True)
    name_en = Column(String, nullable=True, index=True)
    aliases = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, index=True)
    is_deleted = Column(Boolean, default=False, server_default="0", index=True)
    deleted_at = Column(DateTime, nullable=True)
    deleted_by = Column(String, nullable=True)
    merged_into_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    district = relationship("JantriDistrict")
    taluka = relationship("JantriTaluka")
    local_body = relationship("JantriLocalBody")


class JantriMasterStaging(Base):
    __tablename__ = "jantri_master_staging"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("jantri_documents.id"), nullable=False, index=True)
    scan_job_id = Column(String, nullable=True, index=True)
    entity_type = Column(String, nullable=False, index=True)  # DISTRICT, TALUKA, VILLAGE, LOCAL_BODY, TP_SCHEME
    raw_name_gu = Column(String, nullable=False, index=True)
    raw_name_en = Column(String, nullable=True)
    suggested_parent_id = Column(Integer, nullable=True)
    matched_master_id = Column(Integer, nullable=True)
    match_type = Column(String, default="NEW", nullable=False, index=True)  # NEW, EXACT, ALIAS, CONFLICT
    status = Column(String, default="PENDING", nullable=False, index=True)  # PENDING, APPROVED, REJECTED
    reviewed_by = Column(String, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)

    document = relationship("JantriDocument")




