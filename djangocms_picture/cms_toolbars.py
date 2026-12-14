"""Optional django CMS toolbar integration for picture backend media libraries."""
from __future__ import annotations

import logging

from django.utils.translation import gettext_lazy as _

from .backends import MediaLibraryEntry, backend_registry

logger = logging.getLogger(__name__)

try:
    from cms.cms_toolbars import ADMIN_MENU_IDENTIFIER, SHORTCUTS_BREAK
    from cms.toolbar_base import CMSToolbar
    from cms.toolbar_pool import toolbar_pool
except ImportError:  # pragma: no cover - standalone usage without django CMS
    ADMIN_MENU_IDENTIFIER = None
    SHORTCUTS_BREAK = None
    CMSToolbar = None
    toolbar_pool = None


def _normalize_entry(backend_name, backend, raw_entry):
    if not raw_entry:
        return None
    if isinstance(raw_entry, MediaLibraryEntry):
        url = raw_entry.url
        label = raw_entry.label
        identifier = raw_entry.identifier
    elif isinstance(raw_entry, dict):
        url = raw_entry.get("url")
        label = raw_entry.get("label")
        identifier = raw_entry.get("identifier")
    elif isinstance(raw_entry, str):
        url = raw_entry
        label = None
        identifier = None
    else:
        return None

    if not url:
        return None

    resolved_label = str(label or getattr(backend, "label", None) or backend_name)
    return MediaLibraryEntry(
        url=url,
        label=resolved_label,
        identifier=identifier or backend_name,
    )


def collect_media_library_entries(request, registry=None):
    """Collect valid, deduplicated MediaLibraryEntry items from configured backends."""
    active_registry = registry or backend_registry
    entries = []
    seen_urls = set()
    for name in active_registry.get_available_backends():
        backend = active_registry.get_backend(name)
        hook = getattr(backend, "get_media_library_entry", None)
        if not callable(hook):
            continue
        try:
            raw_entry = hook(request)
        except Exception:
            logger.exception(
                "Failed to collect media library entry for picture backend '%s'",
                name,
            )
            continue
        entry = _normalize_entry(name, backend, raw_entry)
        if entry is not None and entry.url not in seen_urls:
            seen_urls.add(entry.url)
            entries.append(entry)
    entries.sort(key=lambda item: (item.label or "").lower())
    return entries


def _get_existing_menu_urls(admin_menu):
    urls = set()
    for item in getattr(admin_menu, "items", ()):
        item_url = getattr(item, "url", None)
        if item_url:
            urls.add(item_url)
    submenus = getattr(admin_menu, "submenus", None)
    if isinstance(submenus, dict):
        for submenu in submenus.values():
            for item in getattr(submenu, "items", ()):
                item_url = getattr(item, "url", None)
                if item_url:
                    urls.add(item_url)
    return urls


def register_media_library_menu(admin_menu, request, registry=None):
    """Add Media library item(s) to the django CMS Admin menu shortcuts section."""
    existing_urls = _get_existing_menu_urls(admin_menu)
    entries = [
        entry
        for entry in collect_media_library_entries(request, registry=registry)
        if entry.url not in existing_urls
    ]
    if not entries:
        return

    position = admin_menu.find_first(SHORTCUTS_BREAK)
    if len(entries) == 1:
        admin_menu.add_sideframe_item(
            _("Media library"),
            url=entries[0].url,
            position=position,
        )
        return

    submenu = admin_menu.get_or_create_menu(
        "djangocms-picture-media-libraries",
        _("Media libraries"),
        position=position,
    )
    submenu_urls = _get_existing_menu_urls(admin_menu)
    for entry in entries:
        if entry.url not in submenu_urls:
            submenu.add_sideframe_item(entry.label, url=entry.url)
            submenu_urls.add(entry.url)


if CMSToolbar is not None and toolbar_pool is not None:

    @toolbar_pool.register
    class PictureBackendMediaLibraryToolbar(CMSToolbar):
        """Expose configured picture backend media libraries in the Admin menu."""

        def populate(self):
            admin_menu = self.toolbar.get_or_create_menu(ADMIN_MENU_IDENTIFIER)
            register_media_library_menu(admin_menu, self.request)
