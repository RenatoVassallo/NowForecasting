# products: the website edition

Everything here runs AFTER a promoted pipeline run and turns it into the
published edition. Nothing in `pipeline/` imports this package.

```
publish_site.py  the twice-monthly chain (LaunchAgent on the 8th and 22nd):
                 pipeline -> UC gap -> site_export -> edition check -> Hugo build
                 -> commit on the website's develop -> archive -> off-machine copy
site_export.py   page data (EN/ES), open downloads, bulletins, share cards
edition.py       check_local / check_live (an edition ships whole or not at
                 all), archive (output/editions/), backup (NF_BACKUP_DIR)
uc_gap.py        the UC-SV output gap on the edition's path; ucsv.py is the sampler
brand.py         logo, social images and share cards (working-paper style)
pedagogy.py      the method cards of the site
web/             the browser scenario engine, copied into the site by the export
```

Promotion of the website's `develop` to `main` stays a human decision; after it,
`python -m products.edition --site <repo> --live` checks the public URLs and
records the edition as live.
