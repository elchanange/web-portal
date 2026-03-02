// ========================================
// פורטל האינטרנט שלי - Frontend Logic
// Uses pywebview js_api bridge
// ========================================

let allSites = [];
let deleteTargetUrl = null;
let deleteHoldTimer = null;

// ---------- Wait for pywebview API ----------

function waitForApi() {
    return new Promise((resolve) => {
        if (window.pywebview && window.pywebview.api) {
            resolve();
        } else {
            window.addEventListener('pywebviewready', resolve);
        }
    });
}

// ---------- Screen Navigation ----------

function showScreen(screenId) {
    document.querySelectorAll('.screen').forEach(s => s.classList.remove('active'));
    document.getElementById(screenId).classList.add('active');

    if (screenId === 'add-screen') {
        document.getElementById('site-name').value = '';
        document.getElementById('site-url').value = '';
        hideMessage();
        setTimeout(() => document.getElementById('site-name').focus(), 100);
    }
}

// ---------- Load & Render Sites ----------

async function loadSites() {
    try {
        await waitForApi();
        allSites = await pywebview.api.get_sites();
        renderTiles();
        loadPreviews();
    } catch (err) {
        console.error('Failed to load sites:', err);
    }
}

function renderTiles() {
    const container = document.getElementById('tiles-container');
    const emptyState = document.getElementById('empty-state');

    if (allSites.length === 0) {
        container.innerHTML = '';
        emptyState.classList.remove('hidden');
        return;
    }

    emptyState.classList.add('hidden');

    container.innerHTML = allSites.map((site, index) => `
        <div class="tile" onclick="openSite('${escapeHtml(site.url)}', '${escapeHtml(site.name)}')" title="${escapeHtml(site.url)}">
            <button class="tile-edit"
                    onclick="event.stopPropagation(); showRenameDialog('${escapeHtml(site.url)}', '${escapeHtml(site.name)}')"
                    title="שנה שם">✏️</button>
            <button class="tile-delete"
                    onclick="event.stopPropagation(); showDeleteDialog('${escapeHtml(site.url)}', '${escapeHtml(site.name)}')"
                    title="הסתר אתר">✕</button>
            ${site.clicks > 0 ? `<span class="click-badge">${site.clicks}</span>` : ''}
            <div class="tile-icon" id="tile-icon-${index}">
                <img src="${escapeHtml(site.icon)}"
                     alt=""
                     onerror="this.src='data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 100 100%22><text y=%22.9em%22 font-size=%2280%22>🌐</text></svg>'"
                >
            </div>
            <div class="tile-name">${escapeHtml(site.name)}</div>
            <div class="tile-url">${escapeHtml(shortenUrl(site.url))}</div>
        </div>
    `).join('');
}

// ---------- Async Preview Loading ----------

async function loadPreviews() {
    for (let i = 0; i < allSites.length; i++) {
        const site = allSites[i];
        try {
            const previewUrl = await pywebview.api.get_preview_image(site.url);
            if (previewUrl) {
                const iconEl = document.getElementById(`tile-icon-${i}`);
                if (iconEl) {
                    const img = iconEl.querySelector('img');
                    const newImg = new Image();
                    newImg.onload = () => {
                        img.src = previewUrl;
                        iconEl.classList.add('tile-icon-preview');
                    };
                    newImg.src = previewUrl;
                }
            }
        } catch (err) {
            // Silently skip - favicon is fine as fallback
        }
    }
}

// ---------- Open Site ----------

async function openSite(url, name) {
    const overlay = document.getElementById('loading-overlay');
    const siteNameEl = overlay.querySelector('.loading-site-name');
    if (siteNameEl && name) {
        siteNameEl.textContent = name;
    }
    overlay.classList.remove('hidden');

    try {
        await pywebview.api.open_site(url);
    } catch (err) {
        console.error('Failed to open site:', err);
    }

    setTimeout(() => {
        overlay.classList.add('hidden');
        if (siteNameEl) siteNameEl.textContent = '';
        // Reload to update click counts and sorting
        loadSites();
    }, 1500);
}

// ---------- Add Site ----------

