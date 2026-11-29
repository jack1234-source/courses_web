// Shared safe DOM rendering, formatting, toast notifications, and dialog helpers

export function escapeHtml(value) {
  if (value === null || value === undefined) return '';
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

export function safeUrl(url, fallback = '') {
  if (!url) return fallback;
  const trimmed = String(url).trim();
  if (trimmed.startsWith('/uploads/') || trimmed.startsWith('/src/assets/') || trimmed.startsWith('/')) {
    return trimmed;
  }
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol === 'http:' || parsed.protocol === 'https:') {
      return parsed.href;
    }
  } catch {
    return fallback;
  }
  return fallback;
}

export function formatPrice(price) {
  const num = Number(price || 0);
  if (num <= 0) return 'Free';
  return formatCurrency(num);
}

export function formatCurrency(amount) {
  const num = Number(amount || 0);
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(num);
}

export function formatDuration(minutes) {
  const mins = Number(minutes || 0);
  if (mins < 60) return `${mins}m`;
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  return m > 0 ? `${h}h ${m}m` : `${h}h`;
}

export function formatDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
}

export function capitalize(str) {
  if (!str) return '';
  return str.charAt(0).toUpperCase() + str.slice(1);
}

export function showToast(message, type = 'default') {
  let region = document.getElementById('toast-region');
  if (!region) {
    region = document.createElement('div');
    region.id = 'toast-region';
    region.className = 'toast-region';
    region.setAttribute('aria-live', 'polite');
    document.body.appendChild(region);
  }
  const item = document.createElement('div');
  item.className = `toast-item ${type}`;
  item.textContent = message;
  region.appendChild(item);
  setTimeout(() => {
    item.remove();
  }, 4200);
}

export function showAlert(containerId, message, type = 'error') {
  const el = document.getElementById(containerId);
  if (!el) return;
  if (!message) {
    el.innerHTML = '';
    el.hidden = true;
    return;
  }
  el.hidden = false;
  el.innerHTML = `<div class="alert alert-${escapeHtml(type)}" role="alert">${escapeHtml(message)}</div>`;
}

export function renderMarkdownNotes(rawText) {
  if (!rawText) return '<p class="status-muted">No written notes added for this lesson yet.</p>';
  const blocks = String(rawText).split(/```(\w*)\n([\s\S]*?)```/g);
  let html = '';
  for (let i = 0; i < blocks.length; i += 3) {
    const prose = blocks[i] || '';
    const lines = prose.split('\n');
    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed) continue;
      if (trimmed.startsWith('## ')) {
        html += `<h3 style="margin:16px 0 8px;font-size:1.15rem;">${escapeHtml(trimmed.slice(3))}</h3>`;
      } else if (trimmed.startsWith('### ')) {
        html += `<h4 style="margin:14px 0 6px;font-size:1rem;">${escapeHtml(trimmed.slice(4))}</h4>`;
      } else {
        const formatted = escapeHtml(trimmed).replace(/`([^`]+)`/g, '<code>$1</code>');
        html += `<p style="margin:0 0 10px;color:var(--ink-secondary);">${formatted}</p>`;
      }
    }
    if (i + 2 < blocks.length) {
      const codeBody = blocks[i + 2] || '';
      html += `<pre><code>${escapeHtml(codeBody.trim())}</code></pre>`;
    }
  }
  return html;
}

export function confirmAction({ title, message, confirmLabel = 'Confirm', danger = true }) {
  return new Promise((resolve) => {
    let dialog = document.getElementById('confirm-dialog');
    if (!dialog) {
      dialog = document.createElement('dialog');
      dialog.id = 'confirm-dialog';
      dialog.className = 'app-dialog';
      document.body.appendChild(dialog);
    }
    dialog.innerHTML = `
      <div class="dialog-head">
        <h2 style="font-size:1.1rem;">${escapeHtml(title)}</h2>
      </div>
      <div class="dialog-body">
        <p style="color:var(--ink-secondary);">${escapeHtml(message)}</p>
      </div>
      <div class="dialog-foot">
        <button type="button" class="btn btn-secondary" data-dialog-cancel>Cancel</button>
        <button type="button" class="btn ${danger ? 'btn-danger' : 'btn-primary'}" data-dialog-confirm>${escapeHtml(confirmLabel)}</button>
      </div>
    `;
    const closeWith = (val) => {
      dialog.close();
      resolve(val);
    };
    dialog.querySelector('[data-dialog-cancel]').addEventListener('click', () => closeWith(false), { once: true });
    dialog.querySelector('[data-dialog-confirm]').addEventListener('click', () => closeWith(true), { once: true });
    dialog.addEventListener('cancel', (e) => {
      e.preventDefault();
      closeWith(false);
    }, { once: true });
    dialog.showModal();
  });
}

export function renderCourseCard(course) {
  const thumbSrc = safeUrl(course.thumbnail_url, '');
  const thumbMarkup = thumbSrc
    ? `<img src="${escapeHtml(thumbSrc)}" alt="${escapeHtml(course.title)}" referrerpolicy="no-referrer" onerror="this.style.display='none';this.nextElementSibling.style.display='flex';" />
       <div class="thumb-fallback" style="display:none;"><span class="font-mono" style="font-size:0.78rem;opacity:0.8;">${escapeHtml(course.category)}</span><strong style="font-size:1.05rem;margin-top:4px;">${escapeHtml(course.title)}</strong></div>`
    : `<div class="thumb-fallback"><span class="font-mono" style="font-size:0.78rem;opacity:0.8;">${escapeHtml(course.category)}</span><strong style="font-size:1.05rem;margin-top:4px;">${escapeHtml(course.title)}</strong></div>`;

  const ratingText = course.review_count > 0
    ? `${Number(course.average_rating).toFixed(1)} (${course.review_count})`
    : 'New';

  return `
    <article class="course-card">
      <a href="/course-details.html?id=${encodeURIComponent(course.id)}" class="course-thumb" aria-label="View ${escapeHtml(course.title)}">
        ${thumbMarkup}
      </a>
      <div class="course-body">
        <div class="meta-line">
          <span>${escapeHtml(course.category)}</span>
          <span aria-hidden="true">&middot;</span>
          <span>${escapeHtml(capitalize(course.difficulty))}</span>
          <span aria-hidden="true">&middot;</span>
          <span class="tabular-nums">${escapeHtml(formatDuration(course.duration_minutes))}</span>
        </div>
        <h3 class="course-title">
          <a href="/course-details.html?id=${encodeURIComponent(course.id)}">${escapeHtml(course.title)}</a>
        </h3>
        <p class="course-desc">${escapeHtml(course.short_description)}</p>
        <div class="meta-line" style="margin-top:2px;">
          <a href="/instructor-profile.html?id=${encodeURIComponent(course.instructor.id)}" style="color:var(--ink-secondary);font-weight:500;">
            ${escapeHtml(course.instructor.full_name)}
          </a>
        </div>
        <div class="course-footer">
          <span class="price-tag">${escapeHtml(formatPrice(course.price))}</span>
          <span class="rating-inline">${escapeHtml(ratingText)}</span>
        </div>
      </div>
    </article>
  `;
}
