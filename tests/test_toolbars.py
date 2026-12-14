"""Tests for picture backend Media library entries in the django CMS Admin menu."""
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase
from django.urls import NoReverseMatch

from djangocms_picture.backends import ImageBackend, MediaLibraryEntry
from djangocms_picture.backends.filer import FilerImageBackend
from djangocms_picture.cms_toolbars import (
    SHORTCUTS_BREAK,
    register_media_library_menu,
)


class FakeSubmenu:
    def __init__(self, identifier, label, position=None):
        self.identifier = identifier
        self.label = str(label)
        self.position = position
        self.items = []

    def add_sideframe_item(self, label, url, position=None):
        self.items.append(
            SimpleNamespace(label=str(label), url=url, position=position)
        )


class FakeAdminMenu:
    def __init__(self, existing_items=None):
        self.items = list(existing_items or [])
        self.submenus = {}

    def find_first(self, identifier):
        return 1 if identifier == SHORTCUTS_BREAK else 0

    def add_sideframe_item(self, label, url, position=None):
        item = SimpleNamespace(label=str(label), url=url, position=position)
        self.items.append(item)
        return item

    def get_or_create_menu(self, identifier, label, position=None):
        if identifier not in self.submenus:
            self.submenus[identifier] = FakeSubmenu(identifier, label, position=position)
        return self.submenus[identifier]


class FakeRegistry:
    def __init__(self, backends):
        self._backends = backends

    def get_available_backends(self):
        return list(self._backends.keys())

    def get_backend(self, name=None):
        return self._backends[name]


class StaticBackend(ImageBackend):
    def __init__(self, entry=None, label=None, error=None):
        self._entry = entry
        self.label = label
        self._error = error

    def get_media_library_entry(self, request):
        if self._error is not None:
            raise self._error
        return self._entry


class FakeUser:
    def __init__(self, is_authenticated=True, is_superuser=False, perms=None):
        self.is_authenticated = is_authenticated
        self.is_superuser = is_superuser
        self._perms = set(perms or ())

    def has_perm(self, perm):
        return perm in self._perms


class MediaLibraryToolbarTests(SimpleTestCase):
    def setUp(self):
        self.request = SimpleNamespace(user=FakeUser(is_authenticated=True, is_superuser=True))

    def test_single_backend_adds_singular_media_library_item(self):
        menu = FakeAdminMenu()
        registry = FakeRegistry(
            {"dam": StaticBackend(MediaLibraryEntry(url="/admin/dam/", label="DAM"))}
        )
        register_media_library_menu(menu, self.request, registry=registry)
        self.assertEqual(len(menu.items), 1)
        self.assertEqual(menu.items[0].label, "Media library")
        self.assertEqual(menu.items[0].url, "/admin/dam/")
        self.assertEqual(menu.items[0].position, 1)
        self.assertEqual(menu.submenus, {})

    def test_multiple_backends_sorted_alphabetically_in_submenu(self):
        menu = FakeAdminMenu()
        registry = FakeRegistry(
            {
                "unsplash": StaticBackend(
                    MediaLibraryEntry(url="/admin/unsplash/", label="Unsplash")
                ),
                "assets": StaticBackend(
                    MediaLibraryEntry(url="/admin/assets/", label="Assets DAM")
                ),
            }
        )
        register_media_library_menu(menu, self.request, registry=registry)
        self.assertEqual(menu.items, [])
        submenu = menu.submenus["djangocms-picture-media-libraries"]
        self.assertEqual(submenu.label, "Media libraries")
        self.assertEqual(
            [(i.label, i.url) for i in submenu.items],
            [
                ("Assets DAM", "/admin/assets/"),
                ("Unsplash", "/admin/unsplash/"),
            ],
        )

    def test_filer_permission_denial_and_allowed_directory_listing(self):
        backend = FilerImageBackend()
        denied_request = SimpleNamespace(user=FakeUser(is_authenticated=True, perms=()))
        menu = FakeAdminMenu()
        registry = FakeRegistry({"filer": backend, "external": ImageBackend()})

        register_media_library_menu(menu, denied_request, registry=registry)
        self.assertEqual(menu.items, [])
        self.assertEqual(menu.submenus, {})

        allowed_request = SimpleNamespace(
            user=FakeUser(is_authenticated=True, perms=("filer.can_use_directory_listing",))
        )
        with patch("django.urls.reverse", return_value="/admin/filer/folder/"):
            register_media_library_menu(menu, allowed_request, registry=registry)
        self.assertEqual(len(menu.items), 1)
        self.assertEqual(menu.items[0].url, "/admin/filer/folder/")

    def test_backend_errors_and_unreversible_urls_do_not_break_toolbar(self):
        menu = FakeAdminMenu()
        registry = FakeRegistry(
            {
                "broken": StaticBackend(error=NoReverseMatch("missing-url")),
                "crash": StaticBackend(error=RuntimeError("service unavailable")),
                "valid": StaticBackend(MediaLibraryEntry(url="/admin/valid/", label="Valid")),
            }
        )
        register_media_library_menu(menu, self.request, registry=registry)
        self.assertEqual(len(menu.items), 1)
        self.assertEqual(menu.items[0].url, "/admin/valid/")

    def test_duplicate_urls_suppressed_across_backends_and_existing_items(self):
        existing = [SimpleNamespace(label="Media library", url="/admin/filer/folder/")]
        menu = FakeAdminMenu(existing_items=existing)
        registry = FakeRegistry(
            {
                "filer": StaticBackend(
                    MediaLibraryEntry(url="/admin/filer/folder/", label="Filer")
                ),
                "dam_one": StaticBackend(
                    MediaLibraryEntry(url="/admin/dam/", label="DAM One")
                ),
                "dam_two": StaticBackend(
                    MediaLibraryEntry(url="/admin/dam/", label="DAM Two")
                ),
            }
        )
        register_media_library_menu(menu, self.request, registry=registry)
        self.assertEqual(len(menu.items), 2)
        self.assertEqual(menu.items[1].url, "/admin/dam/")
        self.assertEqual(menu.submenus, {})
