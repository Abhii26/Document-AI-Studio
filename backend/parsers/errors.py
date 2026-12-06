class DocumentError(Exception):
    """The document cannot be processed (corrupt, encrypted, too large). Message is safe to show to the user."""
