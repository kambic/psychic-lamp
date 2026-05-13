"""
Views for the storage app.

The interface mimics Dropbox / Google Drive: a left sidebar with quick filters,
a main pane that shows files & folders for the current location, and a set
of actions (upload, create folder, rename, move, star, trash, restore, delete).
"""
import json
import mimetypes
import os
import uuid

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db.models import Q, Sum
from django.http import (FileResponse, Http404, HttpResponse, HttpResponseBadRequest,
                         JsonResponse)
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import SignUpForm
from .models import File, Folder


# ---------- helpers ----------

def _get_user_folder(user, folder_uuid):
    """Get a folder owned by `user` or None when folder_uuid is falsy."""
    if not folder_uuid:
        return None
    return get_object_or_404(Folder, uuid=folder_uuid, owner=user, is_trashed=False)


def _get_user_used_bytes(user):
    return (
        File.objects.filter(owner=user, is_trashed=False)
        .aggregate(total=Sum('size'))['total'] or 0
    )


def _common_context(user):
    used = _get_user_used_bytes(user)
    quota = settings.USER_STORAGE_QUOTA
    pct = (used / quota * 100) if quota else 0
    return {
        'used_bytes': used,
        'quota_bytes': quota,
        'used_pct': round(pct, 1),
        'starred_count': (
            File.objects.filter(owner=user, is_starred=True, is_trashed=False).count()
            + Folder.objects.filter(owner=user, is_starred=True, is_trashed=False).count()
        ),
        'trash_count': (
            File.objects.filter(owner=user, is_trashed=True).count()
            + Folder.objects.filter(owner=user, is_trashed=True).count()
        ),
    }


def _is_ajax(request):
    return request.headers.get('X-Requested-With') == 'XMLHttpRequest'


# ---------- auth ----------

def signup_view(request):
    if request.user.is_authenticated:
        return redirect('storage:browse')
    if request.method == 'POST':
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, f'Welcome, {user.username}! Your vault is ready.')
            return redirect('storage:browse')
    else:
        form = SignUpForm()
    return render(request, 'storage/signup.html', {'form': form})


# ---------- main browser ----------

@login_required
def browse(request, folder_uuid=None):
    current_folder = _get_user_folder(request.user, folder_uuid)

    folders = Folder.objects.filter(
        owner=request.user,
        parent=current_folder,
        is_trashed=False,
    )
    files = File.objects.filter(
        owner=request.user,
        folder=current_folder,
        is_trashed=False,
    )

    # sort: ?sort=name|created|size  ?dir=asc|desc
    sort = request.GET.get('sort', 'name')
    direction = request.GET.get('dir', 'asc')
    prefix = '' if direction == 'asc' else '-'
    sort_map = {
        'name': 'name',
        'created': 'created_at',
        'size': 'size',
    }
    folders = folders.order_by(f'{prefix}{sort_map.get(sort, "name")}'
                               if sort != 'size' else 'name')
    files = files.order_by(f'{prefix}{sort_map.get(sort, "name")}')

    breadcrumbs = current_folder.get_breadcrumbs() if current_folder else []

    context = _common_context(request.user)
    context.update({
        'current_folder': current_folder,
        'folders': folders,
        'files': files,
        'breadcrumbs': breadcrumbs,
        'view': 'browse',
        'sort': sort,
        'direction': direction,
    })
    return render(request, 'storage/browse.html', context)


@login_required
def starred(request):
    folders = Folder.objects.filter(owner=request.user, is_starred=True, is_trashed=False)
    files = File.objects.filter(owner=request.user, is_starred=True, is_trashed=False)
    context = _common_context(request.user)
    context.update({
        'folders': folders,
        'files': files,
        'view': 'starred',
        'page_title': 'Starred',
    })
    return render(request, 'storage/list.html', context)


@login_required
def recent(request):
    files = File.objects.filter(
        owner=request.user, is_trashed=False
    ).order_by('-created_at')[:50]
    context = _common_context(request.user)
    context.update({
        'folders': [],
        'files': files,
        'view': 'recent',
        'page_title': 'Recent',
    })
    return render(request, 'storage/list.html', context)


@login_required
def trash(request):
    folders = Folder.objects.filter(owner=request.user, is_trashed=True)
    # only top-level trashed folders to avoid duplication
    top_level_trashed = [
        f for f in folders if not f.parent or not f.parent.is_trashed
    ]
    files = File.objects.filter(owner=request.user, is_trashed=True)
    # exclude files whose folder is also trashed (shown via folder)
    files_top = [f for f in files if not f.folder or not f.folder.is_trashed]

    context = _common_context(request.user)
    context.update({
        'folders': top_level_trashed,
        'files': files_top,
        'view': 'trash',
        'page_title': 'Trash',
    })
    return render(request, 'storage/list.html', context)


