from django.contrib import admin
from .models import Folder, File


@admin.register(Folder)
class FolderAdmin(admin.ModelAdmin):
    list_display = ('name', 'owner', 'parent', 'is_starred', 'is_trashed', 'created_at')
    list_filter = ('is_starred', 'is_trashed', 'created_at')
    search_fields = ('name', 'owner__username')
    raw_id_fields = ('parent', 'owner')


@admin.register(File)
class FileAdmin(admin.ModelAdmin):
    list_display = ('name', 'owner', 'folder', 'size', 'mime_type',
                    'is_starred', 'is_trashed', 'created_at')
    list_filter = ('is_starred', 'is_trashed', 'mime_type', 'created_at')
    search_fields = ('name', 'owner__username')
    raw_id_fields = ('folder', 'owner')
