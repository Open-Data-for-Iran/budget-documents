# Rights and attribution · حقوق بازنشر و ذکر منبع

[حقوق و منبع هر پرونده](../metadata/rights.csv) را با مسیر و هش پرونده تطبیق دهید. مجوز متن مشروطه را نمی‌توان به همهٔ تصاویر، اسکن‌ها و نسخه‌های چاپی تعمیم داد. وضعیت بازنشر هر سند در ستون publication_status ثبت شده است.

The [evidence register](../metadata/rights.csv) is a reviewed snapshot. Join it to [index.csv](../index.csv) on both `publication_path` and `sha256`. A URL can point to evidence or a place to investigate. A notice on a parent publication is evidence about that edition. It does not settle rights in every component or jurisdiction. Recheck the register after changing files.

## Mashruteh text

Credit **Mashruteh contributors** with the page title and original URL in the index. Preserve the [CC BY-SA 4.0 notice](https://creativecommons.org/licenses/by-sa/4.0/), the extraction and formatting credit in the register, any supplied attribution and a description of further edits. Share adaptations of covered text under the same license or a compatible license as allowed by the [license terms](https://creativecommons.org/licenses/by-sa/4.0/legalcode). Keep these credits with redistributed extracts.

- `text_notice` covers 1303 and 1356. The recorded source pages link to CC BY-SA 4.0.
- `matching_title_notice` covers 1313, 1355 and 1357. The matching titles on [Mashruteh.org](https://mashruteh.org/) carry the notice. Check the captured .info revisions against those pages before relying on the license.
- `scan_review` covers three parliamentary PDFs and 58 law collection assets retrieved through Mashruteh. The footer specifies text. Check each scan or original edition separately.

## Law collections and Commons

- `commons_pd_iran_notice` records a public-domain-in-Iran statement on nine Commons file pages linked to 32 assets, including excerpts. See [Majlis Melli volume 19, part 3](https://commons.wikimedia.org/wiki/File:Majlis_Melli_Vol_19_3.pdf) for one example. Keep the original publisher, volume, file page and excerpt ranges when citing.
- `commons_review` marks 48 assets whose file-page terms remain unverified. The review URL is derived from the hosted filename.

## Government sources

- `page_rights_reserved` flags 257 archived Qavanin HTML pages. Each contains a footer reserving rights to the presidential legal affairs office's legislation department. Inspect [a captured page manifest](../data/1403/law/qavanin/manifest.yaml) for source details. Evaluate the underlying law separately from site markup, annotations and compilation.
- `unverified` covers 508 Qavanin PDFs and scan bundles, 338 MPORG website and archive files and 83 Majlis HTML extracts. No blanket redistribution grant was verified. For ZIPs, review the original page sources in the internal manifest. For mirrors, check the underlying publication and the retrieved edition.

[WIPO Lex's English text of Iran's copyright law](https://www.wipo.int/wipolex/en/text/495363) distinguishes customary quotation with attribution in Article 7 from the 30-year economic-rights term in Article 16 for certain works, including those belonging to legal persons. Verify the applicable law, ownership and publication or public presentation date of the specific edition before relying on expiry. A fiscal year alone cannot establish that date. Public access and citation alone do not establish authorization to distribute entire files.

## Project licenses and distribution decisions

The [MIT license](../LICENSE) covers software, including tests and automation. OD4IR contributors dedicate original catalogue metadata, YAML entries, indexes and generated metadata reports under [CC0 1.0](../LICENSES/CC0-1.0.txt). Original prose in the dataset card, contribution guide, changelog and guides is licensed under [CC BY 4.0](../LICENSES/CC-BY-4.0.txt). Attribute the OD4IR contributors, title and source, link the license and indicate modifications. These terms cover only the project's own contributions. Third-party source material retains its own terms. The overall dataset card uses `license: unknown` because rights vary by source.

The project maintainer approved all 1,332 catalogued files for inclusion in the v0.1.0 Hugging Face distribution. This decision does not establish permission from third-party rights holders or change the evidence recorded above.

Each path and SHA-256 pair has a separate `publication_status`. The evidence categories above are observations. They do not constitute approval.

- `pending` means review is outstanding. Only catalogue information is released.
- `withheld` means the original is excluded by decision.
- `approved` allows the uploader to include the original. Record supporting evidence in `decision_basis`, including the applicable terms and attribution, before approving.

A replacement file requires fresh review. Keep the register free of private correspondence. Removing a previously approved file from a later selection does not remove it from old releases. The uploader stops if it finds remote-only files.
