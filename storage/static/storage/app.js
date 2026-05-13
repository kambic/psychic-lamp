/*
 * FileVault frontend interactions.
 * Vanilla JS — no build step.
 */

(function () {
  'use strict';

  const FV = window.FILEVAULT || {};

  // ---------- helpers ----------
  function csrf() {
    return FV.csrfToken || document.querySelector('[name=csrfmiddlewaretoken]')?.value || '';
  }

  function toast(text, kind) {
    const stack = document.getElementById('toastStack');
    if (!stack) return;
    const el = document.createElement('div');
    el.className = `alert alert-${kind || 'info'} shadow-lg`;
    el.style.minWidth = '260px';
    el.innerHTML = `<span>${escapeHtml(text)}</span>`;
    stack.appendChild(el);
    setTimeout(() => {
      el.style.transition = 'opacity .25s, transform .25s';
      el.style.opacity = '0';
      el.style.transform = 'translateY(10px)';
      setTimeout(() => el.remove(), 250);
    }, 3500);
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }

  async function postForm(url, data) {
    const fd = data instanceof FormData ? data : new FormData();
    if (!(data instanceof FormData) && data) {
      Object.entries(data).forEach(([k, v]) => {
        if (Array.isArray(v)) v.forEach(x => fd.append(k, x));
        else fd.append(k, v);
      });
    }
    fd.append('csrfmiddlewaretoken', csrf());
    const res = await fetch(url, {
      method: 'POST',
      body: fd,
      headers: { 'X-Requested-With': 'XMLHttpRequest' },
      credentials: 'same-origin',
    });
    let json = null;
    try { json = await res.json(); } catch (e) {}
    return { ok: res.ok, status: res.status, data: json };
  }

  // ---------- modal helpers ----------
  window.openNewFolderModal = function () {
    document.getElementById('newFolderModal').showModal();
    setTimeout(() => document.querySelector('#newFolderForm input[name=name]').focus(), 50);
  };

  // ---------- selection ----------
  function getSelected() {
    const folderUuids = [], fileUuids = [];
    document.querySelectorAll('.select-checkbox:checked').forEach(cb => {
      const tile = cb.closest('[data-type]');
      if (!tile) return;
      const uuid = tile.dataset.uuid;
      if (tile.dataset.type === 'folder') folderUuids.push(uuid);
      else fileUuids.push(uuid);
    });
    return { folderUuids, fileUuids };
  }

  function updateSelectionBar() {
    const { folderUuids, fileUuids } = getSelected();
    const count = folderUuids.length + fileUuids.length;
    const bar = document.getElementById('selectionBar');
    if (!bar) return;
    if (count === 0) {
      bar.classList.add('hidden');
    } else {
      bar.classList.remove('hidden');
      document.getElementById('selCount').textContent = count;
    }
    // highlight selected tiles
    document.querySelectorAll('[data-type]').forEach(el => {
      const cb = el.querySelector('.select-checkbox');
      if (cb && cb.checked) el.classList.add('selected');
      else el.classList.remove('selected');
    });
  }

  window.clearSelection = function () {
    document.querySelectorAll('.select-checkbox:checked').forEach(cb => cb.checked = false);
    updateSelectionBar();
  };

  document.addEventListener('change', (e) => {
    if (e.target.classList.contains('select-checkbox')) updateSelectionBar();
  });

  // Tile click toggles selection if shift/ctrl held
  document.addEventListener('click', (e) => {
    const tile = e.target.closest('.file-tile');
    if (!tile) return;
    if (e.target.closest('a, button, input')) return;
    if (e.shiftKey || e.ctrlKey || e.metaKey) {
      e.preventDefault();
      const cb = tile.querySelector('.select-checkbox');
      if (cb) {
        cb.checked = !cb.checked;
        updateSelectionBar();
      }
    }
  });

  // ---------- bulk actions ----------
  window.bulkAction = async function (action) {
    const sel = getSelected();
    if (sel.folderUuids.length + sel.fileUuids.length === 0) return;
    if (action === 'trash') {
      const r = await postForm('/bulk/trash/', {
        'folder_uuids[]': sel.folderUuids,
        'file_uuids[]': sel.fileUuids,
      });
      if (r.ok) { toast(r.data.message || 'Moved to trash.', 'success'); setTimeout(reloadList, 400); }
      else toast((r.data && r.data.message) || 'Failed.', 'error');
    } else if (action === 'delete') {
      if (!confirm('Permanently delete the selected items? This cannot be undone.')) return;
      const r = await postForm('/bulk/delete/', {
        'folder_uuids[]': sel.folderUuids,
        'file_uuids[]': sel.fileUuids,
      });
      if (r.ok) { toast(r.data.message || 'Deleted.', 'success'); setTimeout(reloadList, 400); }
      else toast('Failed.', 'error');
    } else if (action === 'move') {
      openMoveModal(sel);
    }
  };

  function reloadList() { window.location.reload(); }

  // ---------- move modal ----------
  let pendingMove = null;
  let selectedTargetUuid = null;

  async function openMoveModal(payload) {
    pendingMove = payload;
    selectedTargetUuid = null;
    const modal = document.getElementById('moveModal');
    const tree = document.getElementById('moveTree');
    tree.innerHTML = '<div class="text-center py-8 text-base-content/50">Loading…</div>';
    document.getElementById('moveConfirmBtn').disabled = true;
    modal.showModal();

    const res = await fetch(FV.folderTreeUrl, {
      headers: { 'X-Requested-With': 'XMLHttpRequest' },
      credentials: 'same-origin',
    });
    const data = await res.json();
    tree.innerHTML = '';
    data.tree.forEach(node => tree.appendChild(renderTreeNode(node, 0)));
  }

  function renderTreeNode(node, depth) {
    const wrap = document.createElement('div');
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'w-full flex items-center gap-2 px-2 py-2 rounded-lg hover:bg-base-200 text-left';
    btn.style.paddingLeft = (8 + depth * 18) + 'px';
    btn.innerHTML = `
      <i data-lucide="${depth === 0 ? 'archive' : 'folder'}" class="w-4 h-4 ${depth === 0 ? 'text-primary' : 'text-indigo-500'}"></i>
      <span class="text-sm">${escapeHtml(node.name)}</span>
    `;
    btn.onclick = () => {
      document.querySelectorAll('#moveTree button').forEach(b => b.classList.remove('bg-primary/10', 'text-primary', 'font-semibold'));
      btn.classList.add('bg-primary/10', 'text-primary', 'font-semibold');
      selectedTargetUuid = node.uuid;
      document.getElementById('moveConfirmBtn').disabled = false;
    };
    wrap.appendChild(btn);
    if (node.children && node.children.length) {
      const children = document.createElement('div');
      node.children.forEach(c => children.appendChild(renderTreeNode(c, depth + 1)));
      wrap.appendChild(children);
    }
    if (window.lucide) lucide.createIcons({ icons: window.lucide.icons });
    return wrap;
  }

  document.getElementById('moveConfirmBtn')?.addEventListener('click', async () => {
    if (!pendingMove) return;
    const r = await postForm('/bulk/move/', {
      'folder_uuids[]': pendingMove.folderUuids,
      'file_uuids[]': pendingMove.fileUuids,
      'target_folder_uuid': selectedTargetUuid || '',
    });
    document.getElementById('moveModal').close();
    if (r.ok) { toast(r.data.message || 'Moved.', 'success'); setTimeout(reloadList, 400); }
    else toast('Move failed.', 'error');
  });

  // ---------- item menu (per-tile … button) ----------
  window.openItemMenu = function (anchor, type, uuid, name, isStarred) {
    // Remove any open menu
    document.querySelectorAll('.fv-item-menu').forEach(m => m.remove());

    const menu = document.createElement('div');
    menu.className = 'fv-item-menu menu bg-base-100 rounded-box shadow-xl border border-base-300 p-2 w-52 absolute z-50';
    menu.innerHTML = `
      <ul class="text-sm">
        ${type === 'file' ? `
        <li><a onclick="(function(){ openPreviewByUuid('${uuid}', '${escapeHtml(name)}'); })(); this.closest('.fv-item-menu').remove();">
          <i data-lucide="eye" class="w-4 h-4"></i> Preview
        </a></li>
        <li><a href="/file/${uuid}/download/"><i data-lucide="download" class="w-4 h-4"></i> Download</a></li>
        ` : ''}
        <li><a onclick="(function(){ promptRename('${type}', '${uuid}', '${escapeHtml(name)}'); })(); this.closest('.fv-item-menu').remove();">
          <i data-lucide="pencil" class="w-4 h-4"></i> Rename
        </a></li>
        <li><a onclick="(function(){ openMoveModalSingle('${type}', '${uuid}'); })(); this.closest('.fv-item-menu').remove();">
          <i data-lucide="folder-input" class="w-4 h-4"></i> Move to…
        </a></li>
        <li><a onclick="(function(){ toggleStar('${type}', '${uuid}'); })(); this.closest('.fv-item-menu').remove();">
          <i data-lucide="star" class="w-4 h-4 ${isStarred ? 'fill-amber-500 text-amber-500' : ''}"></i> ${isStarred ? 'Unstar' : 'Star'}
        </a></li>
        <li><a class="text-rose-500" onclick="(function(){ trashItem('${type}', '${uuid}'); })(); this.closest('.fv-item-menu').remove();">
          <i data-lucide="trash-2" class="w-4 h-4"></i> Move to trash
        </a></li>
      </ul>
    `;
    document.body.appendChild(menu);
    const rect = anchor.getBoundingClientRect();
    menu.style.top = (rect.bottom + window.scrollY + 4) + 'px';
    menu.style.left = Math.max(8, rect.right + window.scrollX - menu.offsetWidth) + 'px';
    if (window.lucide) lucide.createIcons();

    setTimeout(() => {
      function onDocClick(ev) {
        if (!menu.contains(ev.target)) {
          menu.remove();
          document.removeEventListener('click', onDocClick);
        }
      }
      document.addEventListener('click', onDocClick);
    }, 0);
  };

  window.promptRename = function (type, uuid, currentName) {
    const modal = document.getElementById('renameModal');
    const input = document.getElementById('renameInput');
    input.value = currentName;
    const form = document.getElementById('renameForm');
    form.action = `/${type}/${uuid}/rename/`;
    modal.showModal();
    setTimeout(() => { input.focus(); input.select(); }, 50);
  };

  window.toggleStar = async function (type, uuid) {
    const r = await postForm(`/${type}/${uuid}/star/`);
    if (r.ok) { toast('Star toggled.', 'success'); setTimeout(reloadList, 350); }
  };

  window.trashItem = async function (type, uuid) {
    const r = await postForm(`/${type}/${uuid}/trash/`);
    if (r.ok) { toast(r.data.message || 'Moved to trash.', 'success'); setTimeout(reloadList, 350); }
    else toast('Failed.', 'error');
  };

  window.openMoveModalSingle = function (type, uuid) {
    const payload = type === 'folder'
      ? { folderUuids: [uuid], fileUuids: [] }
      : { folderUuids: [], fileUuids: [uuid] };
    openMoveModal(payload);
  };

  window.postAction = async function (url) {
    const r = await postForm(url);
    if (r.ok) { toast(r.data.message || 'Done.', 'success'); setTimeout(reloadList, 350); }
    else toast('Failed.', 'error');
  };

  window.confirmDelete = function (url, name) {
    if (confirm(`Permanently delete "${name}"? This cannot be undone.`)) {
      postAction(url);
    }
  };

  // ---------- preview ----------
  window.openPreview = function (uuid, name, category, mime) {
    const modal = document.getElementById('previewModal');
    const body = document.getElementById('previewBody');
    document.getElementById('previewTitle').textContent = name;
    document.getElementById('previewDownload').href = `/file/${uuid}/download/`;
    const previewUrl = `/file/${uuid}/preview/`;

    body.innerHTML = '<div class="loading loading-spinner loading-lg text-primary"></div>';
    if (category === 'image') {
      body.innerHTML = `<img src="${previewUrl}" alt="${escapeHtml(name)}" class="max-h-[70vh] max-w-full object-contain">`;
    } else if (category === 'video') {
      body.innerHTML = `<video src="${previewUrl}" controls class="max-h-[70vh] max-w-full"></video>`;
    } else if (category === 'audio') {
      body.innerHTML = `
        <div class="p-8 w-full max-w-lg text-center">
          <div class="w-24 h-24 mx-auto rounded-full bg-purple-100 flex items-center justify-center mb-4">
            <i data-lucide="music" class="w-12 h-12 text-purple-600"></i>
          </div>
          <div class="font-semibold truncate mb-4">${escapeHtml(name)}</div>
          <audio src="${previewUrl}" controls class="w-full"></audio>
        </div>`;
    } else if (category === 'pdf') {
      body.innerHTML = `<iframe src="${previewUrl}" class="w-full" style="height: 70vh; border: 0;"></iframe>`;
    } else if (category === 'code' || category === 'document') {
      fetch(previewUrl).then(r => r.text()).then(text => {
        body.innerHTML = `<pre class="w-full h-[70vh] overflow-auto p-4 text-xs font-mono whitespace-pre-wrap bg-base-100 rounded-lg">${escapeHtml(text.slice(0, 200000))}</pre>`;
      }).catch(() => {
        body.innerHTML = previewFallback(uuid, name);
      });
    } else {
      body.innerHTML = previewFallback(uuid, name);
    }
    modal.showModal();
    if (window.lucide) lucide.createIcons();
  };

  window.openPreviewByUuid = function (uuid, name) {
    // No category info from menu — let server guess
    openPreview(uuid, name, 'other', '');
  };

  function previewFallback(uuid, name) {
    return `
      <div class="text-center p-12">
        <i data-lucide="file" class="w-16 h-16 mx-auto text-base-content/30"></i>
        <div class="mt-4 font-semibold">No preview available</div>
        <div class="text-sm text-base-content/60 mt-1">Download the file to view it.</div>
        <a href="/file/${uuid}/download/" class="btn btn-primary mt-4 gap-2">
          <i data-lucide="download" class="w-4 h-4"></i> Download
        </a>
      </div>`;
  }

  // ---------- upload (drag & drop + quick) ----------
  function setupQuickUpload() {
    const input = document.getElementById('quick-upload');
    if (!input) return;
    input.addEventListener('change', () => {
      if (input.files && input.files.length) {
        const fd = new FormData();
        for (const f of input.files) fd.append('files', f);
        if (FV.currentFolderUuid) fd.append('folder_uuid', FV.currentFolderUuid);
        doUpload(fd);
        input.value = '';
      }
    });
  }

  async function doUpload(fd) {
    toast(`Uploading ${fd.getAll('files').length} file(s)…`, 'info');
    const r = await postForm(FV.uploadUrl, fd);
    if (r.ok) {
      toast(`Uploaded ${r.data.count} file(s).`, 'success');
      setTimeout(reloadList, 500);
    } else {
      toast((r.data && r.data.error) || 'Upload failed.', 'error');
    }
  }

  function setupDragDrop() {
    const overlay = document.getElementById('dropOverlay');
    if (!overlay) return;
    let counter = 0;
    document.addEventListener('dragenter', (e) => {
      if (!e.dataTransfer || !Array.from(e.dataTransfer.types).includes('Files')) return;
      counter++;
      overlay.classList.remove('hidden');
    });
    document.addEventListener('dragover', (e) => {
      if (e.dataTransfer && Array.from(e.dataTransfer.types).includes('Files')) {
        e.preventDefault();
      }
    });
    document.addEventListener('dragleave', () => {
      counter--;
      if (counter <= 0) {
        counter = 0;
        overlay.classList.add('hidden');
      }
    });
    document.addEventListener('drop', (e) => {
      if (!e.dataTransfer || !e.dataTransfer.files.length) return;
      e.preventDefault();
      counter = 0;
      overlay.classList.add('hidden');
      const fd = new FormData();
      for (const f of e.dataTransfer.files) fd.append('files', f);
      if (FV.currentFolderUuid) fd.append('folder_uuid', FV.currentFolderUuid);
      doUpload(fd);
    });
  }

  // ---------- new folder + rename forms (AJAX) ----------
  function setupNewFolderForm() {
    const form = document.getElementById('newFolderForm');
    if (!form) return;
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const r = await postForm(form.action, new FormData(form));
      document.getElementById('newFolderModal').close();
      form.reset();
      if (r.ok) { toast(r.data.message || 'Folder created.', 'success'); setTimeout(reloadList, 350); }
      else toast((r.data && r.data.message) || 'Failed.', 'error');
    });
  }

  function setupRenameForm() {
    const form = document.getElementById('renameForm');
    if (!form) return;
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const r = await postForm(form.action, new FormData(form));
      document.getElementById('renameModal').close();
      if (r.ok) { toast(r.data.message || 'Renamed.', 'success'); setTimeout(reloadList, 350); }
      else toast('Rename failed.', 'error');
    });
  }

  // ---------- layout preference ----------
  window.setLayout = function (layout) {
    const url = new URL(window.location);
    url.searchParams.set('layout', layout);
    window.location = url;
  };

  // ---------- keyboard shortcuts ----------
  document.addEventListener('keydown', (e) => {
    if (e.target.matches('input, textarea')) return;
    if (e.key === '/' || (e.key === 'k' && (e.ctrlKey || e.metaKey))) {
      e.preventDefault();
      document.querySelector('input[name=q]')?.focus();
    }
    if (e.key === 'Delete' || e.key === 'Backspace') {
      const sel = getSelected();
      if (sel.folderUuids.length + sel.fileUuids.length > 0) {
        e.preventDefault();
        bulkAction('trash');
      }
    }
    if (e.key === 'Escape') clearSelection();
  });

  // ---------- init ----------
  document.addEventListener('DOMContentLoaded', () => {
    setupQuickUpload();
    setupDragDrop();
    setupNewFolderForm();
    setupRenameForm();
    if (window.lucide) lucide.createIcons();
  });

})();