@login_required
def search(request):
    q = request.GET.get('q', '').strip()
    folders = Folder.objects.none()
    files = File.objects.none()
    if q:
        folders = Folder.objects.filter(
            owner=request.user, is_trashed=False, name__icontains=q
        )
        files = File.objects.filter(
            owner=request.user, is_trashed=False, name__icontains=q
        )
    context = _common_context(request.user)
    context.update({
        'folders': folders,
        'files': files,
        'view': 'search',
        'page_title': f'Search results for "{q}"' if q else 'Search',
        'query': q,
    })
    return render(request, 'storage/list.html', context)


# ---------- file actions ----------

@login_required
@require_POST
def upload_file(request):
    folder_uuid = request.POST.get('folder_uuid') or None
    folder = _get_user_folder(request.user, folder_uuid) if folder_uuid else None

    uploaded = request.FILES.getlist('files')
    if not uploaded:
        if _is_ajax(request):
            return JsonResponse({'ok': False, 'error': 'No files received.'}, status=400)
        messages.error(request, 'No files were uploaded.')
        return redirect(_redirect_target(folder))

    # quota check
    used = _get_user_used_bytes(request.user)
    incoming = sum(f.size for f in uploaded)
    if used + incoming > settings.USER_STORAGE_QUOTA:
        msg = 'Upload exceeds your storage quota.'
        if _is_ajax(request):
            return JsonResponse({'ok': False, 'error': msg}, status=400)
        messages.error(request, msg)
        return redirect(_redirect_target(folder))

    created = []
    for f in uploaded:
        mime, _ = mimetypes.guess_type(f.name)
        obj = File.objects.create(
            name=os.path.basename(f.name),
            file=f,
            size=f.size,
            mime_type=mime or '',
            owner=request.user,
            folder=folder,
        )
        created.append(obj)

    if _is_ajax(request):
        return JsonResponse({
            'ok': True,
            'count': len(created),
            'files': [{'uuid': str(f.uuid), 'name': f.name, 'size': f.size}
                      for f in created],
        })
    messages.success(request, f'Uploaded {len(created)} file(s).')
    return redirect(_redirect_target(folder))


@login_required
def download_file(request, file_uuid):
    f = get_object_or_404(File, uuid=file_uuid, owner=request.user)
    if not f.file or not os.path.exists(f.file.path):
        raise Http404('File missing on disk.')
    response = FileResponse(open(f.file.path, 'rb'), as_attachment=True, filename=f.name)
    return response


@login_required
def preview_file(request, file_uuid):
    """Inline serve for previewable types (image/pdf/video/audio/text)."""
    f = get_object_or_404(File, uuid=file_uuid, owner=request.user)
    if not f.file or not os.path.exists(f.file.path):
        raise Http404('File missing on disk.')
    content_type = f.mime_type or mimetypes.guess_type(f.name)[0] or 'application/octet-stream'
    return FileResponse(open(f.file.path, 'rb'), content_type=content_type)


@login_required
@require_POST
def rename_file(request, file_uuid):
    f = get_object_or_404(File, uuid=file_uuid, owner=request.user)
    new_name = (request.POST.get('name') or '').strip()
    if not new_name:
        return _action_response(request, False, 'Name cannot be empty.')
    # Preserve extension if user removed it
    if '.' not in new_name and '.' in f.name:
        new_name = new_name + os.path.splitext(f.name)[1]
    f.name = os.path.basename(new_name)
    f.save(update_fields=['name', 'updated_at'])
    return _action_response(request, True, 'Renamed.', extra={'name': f.name})


@login_required
@require_POST
def toggle_star_file(request, file_uuid):
    f = get_object_or_404(File, uuid=file_uuid, owner=request.user)
    f.is_starred = not f.is_starred
    f.save(update_fields=['is_starred', 'updated_at'])
    return _action_response(request, True, 'Star toggled.',
                            extra={'starred': f.is_starred})


@login_required
@require_POST
def trash_file(request, file_uuid):
    f = get_object_or_404(File, uuid=file_uuid, owner=request.user)
    f.trash()
    return _action_response(request, True, f'"{f.name}" moved to trash.')


@login_required
@require_POST
def restore_file(request, file_uuid):
    f = get_object_or_404(File, uuid=file_uuid, owner=request.user)
    f.restore()
    return _action_response(request, True, f'"{f.name}" restored.')