async function addSite() {
    const nameInput = document.getElementById('site-name');
    const urlInput = document.getElementById('site-url');
    const name = nameInput.value.trim();
    const url = urlInput.value.trim();

    if (!url) {
        showMessage('יש להזין כתובת אתר', 'error');
        urlInput.focus();
        return;
    }

    try {
        const result = await pywebview.api.add_site(name, url);

        if (result.success) {
            showMessage(result.message, 'success');
            setTimeout(() => {
                showScreen('home-screen');
                loadSites();
            }, 1000);
        } else {
            showMessage(result.message, 'error');
        }
    } catch (err) {
        showMessage('אירעה שגיאה, נסו שנית', 'error');
    }
}

function cancelAdd() {
    showScreen('home-screen');
}

// ---------- Delete ----------

function showDeleteDialog(url, name) {
    deleteTargetUrl = url;
    document.getElementById('delete-site-name').textContent = name;
    document.getElementById('delete-dialog').classList.remove('hidden');

    const btn = document.getElementById('btn-confirm-delete');
    btn.disabled = true;
    btn.textContent = '🗑️ כן, מחק';

    setTimeout(() => {
        btn.disabled = false;
        setupHoldToConfirm(btn);
    }, 500);
}

function setupHoldToConfirm(btn) {
    let holdStart = null;
    const HOLD_DURATION = 2000;

    function onDown(e) {
        e.preventDefault();
        holdStart = Date.now();
        btn.textContent = '🗑️ המשיכו ללחוץ...';
        btn.style.background = '#c0392b';

        deleteHoldTimer = setTimeout(() => {
            confirmDelete();
        }, HOLD_DURATION);
    }

    function onUp() {
        if (deleteHoldTimer) {
            clearTimeout(deleteHoldTimer);
            deleteHoldTimer = null;
        }
        btn.textContent = '🗑️ כן, מחק';
        btn.style.background = '';
        holdStart = null;
    }

    const newBtn = btn.cloneNode(true);
    newBtn.disabled = false;
    btn.parentNode.replaceChild(newBtn, btn);

    newBtn.addEventListener('mousedown', onDown);
    newBtn.addEventListener('mouseup', onUp);
    newBtn.addEventListener('mouseleave', onUp);
    newBtn.addEventListener('touchstart', onDown, { passive: false });
    newBtn.addEventListener('touchend', onUp);
    newBtn.addEventListener('touchcancel', onUp);
}

async function confirmDelete() {
    if (!deleteTargetUrl) return;

    try {
        await pywebview.api.hide_site(deleteTargetUrl);
        closeDeleteDialog();
        showToast('האתר הוסתר');
        loadSites();
    } catch (err) {
        console.error('Failed to hide:', err);
    }
}

function closeDeleteDialog() {
    document.getElementById('delete-dialog').classList.add('hidden');
    deleteTargetUrl = null;
    if (deleteHoldTimer) {
        clearTimeout(deleteHoldTimer);
        deleteHoldTimer = null;
    }
}

// ---------- Scan Desktop ----------

async function scanDesktop() {
    const btn = document.getElementById('btn-scan');
    const originalText = btn.innerHTML;
    btn.innerHTML = '⏳ סורק...';
    btn.disabled = true;

    try {
        const count = await pywebview.api.scan_desktop_shortcuts();
        if (count > 0) {
            showToast(`נמצאו ${count} אתרים חדשים מהשולחן עבודה!`);
            loadSites();
        } else {
            showToast('לא נמצאו קיצורים חדשים');
        }
    } catch (err) {
        showToast('שגיאה בסריקה');
    }

    btn.innerHTML = originalText;
    btn.disabled = false;
}

// ---------- Rename ----------

let renameTargetUrl = null;

function showRenameDialog(url, currentName) {
    renameTargetUrl = url;
    const input = document.getElementById('rename-input');
    input.value = currentName;
    document.getElementById('rename-dialog').classList.remove('hidden');
    setTimeout(() => { input.focus(); input.select(); }, 100);
}

function closeRenameDialog() {
    document.getElementById('rename-dialog').classList.add('hidden');
    renameTargetUrl = null;
}

