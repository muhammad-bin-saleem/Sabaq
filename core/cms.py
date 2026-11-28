"""Keeps Wagtail in sync with our university data.

When an Offering (section) is created, we:
  1. create its Wagtail page (under /learn/),
  2. give ONLY that section's teacher permission to add/edit/publish lessons under it.
"""
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.utils.text import slugify
from wagtail.models import Collection, GroupCollectionPermission, GroupPagePermission, Page, Site

TEACHERS_GROUP = 'Teachers (CMS access)'
PAGE_PERMS = ['add', 'change', 'publish', 'bulk_delete', 'lock', 'unlock']


def ensure_learn_index():
    from .models import LearnIndexPage
    idx = LearnIndexPage.objects.first()
    if idx:
        return idx
    site = Site.objects.filter(is_default_site=True).first() or Site.objects.first()
    root = site.root_page if site else Page.get_first_root_node().get_children().first()
    return root.add_child(instance=LearnIndexPage(title='Learn', slug='learn'))


def ensure_offering_page(offering):
    from .models import OfferingPage
    existing = OfferingPage.objects.filter(offering=offering).first()
    if existing:
        return existing
    idx = ensure_learn_index()
    base = slugify(f'{offering.subject.code}-{offering.short}-{offering.term_id}')
    page = OfferingPage(title=f'{offering.label} ({offering.short})', slug=base, offering=offering)
    return idx.add_child(instance=page)


def _base_teacher_group():
    group, created = Group.objects.get_or_create(name=TEACHERS_GROUP)
    # Permission to open the Wagtail editor
    group.permissions.add(Permission.objects.get(content_type__app_label='wagtailadmin', codename='access_admin'))
    # Permission to upload / choose images and documents
    root = Collection.get_first_root_node()
    # (model name, Wagtail app label): note documents live in the app called "wagtaildocs"
    for model, app_label in (('image', 'wagtailimages'), ('document', 'wagtaildocs')):
        for action in ('add', 'change', 'choose'):
            perm = Permission.objects.get(content_type__app_label=app_label, codename=f'{action}_{model}')
            GroupCollectionPermission.objects.get_or_create(group=group, collection=root, permission=perm)
    return group


def sync_teacher_access(offering):
    """Make sure this offering's teacher can edit this offering's lessons - and nobody else's."""
    teacher = offering.teacher
    page = ensure_offering_page(offering)
    base = _base_teacher_group()
    own, _ = Group.objects.get_or_create(name=f'teacher-{teacher.pk}')
    teacher.groups.add(base, own)
    page_ct = ContentType.objects.get_for_model(Page)
    # remove permissions of any previous teacher groups on this page
    GroupPagePermission.objects.filter(page=page, group__name__startswith='teacher-').exclude(group=own).delete()
    for p in PAGE_PERMS:
        perm = Permission.objects.get(content_type=page_ct, codename=f'{p}_page')
        GroupPagePermission.objects.get_or_create(group=own, page=page, permission=perm)
    return page


def grant_teacher_base_access(user):
    """Called when a teacher is approved (they may not have sections yet)."""
    user.groups.add(_base_teacher_group())
