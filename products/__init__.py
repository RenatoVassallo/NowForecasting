"""Products: the website edition built from a promoted run.

``site_export`` writes the edition (page data, open downloads, bulletins, share
cards); ``edition`` checks it whole, archives it and copies the archive off the
machine; ``publish_site`` chains pipeline, UC gap, export, check, Hugo build and
commit; ``uc_gap``/``ucsv`` estimate the UC-SV output gap; ``brand`` and
``pedagogy`` draw the brand assets and the method cards.
"""
