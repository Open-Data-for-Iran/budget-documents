"""File quality observations and annual coverage derived from catalogue rows."""

from collections import Counter, defaultdict

# Final pages with invalid compressed streams in both MuPDF and Poppler.
# Bind each observation to the original bytes, even if a file moves.
STREAM_ERRORS = {
    "35e01886f8fe12d2a9ecdefec532ae15d757a8857538af562c7f870002b2d999": 180,
    "d24b307a4048c224114983f7298c4652d38eda0629908a7ebd34d21e658d3e5d": 694,
    "ad9c929346b08cfef9291857ef1c51e8b44c6f5d616c8d5ac89de92ee4caa106": 428,
    "5d03969d84878a0c4cdfd1fd747854dbb063c8c1b90ce233d1ec7beda473be6f": 322,
}


def annotate_issues(rows):
    pairs = defaultdict(dict)
    for row in rows:
        role = row["role"]
        if role in {"letter_pdf", "gazette_pdf", "letter_scan_bundle", "gazette_scan_bundle"}:
            key = row["record_id"], role.split("_")[0]
            pairs[key][row["format"]] = row

    issues = []
    for row in rows:
        flags = []

        def report(code, pages, detail, related=None, *, row=row, flags=flags):
            flags.append(code)
            issues.append(
                dict(
                    fiscal_year=row["fiscal_year"],
                    publication_path=row["publication_path"],
                    sha256=row["sha256"],
                    issue=code,
                    pages=pages,
                    detail=detail,
                    related_path=related,
                )
            )

        if page := STREAM_ERRORS.get(row["sha256"]):
            if row["pdf_pages"] != page:
                raise ValueError(f"Unexpected terminal page for {row['publication_path']}")
            report(
                "pdf_stream_error",
                page,
                "Final page renders blank in MuPDF and Poppler. Content loss unknown.",
            )
        if missing := row["uncaptured_pages"]:
            report("scan_gap", missing, "Source page numbers absent from the captured sequence.")
        pair = pairs.get((row["record_id"], (row["role"] or "").split("_")[0]), {})
        if row["format"] in pair and len(pair) == 2:
            pdf, scans = pair["pdf"], pair["zip"]
            if pdf["pdf_pages"] != scans["bundle_pages"]:
                other = scans if row is pdf else pdf
                report(
                    "length_difference",
                    None,
                    f"PDF page count {pdf['pdf_pages']}, scan count {scans['bundle_pages']}. Check alignment.",
                    other["publication_path"],
                )
        row["quality_flags"] = "; ".join(flags) or None
    return issues


# Reviewed observations supplement the file counts. Revisit when adding material.
YEAR_NOTES = {
    1325: "Only Azar–Dey authorization HTML for national spending. The Parliament PDF is institutional.",
    1332: "National enactment with Gazette PDF, HTML and scans.",
    1353: "Ten named law sections. Annex inventory unverified.",
    1354: "Ten named law sections. Annex inventory unverified.",
    1373: "The additional glossary edition in the archive omits detailed tables.",
    1381: "Only part 2 of the main volume is catalogued.",
    1382: "Main volume parts 1–4 catalogued.",
    1402: "Combined tables and annexes. Do not infer omissions from standalone annex numbers.",
    1406: "Prospective budget year at capture.",
}


def annual_coverage(rows):
    years = defaultdict(list)
    for row in rows:
        years[row["fiscal_year"]].append(row)
    for year, assets in sorted(years.items()):
        types = Counter(x["document_type"] for x in assets)
        formats = Counter(x["format"] for x in assets)

        def values(items, field):
            return "; ".join(map(str, sorted({x[field] for x in items if x[field] is not None})))

        def national(kind, assets=assets):
            return [x for x in assets if x["document_type"] == kind and x["scope"] == "National"]

        laws = national("budget_law")
        sections = national("law_section")
        main = [
            x
            for x in laws
            if x["format"] == "pdf"
            and x["role"] == "publication"
            and x["source"] in {"mporg", "mporg-archive", "majlis-law-collection"}
        ]
        if any(x["format"] in {"pdf", "zip"} for x in laws):
            status = "annual_law_printed_representation"
        elif laws:
            status = "annual_law_text_only"
        elif types["interim_spending"]:
            status = "interim_authorizations_only"
        elif national("budget_bill"):
            status = "bill_year_pending_enactment"
        else:
            status = "no_annual_law_identified"

        result = dict(
            fiscal_year=year,
            coverage_status=status,
            source_count=len({x["source"] for x in assets}),
            sources=values(assets, "source"),
            assets=len(assets),
            pdfs=formats["pdf"],
            html=formats["html"],
            scan_bundles=formats["zip"],
            scan_images=sum(x["bundle_pages"] or 0 for x in assets),
            pdf_pages=sum(x["pdf_pages"] or 0 for x in assets),
            bytes=sum(x["bytes"] for x in assets),
            national_law_assets=len(laws),
            national_law_records=len({x["record_id"] for x in laws}),
            law_pdf_pages=sum(x["pdf_pages"] or 0 for x in laws),
            national_law_sources=values(laws, "source"),
            law_sections=len(sections),
            main_volume_status=(
                "published_main_volume_candidate"
                if main
                else "law_sections_only"
                if sections
                else "no_separate_main_volume_identified"
            ),
            main_volume_candidates=values(main, "publication_path"),
            combined_tables_annex_assets=types["tables_and_annexes"],
            national_bill_assets=len(national("budget_bill")),
            proposed_budget_assets=types["proposed_budget"],
            circular_assets=types["circular"],
            implementation_rules_assets=types["implementation_rules"],
            interim_assets=types["interim_spending"],
            interim_html_records=len(
                {
                    x["record_id"]
                    for x in assets
                    if x["document_type"] == "interim_spending" and x["format"] == "html"
                }
            ),
            institutional_assets=sum(x["scope"] == "Institution" for x in assets),
            flagged_assets=sum(bool(x["quality_flags"]) for x in assets),
            notes=YEAR_NOTES.get(year),
        )
        for prefix, kind in (("enacted", "annex"), ("bill", "bill_annex"), ("circular", "circular_annex")):
            annexes = [x for x in assets if x["document_type"] == kind]
            result[prefix + "_annex_assets"] = len(annexes)
            result[prefix + "_annex_numbers"] = values(annexes, "annex_number")
        yield result
