"""Manifest keys, accepted formats and index columns."""

KINDS = {
    "budget_bill": "bill",
    "bill_annex": "bill",
    "budget_law": "law",
    "annex": "law",
    "circular": "circular",
    "circular_annex": "circular",
    "implementation_rules": "implementation-rules",
    "supporting_document": "supporting-documents",
    "supplementary_information": "supporting-documents",
    "amendment": "law",
    "correction": "law",
    "supplementary_law": "law",
    "appropriation_authorization": "law",
    "parliament_budget": "law",
    "law_section": "law",
    "tables_and_annexes": "law",
    "foreign_exchange_budget": "law",
    "revised_budget": "law",
    "proposed_budget": "bill",
    "interim_spending": "law",
    "parliament_only": "law",
    "plan_organization_only": "law",
    "parliamentary_record": "supporting-documents",
    "signature_page": "supporting-documents",
}
FORMATS = {"pdf": {".pdf"}, "gif": {".gif"}, "jpg": {".jpg", ".jpeg"}, "zip": {".zip"}, "html": {".html", ".htm"}}
EXTENSIONS = set().union(*FORMATS.values())
FIELDS = (
    "record_id", "document_id", "source", "source_id", "title",
    "fiscal_year", "kind", "document_type", "category", "scope",
    "edition", "language", "source_url", "source_page", "retrieval_source", "retrieval_url", "acquisition",
    "role", "format", "bytes", "sha256", "pdf_pages",
    "publication_path", "archive_path", "availability_evidence",
    "scan_page", "approved_on", "authority", "qavanin_document_id",
    "bundle_pages", "bundle_manifest", "preferred", "later_amendments_mentioned",
    "parent_pdf_filename", "parent_pdf_url", "parent_pdf_sha256", "parent_pdf_pages",
    "parent_page_verification", "parent_document_id", "part_number",
    "annex_number", "annex_number_source", "quality_flags", "uncaptured_pages",
)
FILE_FIELDS = set(FIELDS) - {
    "record_id", "source", "fiscal_year", "kind", "publication_path", "quality_flags", "uncaptured_pages"
} | {"path", "uncaptured_page_numbers"}
REQUIRED = {
    "source_id", "document_id", "title", "document_type",
    "source_url", "format", "bytes", "sha256", "path",
}
