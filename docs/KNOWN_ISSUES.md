# Known issues and coverage limits

The [file-level register](../metadata/issues.csv) identifies 13 files by path and SHA-256. Filter the index on `quality_flags` or join the register on `publication_path`. A file can have several observations. The checks cover known defects and structural differences. They do not certify every page.

## Four PDFs with stream errors

The following final pages render blank in both MuPDF and Poppler with invalid compressed-stream warnings. Tables appear on preceding pages. The available evidence cannot establish whether the last page contained data or was an intended blank. Preserve the original bytes and compare another edition before relying on the last table.

| Fiscal year | Enacted law volume | Physical PDF page |
| --- | --- | ---: |
| 1393 | [Annex 2](../data/1393/law/mporg/ea1e31c3-d9e3-4f13-93be-240a994f374b/original.pdf) | 180 |
| 1394 | [Annex 4](../data/1394/law/mporg-archive/annex-04/GBUD1394-P4.pdf) | 694 |
| 1397 | [Annex 4, part 1](../data/1397/law/mporg/45c68c63-ea3e-4120-b7a6-1dc368a42ac1/original.pdf) | 428 |
| 1397 | [Annex 1](../data/1397/law/mporg/f77d7699-39e5-46b5-8acd-397ec7129154/original.pdf) | 322 |

The earlier rendering audit sampled pages. The later inventory check opened all 726 PDFs and confirmed the recorded page counts. Opening a PDF successfully does not establish that each page can be rendered.

## Missing images and differing lengths

The [1394 Qavanin letter scans](../data/1394/law/qavanin/9164655159055716057/letter-scans.zip) contain only source pages 1 and 75. Pages **2–74** were never captured. The manifest lists all 73 missing ordinals. Preserve the original numbering. Gaps beyond the last observed page cannot be detected this way.

Four Qavanin letter pairs have different lengths. A letter may contain just a transmittal or a selection of pages. Compare the content before matching scans to PDF pages. Each side of a pair has its own `length_difference` row with a link to the other path.

| Fiscal year | Source ID | PDF pages | Captured scans |
| --- | --- | ---: | ---: |
| 1330 | `18281106742002735768` | 1 | 4 |
| 1399 | `4294625824976368104` | 121 | 112 |
| 1402 | `3771429455635737095` | 138 | 218 |
| 1405 | `17235897393895510166` | 11 | 356 |

## Volume and edition limits

- The [annual inventory](../metadata/coverage.csv) separates parliamentary or institutional budgets from national annual laws. In 1325, only an Azar–Dey authorization in HTML establishes national spending coverage.
- For 1355–1361, 1367, 1373 and 1383, no separate full MPORG budget volume has been identified. The additional 1373 law and glossary edition reviewed outside this selection explicitly omits most detailed tables.
- For 1381, only part 2 of the main volume is catalogued. In 1392, the 150-page first part and the 282-page Annex 1 edition may overlap. Keep them separate.
- The 478-page combined 1402 tables and annexes volume illustrates why separate annex numbering alone cannot establish completeness. Check combined volumes before declaring missing annexes, including in 1403 and 1405.
- The 1398 circular attachment on spending ceilings has no established annex number. The field is intentionally empty.
- For the 1364 budget, Qavanin gives 1363-12-27 and the printed law collection gives 1363-12-29. Both dates remain as reported.
- The audit found 36 pairs of HTML files marked preferred within the same document group. Inspect amendments and edition dates before selecting a transcription.
- Two 1405 implementation-rule entries have identical bytes at different URLs. Count the hash once for unique-file analysis. Different hashes may still represent overlapping pages.

## Provenance limits

Of 107 historical MPORG archive assets, 94 lack both an original direct link and an individual retrieval URL. The remaining 13 have alternate retrieval evidence. Fourteen MPORG website assets lack a verified referring page. For 54 excerpts the catalogue uses a parent filename and printed page range as a provisional title. Boundary pages may include neighboring statutes.

See [acquisition history](SOURCES.md) for the scope of each capture and the [dataset card](../README.md) for rights and citation guidance.