@login_required
@require_POST
def delete_file(request, file_uuid):
    f = get_object_or_404(File, uuid=file_uuid, owner=request.user)
    name = f.name
    # remove the underlying file from disk
    try:
        if f.file and os.path.exists(f.file.path):
            os.remove(f.file.path)
    except OSError:
        pass
    f.delete()
    return _action_response(request, True, f'"{name}" permanently deleted.')


@login_required
@require_POST
def move_file(request, file_uuid):
    f = get_object_or_404(File, uuid=file_uuid, owner=request.user)
    target_uuid = request.POST.get('target_folder_uuid') or None
    target = _get_user_folder(request.user, target_uuid) if target_uuid else None
    f.folder = target
    f.save(update_fields=['folder', 'updated_at'])
    return _action_response(request, True, 'File moved.')


# ---------- folder actions ----------

@login_required
@require_POST
def create_folder(request):
    name = (request.POST.get('name') or '').strip()
    if not name:
        return _action_response(request, False, 'Folder name required.')
    parent_uuid = request.POST.get('parent_uuid') or None
    parent = _get_user_folder(request.user, parent_uuid) if parent_uuid else None

    # de-dup: if a folder by that name already exists in the parent, suffix it
    base = name
    candidate = name
    n = 1
    while Folder.objects.filter(
        owner=request.user, parent=parent, name=candidate, is_trashed=False
    ).exists():
        n += 1
        candidate = f'{base} ({n})'

    folder = Folder.objects.create(name=candidate, owner=request.user, parent=parent)
    return _action_response(request, True, f'Folder "{folder.name}" created.',
                            extra={'uuid': str(folder.uuid), 'name': folder.name})


@login_required
@require_POST
def rename_folder(request, folder_uuid):
    folder = get_object_or_404(Folder, uuid=folder_uuid, owner=request.user)
    new_name = (request.POST.get('name') or '').strip()
    if not new_name:
        return _action_response(request, False, 'Name cannot be empty.')
    folder.name = new_name
    folder.save(update_fields=['name', 'updated_at'])
    return _action_response(request, True, 'Folder renamed.', extra={'name': folder.name})


@login_required
@require_POST
def toggle_star_folder(request, folder_uuid):
    folder = get_object_or_404(Folder, uuid=folder_uuid, owner=request.user)
    folder.is_starred = not folder.is_starred
    folder.save(update_fields=['is_starred', 'updated_at'])
    return _action_response(request, True, 'Star toggled.',
                            extra={'starred': folder.is_starred})


@login_required
@require_POST
def trash_folder(request, folder_uuid):
    folder = get_object_or_404(Folder, uuid=folder_uuid, owner=request.user)
    folder.trash()
    return _action_response(request, True, f'"{folder.name}" moved to trash.')


@login_required
@require_POST
def restore_folder(request, folder_uuid):
    folder = get_object_or_404(Folder, uuid=folder_uuid, owner=request.user)
    folder.restore()
    return _action_response(request, True, f'"{folder.name}" restored.')


@login_required
@require_POST
def delete_folder(request, folder_uuid):
    folder = get_object_or_404(Folder, uuid=folder_uuid, owner=request.user)
    # remove descendant files from disk
    descendant_ids = folder.get_descendants(include_self=True)
    for f in File.objects.filter(folder_id__in=descendant_ids):
        try:
            if f.file and os.path.exists(f.file.path):
                os.remove(f.file.path)
        except OSError:
            pass
    folder.delete()  # cascade handles DB rows
    return _action_response(request, True, 'Folder permanently deleted.')


@login_required
@require_POST
def move_folder(request, folder_uuid):
    folder = get_object_or_404(Folder, uuid=folder_uuid, owner=request.user)
    target_uuid = request.POST.get('target_folder_uuid') or None
    target = _get_user_folder(request.user, target_uuid) if target_uuid else None

    # prevent moving a folder into itself or its own descendant
    if target is not None:
        descendant_ids = folder.get_descendants(include_self=True)
        if target.id in descendant_ids:
            return _action_response(request, False,
                                    'Cannot move a folder into itself.')

    folder.parent = target
    folder.save(update_fields=['parent', 'updated_at'])
    return _action_response(request, True, 'Folder moved.')


# ---------- bulk ----------

def _parse_bulk(request):
    """Read folder_uuids[] / file_uuids[] from POST."""
    folder_uuids = request.POST.getlist('folder_uuids[]') + request.POST.getlist('folder_uuids')
    file_uuids = request.POST.getlist('file_uuids[]') + request.POST.getlist('file_uuids')
    return folder_uuids, file_uuids


