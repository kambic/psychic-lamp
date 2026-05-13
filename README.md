# FileVault

A Django app for personal file management with a Dropbox / Google Drive style UI built on Tailwind + DaisyUI.

## Features

- **Auth** — sign up, log in, log out. Each user gets a private vault.
- **Folders** — unlimited nesting, breadcrumbs, rename, move, star, trash, restore.
- **Files** — upload (multi-file + drag & drop), download, inline preview, rename, move, star, trash, restore, permanent delete.
- **Trash** — soft-delete with restore until permanently deleted.
- **Starred / Recent / Search** views.
- **Selection mode** — multi-select with bulk move / trash / delete.
- **Preview** — images, video, audio, PDF, and source-code text inline.
- **Quota** — per-user storage cap (default 5 GB, env-configurable).
- **Keyboard shortcuts** — `/` or `Cmd+K` to focus search, `Delete` to trash selected, `Esc` to clear selection, `Shift/Ctrl+click` to multi-select.

## Stack

- Django 5+ (uses only stdlib + Django)
- Tailwind + DaisyUI loaded from CDN (no build step)
- Lucide icons via CDN
- Vanilla JS for interactions (no framework)
- SQLite by default (swap `DATABASES` in `settings.py` for Postgres etc.)

## Run

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser   # for /admin/
python manage.py runserver
```

Open <http://127.0.0.1:8000/>. New users can sign up at `/signup/`.

## Configuration

Environment variables:

- `DJANGO_SECRET_KEY` — set in production
- `DJANGO_DEBUG` — `True` or `False`
- `USER_STORAGE_QUOTA` — bytes per user (default `5368709120` = 5 GB)

## Storage layout

User files live under `user_storage/<user_id>/<uuid>_<original_filename>`. The original filename is preserved as a column in the database (`File.name`) and may be renamed independently of the on-disk filename.

## Project layout

```
filevault/
├── manage.py
├── filevault/           # Django project (settings, urls, wsgi)
│   ├── __init__.py
│   ├── settings.py
│   ├── urls.py
│   ├── wsgi.py
│   └── asgi.py
└── storage/             # Main app
    ├── models.py        # Folder, File
    ├── views.py         # Browse + all actions
    ├── urls.py
    ├── forms.py
    ├── admin.py
    ├── apps.py
    ├── migrations/
    ├── templates/storage/
    │   ├── base.html        # Layout, sidebar, modals
    │   ├── browse.html      # Grid browser
    │   ├── list.html        # Table view (starred/recent/trash/search)
    │   ├── login.html
    │   ├── signup.html
    │   ├── _file_tile.html
    │   └── _folder_tile.html
    └── static/storage/
        └── app.js           # All frontend interactions
```

## Notes

- The development server is fine for local use; for production deploy behind nginx/Gunicorn and serve `MEDIA_ROOT` carefully — files are downloaded via authenticated Django views so users can only access their own.
- Max single-request size is 100 MB. Adjust `DATA_UPLOAD_MAX_MEMORY_SIZE` and `FILE_UPLOAD_MAX_MEMORY_SIZE` in `settings.py` for larger uploads (or wire up chunked uploads).
