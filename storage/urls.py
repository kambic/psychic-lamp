from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

app_name = 'storage'

urlpatterns = [
    # Auth
    path('login/', auth_views.LoginView.as_view(
        template_name='storage/login.html',
        redirect_authenticated_user=True,
    ), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('signup/', views.signup_view, name='signup'),

    # Main browser views
    path('', views.browse, name='browse'),
    path('folder/<uuid:folder_uuid>/', views.browse, name='browse_folder'),
    path('starred/', views.starred, name='starred'),
    path('recent/', views.recent, name='recent'),
    path('trash/', views.trash, name='trash'),
    path('search/', views.search, name='search'),

    # File actions
    path('upload/', views.upload_file, name='upload'),
    path('file/<uuid:file_uuid>/download/', views.download_file, name='download'),
    path('file/<uuid:file_uuid>/preview/', views.preview_file, name='preview'),
    path('file/<uuid:file_uuid>/rename/', views.rename_file, name='rename_file'),
    path('file/<uuid:file_uuid>/star/', views.toggle_star_file, name='star_file'),
    path('file/<uuid:file_uuid>/trash/', views.trash_file, name='trash_file'),
    path('file/<uuid:file_uuid>/restore/', views.restore_file, name='restore_file'),
    path('file/<uuid:file_uuid>/delete/', views.delete_file, name='delete_file'),
    path('file/<uuid:file_uuid>/move/', views.move_file, name='move_file'),

    # Folder actions
    path('folder/create/', views.create_folder, name='create_folder'),
    path('folder/<uuid:folder_uuid>/rename/', views.rename_folder, name='rename_folder'),
    path('folder/<uuid:folder_uuid>/star/', views.toggle_star_folder, name='star_folder'),
    path('folder/<uuid:folder_uuid>/trash/', views.trash_folder, name='trash_folder'),
    path('folder/<uuid:folder_uuid>/restore/', views.restore_folder, name='restore_folder'),
    path('folder/<uuid:folder_uuid>/delete/', views.delete_folder, name='delete_folder'),
    path('folder/<uuid:folder_uuid>/move/', views.move_folder, name='move_folder'),

    # Bulk
    path('bulk/trash/', views.bulk_trash, name='bulk_trash'),
    path('bulk/move/', views.bulk_move, name='bulk_move'),
    path('bulk/delete/', views.bulk_delete, name='bulk_delete'),

    # API
    path('api/folders/tree/', views.folder_tree_json, name='folder_tree'),
    path('api/storage/stats/', views.storage_stats, name='storage_stats'),
]