@login_required
@require_POST
def bulk_trash(request):
    folder_uuids, file_uuids = _parse_bulk(request)
    for u in folder_uuids:
        try:
            f = Folder.objects.get(uuid=u, owner=request.user)
            f.trash()
        except (Folder.DoesNotExist, ValueError):
            continue
    for u in file_uuids:
        try:
            f = File.objects.get(uuid=u, owner=request.user)
            f.trash()
        except (File.DoesNotExist, ValueError):
            continue
    return _action_response(request, True,
                            f'Moved {len(folder_uuids) + len(file_uuids)} item(s) to trash.')


@login_required
@require_POST
def bulk_move(request):
    folder_uuids, file_uuids = _parse_bulk(request)
    target_uuid = request.POST.get('target_folder_uuid') or None
    target = _get_user_folder(request.user, target_uuid) if target_uuid else None

    target_descendant_ids = target.get_descendants(include_self=True) if target else []

    moved = 0
    for u in folder_uuids:
        try:
            folder = Folder.objects.get(uuid=u, owner=request.user)
        except (Folder.DoesNotExist, ValueError):
            continue
        if target and target.id in folder.get_descendants(include_self=True):
            continue  # would create a cycle
        folder.parent = target
        folder.save(update_fields=['parent', 'updated_at'])
        moved += 1
    for u in file_uuids:
        try:
            f = File.objects.get(uuid=u, owner=request.user)
        except (File.DoesNotExist, ValueError):
            continue
        f.folder = target
        f.save(update_fields=['folder', 'updated_at'])
        moved += 1
    return _action_response(request, True, f'Moved {moved} item(s).')


@login_required
@require_POST
def bulk_delete(request):
    """Permanently delete (from trash view)."""
    folder_uuids, file_uuids = _parse_bulk(request)
    count = 0
    for u in folder_uuids:
        try:
            folder = Folder.objects.get(uuid=u, owner=request.user)
        except (Folder.DoesNotExist, ValueError):
            continue
        descendant_ids = folder.get_descendants(include_self=True)
        for f in File.objects.filter(folder_id__in=descendant_ids):
            try:
                if f.file and os.path.exists(f.file.path):
                    os.remove(f.file.path)
            except OSError:
                pass
        folder.delete()
        count += 1
    for u in file_uuids:
        try:
            f = File.objects.get(uuid=u, owner=request.user)
        except (File.DoesNotExist, ValueError):
            continue
        try:
            if f.file and os.path.exists(f.file.path):
                os.remove(f.file.path)
        except OSError:
            pass
        f.delete()
        count += 1
    return _action_response(request, True, f'Permanently deleted {count} item(s).')


# ---------- API ----------

@login_required
def folder_tree_json(request):
    """Return the full folder tree (for the move-to picker)."""
    folders = list(
        Folder.objects.filter(owner=request.user, is_trashed=False)
        .values('uuid', 'name', 'parent_id', 'id')
    )
    # build parent_uuid map
    id_to_uuid = {f['id']: str(f['uuid']) for f in folders}

    def build(parent_id):
        return [
            {
                'uuid': str(f['uuid']),
                'name': f['name'],
                'children': build(f['id']),
            }
            for f in folders if f['parent_id'] == parent_id
        ]

    tree = [
        {'uuid': '', 'name': 'My Vault', 'children': build(None)}
    ]
    return JsonResponse({'tree': tree})


@login_required
def storage_stats(request):
    used = _get_user_used_bytes(request.user)
    quota = settings.USER_STORAGE_QUOTA
    file_count = File.objects.filter(owner=request.user, is_trashed=False).count()
    folder_count = Folder.objects.filter(owner=request.user, is_trashed=False).count()
    return JsonResponse({
        'used': used,
        'quota': quota,
        'pct': round((used / quota * 100) if quota else 0, 2),
        'file_count': file_count,
        'folder_count': folder_count,
    })


# ---------- response helpers ----------

def _redirect_target(folder):
    if folder is None:
        return 'storage:browse'
    return redirect('storage:browse_folder', folder_uuid=folder.uuid)


def _action_response(request, ok, message, extra=None):
    """Return JSON for AJAX, otherwise flash + redirect back."""
    if _is_ajax(request):
        data = {'ok': ok, 'message': message}
        if extra:
            data.update(extra)
        return JsonResponse(data, status=200 if ok else 400)
    if ok:
        messages.success(request, message)
    else:
        messages.error(request, message)
    next_url = request.POST.get('next') or request.META.get('HTTP_REFERER') or 'storage:browse'
    if next_url == 'storage:browse':
        return redirect('storage:browse')
    return redirect(next_url)
