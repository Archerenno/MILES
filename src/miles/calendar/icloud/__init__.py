"""The iCloud provider.

``gateway`` is the only importer of ``caldav`` and only reads, ``parse`` is the
pure part (iCalendar text to events), and ``provider`` joins them.
"""
