"""
Models for the file storage app.

- Folder: hierarchical tree of folders, scoped per user.
- File:   a single uploaded file, stored under user_storage/<user_id>/...
- Both support a soft-delete "trash" via is_trashed + trashed_at.
- Both support starring.
"""
import os
import uuid
from django.db import models
from django.conf import settings
from django.contrib.auth.models import User
from django.utils import timezone


def user_file_path(instance, filename):
    """Store files under user_storage/<user_id>/<uuid>_<original_name>."""
    safe_name = os.path.basename(filename)
    return f'{instance.owner_id}/{instance.uuid}_{safe_name}'


class Folder(models.Model):
    uuid = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    name = models.CharField(max_length=255)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='folders')
    parent = models.ForeignKey(
        'self',
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='children',
    )
    is_starred = models.BooleanField(default=False)
    is_trashed = models.BooleanField(default=False)
    trashed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(
                fields=['owner', 'parent', 'name'],
                condition=models.Q(is_trashed=False),
                name='unique_folder_name_per_parent',
            ),
        ]

    def __str__(self):
        return self.name

    def get_breadcrumbs(self):
        """Return list of ancestors from root → self."""
        crumbs = []
        node = self
        while node is not None:
            crumbs.append(node)
            node = node.parent
        return list(reversed(crumbs))

    def get_descendants(self, include_self=False):
        """Return all descendant folder IDs (BFS)."""
        ids = [self.id] if include_self else []
        queue = list(self.children.values_list('id', flat=True))
        while queue:
            current = queue.pop(0)
            ids.append(current)
            queue.extend(
                Folder.objects.filter(parent_id=current).values_list('id', flat=True)
            )
        return ids

    def trash(self):
        """Soft-delete this folder and everything under it."""
        descendant_ids = self.get_descendants(include_self=True)
        now = timezone.now()
        Folder.objects.filter(id__in=descendant_ids).update(
            is_trashed=True, trashed_at=now
        )
        File.objects.filter(folder_id__in=descendant_ids).update(
            is_trashed=True, trashed_at=now
        )

    def restore(self):
        """Restore this folder (and recursive contents) from trash."""
        descendant_ids = self.get_descendants(include_self=True)
        Folder.objects.filter(id__in=descendant_ids).update(
            is_trashed=False, trashed_at=None
        )
        File.objects.filter(folder_id__in=descendant_ids).update(
            is_trashed=False, trashed_at=None
        )


class File(models.Model):
    uuid = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    name = models.CharField(max_length=255)
    file = models.FileField(upload_to=user_file_path, max_length=500)
    size = models.BigIntegerField(default=0)
    mime_type = models.CharField(max_length=255, blank=True)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='files')
    folder = models.ForeignKey(
        Folder,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='files',
    )
    is_starred = models.BooleanField(default=False)
    is_trashed = models.BooleanField(default=False)
    trashed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.name

    def trash(self):
        self.is_trashed = True
        self.trashed_at = timezone.now()
        self.save(update_fields=['is_trashed', 'trashed_at'])

    def restore(self):
        self.is_trashed = False
        self.trashed_at = None
        self.save(update_fields=['is_trashed', 'trashed_at'])

    @property
    def extension(self):
        return os.path.splitext(self.name)[1].lower().lstrip('.')

    @property
    def category(self):
        """High-level category used for icon + filter."""
        ext = self.extension
        if ext in {'jpg', 'jpeg', 'png', 'gif', 'webp', 'svg', 'bmp', 'ico', 'heic'}:
            return 'image'
        if ext in {'mp4', 'mov', 'avi', 'mkv', 'webm', 'flv', 'wmv', 'm4v'}:
            return 'video'
        if ext in {'mp3', 'wav', 'flac', 'aac', 'ogg', 'm4a', 'wma'}:
            return 'audio'
        if ext in {'pdf'}:
            return 'pdf'
        if ext in {'doc', 'docx', 'odt', 'rtf', 'txt', 'md'}:
            return 'document'
        if ext in {'xls', 'xlsx', 'csv', 'ods'}:
            return 'spreadsheet'
        if ext in {'ppt', 'pptx', 'odp', 'key'}:
            return 'presentation'
        if ext in {'zip', 'rar', '7z', 'tar', 'gz', 'bz2', 'xz'}:
            return 'archive'
        if ext in {'py', 'js', 'ts', 'jsx', 'tsx', 'html', 'css', 'json', 'xml',
                   'yaml', 'yml', 'sh', 'go', 'rs', 'java', 'c', 'cpp', 'rb', 'php'}:
            return 'code'
        return 'other'
