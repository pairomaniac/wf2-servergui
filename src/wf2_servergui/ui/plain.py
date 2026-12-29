"""Text that is not the app's own: names from files, players and the server."""

from html import escape

from PySide6.QtGui import Qt


def plain(text: str) -> str:
    """For tooltips and message boxes, which would show HTML in the text, also pictures from a host.

    A label gets Qt.TextFormat.PlainText instead.
    """
    if not Qt.mightBeRichText(text):
        return text
    return f'<span style="white-space: pre-wrap">{escape(text)}</span>'


def headed(title: str, text: str) -> str:
    """For a message box: what happened in bold, and the details below."""
    details = escape(text)
    return f'<p><b>{escape(title)}</b></p><p style="white-space: pre-wrap">{details}</p>'