async function confirmRename() {
    if (!renameTargetUrl) return;
    const newName = document.getElementById('rename-input').value.trim();
    if (!newName) return;

    try {
        await pywebview.api.update_site_name(renameTargetUrl, newName);
        closeRenameDialog();
        showToast('השם עודכן');
        loadSites();
    } catch (err) {
        console.error('Failed to rename:', err);
    }
}

// ---------- Hidden / Trash ----------

async function showTrash() {
    showScreen('trash-screen');
    await loadHiddenSites();
}

async function loadHiddenSites() {
    try {
        const hidden = await pywebview.api.get_hidden_sites();
        const container = document.getElementById('trash-container');
        const emptyTrash = document.getElementById('empty-trash');

        if (hidden.length === 0) {
            container.innerHTML = '';
            emptyTrash.classList.remove('hidden');
            return;
        }

        emptyTrash.classList.add('hidden');
        container.innerHTML = hidden.map(url => `
            <div class="trash-item">
                <span class="trash-url" dir="ltr">${escapeHtml(url)}</span>
                <button class="btn btn-secondary" onclick="restoreSite('${escapeHtml(url)}')">
                    ♻️ שחזר
                </button>
            </div>
        `).join('');
    } catch (err) {
        console.error('Failed to load hidden sites:', err);
    }
}

async function restoreSite(url) {
    try {
        await pywebview.api.restore_site(url);
        showToast('האתר שוחזר!');
        loadHiddenSites();
    } catch (err) {
        showToast('שגיאה בשחזור');
    }
}

// ---------- Auto-Update ----------

async function checkForUpdate() {
    const btn = document.getElementById('btn-update');
    const originalText = btn.innerHTML;
    btn.innerHTML = '⏳ בודק...';
    btn.disabled = true;

    try {
        const result = await pywebview.api.check_for_update();

        if (result.error) {
            showToast('לא ניתן לבדוק עדכונים');
        } else if (result.available) {
            if (confirm(`גרסה חדשה זמינה: ${result.latest}\nגרסה נוכחית: ${result.current}\n\nלהתקין עדכון?`)) {
                btn.innerHTML = '⬇️ מוריד...';
                const updateResult = await pywebview.api.do_update();
                if (updateResult.success) {
                    showToast(updateResult.message);
                } else {
                    showToast(updateResult.message);
                }
            }
        } else {
            showToast('האפליקציה מעודכנת! ✓');
        }
    } catch (err) {
        showToast('שגיאה בבדיקת עדכונים');
    }

    btn.innerHTML = originalText;
    btn.disabled = false;
}

// ---------- Version Label ----------

async function loadVersion() {
    try {
        await waitForApi();
        const version = await pywebview.api.get_version();
        const label = document.getElementById('version-label');
        if (label) {
            label.textContent = `v${version}`;
        }
    } catch (err) {
        // Silent fail
    }
}

// ---------- Messages & Toasts ----------

function showMessage(text, type) {
    const el = document.getElementById('add-message');
    el.textContent = text;
    el.className = `message ${type}`;
    el.classList.remove('hidden');
}

function hideMessage() {
    document.getElementById('add-message').classList.add('hidden');
}

function showToast(text) {
    const toast = document.getElementById('toast');
    toast.textContent = text;
    toast.classList.remove('hidden');
    setTimeout(() => {
        toast.classList.add('hidden');
    }, 3000);
}

// ---------- Utility ----------

function escapeHtml(str) {
    if (!str) return '';
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML.replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

function shortenUrl(url) {
    try {
        const u = new URL(url);
        return u.hostname.replace('www.', '');
    } catch {
        return url;
    }
}

// ---------- Keyboard Shortcuts ----------

document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
        if (!document.getElementById('rename-dialog').classList.contains('hidden')) {
            closeRenameDialog();
            return;
        }
        if (!document.getElementById('delete-dialog').classList.contains('hidden')) {
            closeDeleteDialog();
            return;
        }
        if (document.getElementById('add-screen').classList.contains('active')) {
            showScreen('home-screen');
        }
    }

    if (e.key === 'Enter' && document.getElementById('add-screen').classList.contains('active')) {
        addSite();
    }
});

// ---------- Init ----------

document.addEventListener('DOMContentLoaded', () => {
    loadSites();
    loadVersion();
});
