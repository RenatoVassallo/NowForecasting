"""Stage after the run: the website edition built from a promoted run.

``publish_site`` chains the twice-monthly publication (pipeline, export, edition
check, Hugo build, commit on the website's ``develop``, archive, off-machine
copy); ``site_export`` writes the edition (page data in English and Spanish, open
downloads, bulletins, share cards); ``edition`` checks it whole, archives it and
copies the archive off the machine; ``brand`` and ``pedagogy`` draw the brand
assets and the method cards; ``web/`` holds the browser scenario engine. Nothing
in ``pipeline/`` imports this package.
"""
