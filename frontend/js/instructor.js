import { apiRequest } from './api.js';
import { renderFooter, renderNavigation, requireRole } from './auth.js';
import {
  capitalize,
  confirmAction,
  escapeHtml,
  formatCurrency,
  formatDate,
  formatDuration,
  formatPrice,
  safeUrl,
  showAlert,
  showToast,
} from './ui.js';

export async function initInstructorDashboard() {
  const user = await requireRole('instructor');
  if (!user) return;
  renderNavigation('dashboard');
  renderFooter();

  const mount = document.getElementById('instructor-dashboard-root');
  if (!mount) return;

  async function renderDashboard() {
    try {
      const data = await apiRequest('/api/instructors/dashboard');
      const { stats, courses } = data;

      mount.innerHTML = `
        <div class="dash-topbar">
          <div>
            <h1>Instructor Studio</h1>
            <p>Welcome, ${escapeHtml(user.full_name)}. Manage your programming courses, curricula, and revenue.</p>
          </div>
          <a href="/create-course.html" class="btn btn-primary">Create New Course</a>
        </div>

        <div class="kpi-grid" style="grid-template-columns:repeat(3, minmax(0, 1fr));">
          <div class="kpi-card">
            <span class="kpi-label">Total Courses</span>
            <span class="kpi-value">${stats.total_courses}</span>
          </div>
          <div class="kpi-card">
            <span class="kpi-label">Published</span>
            <span class="kpi-value">${stats.published_courses}</span>
          </div>
          <div class="kpi-card">
            <span class="kpi-label">Drafts</span>
            <span class="kpi-value">${stats.draft_courses}</span>
          </div>
          <div class="kpi-card">
            <span class="kpi-label">Enrolled Students</span>
            <span class="kpi-value">${stats.total_students}</span>
          </div>
          <div class="kpi-card">
            <span class="kpi-label">Total Sales</span>
            <span class="kpi-value">${stats.total_sales}</span>
          </div>
          <div class="kpi-card">
            <span class="kpi-label">Total Revenue</span>
            <span class="kpi-value">${escapeHtml(formatCurrency(stats.total_revenue))}</span>
          </div>
        </div>

        <section>
          <h2 style="font-size:1.3rem;margin-bottom:16px;">Your Courses</h2>
          ${
            courses.length
              ? `
              <div class="table-wrap">
                <table class="data-table">
                  <thead>
                    <tr>
                      <th>Course</th>
                      <th>Status</th>
                      <th class="num-col">Price</th>
                      <th class="num-col">Lessons</th>
                      <th class="num-col">Students</th>
                      <th class="num-col">Revenue</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    ${courses
                      .map(
                        (c) => `
                      <tr>
                        <td>
                          <div style="font-weight:600;">${escapeHtml(c.title)}</div>
                          <div style="font-size:0.78rem;color:var(--ink-muted);">${escapeHtml(c.category)} &middot; ${escapeHtml(capitalize(c.difficulty))}</div>
                        </td>
                        <td>
                          <span class="status-label ${c.status === 'published' ? 'status-success' : 'status-warning'}">
                            ${c.status === 'published' ? 'Published' : 'Draft'}
                          </span>
                        </td>
                        <td class="num-col">${escapeHtml(formatPrice(c.price))}</td>
                        <td class="num-col">${c.lesson_count}</td>
                        <td class="num-col">${c.enrolled_count}</td>
                        <td class="num-col">${escapeHtml(formatCurrency(c.revenue))}</td>
                        <td>
                          <div class="table-actions">
                            <a href="/manage-curriculum.html?courseId=${encodeURIComponent(c.id)}" class="btn btn-secondary btn-sm">Curriculum</a>
                            <a href="/edit-course.html?id=${encodeURIComponent(c.id)}" class="btn btn-secondary btn-sm">Edit</a>
                            <a href="/instructor-students.html?courseId=${encodeURIComponent(c.id)}" class="btn btn-secondary btn-sm">Students</a>
                            <a href="/course-details.html?id=${encodeURIComponent(c.id)}" class="btn btn-secondary btn-sm">Preview</a>
                            <button type="button" class="btn btn-secondary btn-sm" data-toggle-publish="${c.id}" data-next-status="${c.status === 'published' ? 'draft' : 'published'}">
                              ${c.status === 'published' ? 'Unpublish' : 'Publish'}
                            </button>
                            <button type="button" class="btn btn-danger btn-sm" data-delete-course="${c.id}" data-course-title="${escapeHtml(c.title)}">Delete</button>
                          </div>
                        </td>
                      </tr>
                    `
                      )
                      .join('')}
                  </tbody>
                </table>
              </div>
            `
              : `
              <div class="empty-state">
                <h3>No courses created yet</h3>
                <p style="color:var(--ink-muted);">Create your first programming course, build modules and lessons, and publish to learners.</p>
                <a href="/create-course.html" class="btn btn-primary">Create First Course</a>
              </div>
            `
          }
        </section>
      `;

      mount.querySelectorAll('[data-toggle-publish]').forEach((btn) => {
        btn.addEventListener('click', async () => {
          const id = btn.getAttribute('data-toggle-publish');
          const nextStatus = btn.getAttribute('data-next-status');
          btn.disabled = true;
          try {
            await apiRequest(`/api/courses/${id}/publish`, {
              method: 'PATCH',
              body: { status: nextStatus },
            });
            showToast(`Course ${nextStatus === 'published' ? 'published' : 'moved to draft'}.`, 'success');
            await renderDashboard();
          } catch (err) {
            showToast(err.message, 'error');
            btn.disabled = false;
          }
        });
      });

      mount.querySelectorAll('[data-delete-course]').forEach((btn) => {
        btn.addEventListener('click', async () => {
          const id = btn.getAttribute('data-delete-course');
          const title = btn.getAttribute('data-course-title');
          const ok = await confirmAction({
            title: 'Delete Course',
            message: `Permanently delete "${title}" along with all modules, lessons, and records? This action cannot be undone.`,
            confirmLabel: 'Delete Course',
            danger: true,
          });
          if (!ok) return;
          try {
            await apiRequest(`/api/courses/${id}`, { method: 'DELETE' });
            showToast('Course deleted.', 'success');
            await renderDashboard();
          } catch (err) {
            showToast(err.message, 'error');
          }
        });
      });
    } catch (err) {
      mount.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
    }
  }

  await renderDashboard();
}

function wireThumbnailUpload(fileInputId, urlInputId, statusId) {
  const fileInput = document.getElementById(fileInputId);
  const urlInput = document.getElementById(urlInputId);
  const statusEl = document.getElementById(statusId);
  if (!fileInput || !urlInput) return;

  fileInput.addEventListener('change', async () => {
    const file = fileInput.files?.[0];
    if (!file) return;
    if (statusEl) statusEl.textContent = 'Uploading thumbnail...';
    const formData = new FormData();
    formData.append('file', file);
    try {
      const res = await apiRequest('/api/courses/upload-thumbnail', {
        method: 'POST',
        body: formData,
        isFormData: true,
      });
      urlInput.value = res.url;
      if (statusEl) statusEl.textContent = `Uploaded: ${res.filename}`;
      showToast('Thumbnail uploaded.', 'success');
    } catch (err) {
      if (statusEl) statusEl.textContent = err.message;
      showToast(err.message, 'error');
    }
  });
}

export async function initCreateCoursePage() {
  const user = await requireRole('instructor');
  if (!user) return;
  renderNavigation('dashboard');
  renderFooter();

  wireThumbnailUpload('course-thumb-file', 'course-thumb-url', 'thumb-upload-status');

  const form = document.getElementById('create-course-form');
  if (!form) return;

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    showAlert('course-form-alert', '');
    const submitBtn = form.querySelector('button[type="submit"]');
    submitBtn.disabled = true;

    const splitLines = (val) =>
      val
        .split('\n')
        .map((s) => s.trim())
        .filter(Boolean);

    const payload = {
      title: document.getElementById('course-title').value.trim(),
      short_description: document.getElementById('course-short-desc').value.trim(),
      detailed_description: document.getElementById('course-detail-desc').value.trim(),
      category: document.getElementById('course-category').value.trim(),
      difficulty: document.getElementById('course-difficulty').value,
      price: Number(document.getElementById('course-price').value || 0),
      duration_minutes: Number(document.getElementById('course-duration').value || 60),
      thumbnail_url: document.getElementById('course-thumb-url').value.trim() || null,
      learning_objectives: splitLines(document.getElementById('course-objectives').value),
      prerequisites: splitLines(document.getElementById('course-prerequisites').value),
      status: 'draft',
    };

    try {
      const created = await apiRequest('/api/courses', {
        method: 'POST',
        body: payload,
      });
      showToast('Course created as draft. Add modules and lessons next.', 'success');
      window.location.href = `/manage-curriculum.html?courseId=${encodeURIComponent(created.course_id)}`;
    } catch (err) {
      showAlert('course-form-alert', err.message, 'error');
      submitBtn.disabled = false;
    }
  });
}

export async function initEditCoursePage() {
  const user = await requireRole('instructor');
  if (!user) return;
  renderNavigation('dashboard');
  renderFooter();

  const params = new URLSearchParams(window.location.search);
  const courseId = params.get('id');
  const form = document.getElementById('edit-course-form');
  if (!form || !courseId) {
    showAlert('course-form-alert', 'Course ID is missing.', 'error');
    return;
  }

  wireThumbnailUpload('course-thumb-file', 'course-thumb-url', 'thumb-upload-status');

  const curriculumLink = document.getElementById('go-curriculum-link');
  if (curriculumLink) {
    curriculumLink.href = `/manage-curriculum.html?courseId=${encodeURIComponent(courseId)}`;
  }

  try {
    const course = await apiRequest(`/api/courses/${encodeURIComponent(courseId)}`);
    if (!course.is_owner) {
      window.location.href = '/instructor-dashboard.html';
      return;
    }
    document.getElementById('course-title').value = course.title || '';
    document.getElementById('course-short-desc').value = course.short_description || '';
    document.getElementById('course-detail-desc').value = course.detailed_description || '';
    document.getElementById('course-category').value = course.category || '';
    document.getElementById('course-difficulty').value = course.difficulty || 'beginner';
    document.getElementById('course-price').value = course.price ?? 0;
    document.getElementById('course-duration').value = course.duration_minutes ?? 60;
    document.getElementById('course-thumb-url').value = course.thumbnail_url || '';
    document.getElementById('course-objectives').value = (course.learning_objectives || []).join('\n');
    document.getElementById('course-prerequisites').value = (course.prerequisites || []).join('\n');
  } catch (err) {
    showAlert('course-form-alert', err.message, 'error');
  }

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    showAlert('course-form-alert', '');
    const splitLines = (val) =>
      val
        .split('\n')
        .map((s) => s.trim())
        .filter(Boolean);

    try {
      await apiRequest(`/api/courses/${encodeURIComponent(courseId)}`, {
        method: 'PUT',
        body: {
          title: document.getElementById('course-title').value.trim(),
          short_description: document.getElementById('course-short-desc').value.trim(),
          detailed_description: document.getElementById('course-detail-desc').value.trim(),
          category: document.getElementById('course-category').value.trim(),
          difficulty: document.getElementById('course-difficulty').value,
          price: Number(document.getElementById('course-price').value || 0),
          duration_minutes: Number(document.getElementById('course-duration').value || 60),
          thumbnail_url: document.getElementById('course-thumb-url').value.trim() || null,
          learning_objectives: splitLines(document.getElementById('course-objectives').value),
          prerequisites: splitLines(document.getElementById('course-prerequisites').value),
        },
      });
      showToast('Course updated successfully.', 'success');
    } catch (err) {
      showAlert('course-form-alert', err.message, 'error');
    }
  });
}

export async function initManageCurriculumPage() {
  const user = await requireRole('instructor');
  if (!user) return;
  renderNavigation('dashboard');
  renderFooter();

  const params = new URLSearchParams(window.location.search);
  const courseId = params.get('courseId');
  const mount = document.getElementById('curriculum-manager-root');
  if (!mount || !courseId) {
    if (mount) mount.innerHTML = `<div class="alert alert-error">Course ID missing.</div>`;
    return;
  }

  async function renderBuilder() {
    try {
      const course = await apiRequest(`/api/courses/${encodeURIComponent(courseId)}`);
      if (!course.is_owner) {
        window.location.href = '/instructor-dashboard.html';
        return;
      }

      const modules = course.modules || [];

      mount.innerHTML = `
        <div class="dash-topbar">
          <div>
            <a href="/instructor-dashboard.html" style="font-size:0.86rem;color:var(--accent);font-weight:600;">&larr; Back to Studio</a>
            <h1 style="margin-top:4px;">Curriculum: ${escapeHtml(course.title)}</h1>
            <p>
              <span class="status-label ${course.status === 'published' ? 'status-success' : 'status-warning'}">
                ${course.status === 'published' ? 'Published' : 'Draft'}
              </span>
              &middot; ${modules.length} modules &middot; ${course.lesson_count} lessons
            </p>
          </div>
          <div style="display:flex;gap:10px;flex-wrap:wrap;">
            <a href="/edit-course.html?id=${encodeURIComponent(course.id)}" class="btn btn-secondary">Edit Course Info</a>
            <button type="button" id="builder-publish-btn" class="btn btn-primary">
              ${course.status === 'published' ? 'Unpublish Course' : 'Publish Course'}
            </button>
          </div>
        </div>

        <section class="surface-panel" style="margin-bottom:24px;">
          <h2 style="font-size:1.15rem;margin-bottom:14px;">Add Module</h2>
          <form id="add-module-form" class="form-grid-2" style="align-items:end;">
            <div class="field-group">
              <label class="field-label" for="new-module-title">Module Title</label>
              <input id="new-module-title" class="input" required minlength="2" placeholder="e.g. Async FastAPI Endpoints" />
            </div>
            <div class="field-group">
              <label class="field-label" for="new-module-desc">Description (Optional)</label>
              <input id="new-module-desc" class="input" placeholder="Short summary of this module" />
            </div>
            <div>
              <button type="submit" class="btn btn-primary">Add Module</button>
            </div>
          </form>
        </section>

        <section id="modules-list-mount">
          ${
            modules.length
              ? modules
                  .map(
                    (mod, idx) => `
                  <div class="builder-module-card" data-module-id="${mod.id}">
                    <div class="builder-module-head">
                      <div>
                        <h3 style="font-size:1.1rem;">${idx + 1}. ${escapeHtml(mod.title)}</h3>
                        ${mod.description ? `<p style="font-size:0.85rem;color:var(--ink-muted);margin-top:2px;">${escapeHtml(mod.description)}</p>` : ''}
                      </div>
                      <div class="table-actions">
                        <button type="button" class="btn btn-ghost btn-sm" data-move-mod="${mod.id}" data-dir="-1" ${idx === 0 ? 'disabled' : ''}>Move Up</button>
                        <button type="button" class="btn btn-ghost btn-sm" data-move-mod="${mod.id}" data-dir="1" ${idx === modules.length - 1 ? 'disabled' : ''}>Move Down</button>
                        <button type="button" class="btn btn-secondary btn-sm" data-edit-mod="${mod.id}">Edit Module</button>
                        <button type="button" class="btn btn-primary btn-sm" data-add-lesson-mod="${mod.id}">Add Lesson</button>
                        <button type="button" class="btn btn-danger btn-sm" data-del-mod="${mod.id}" data-mod-title="${escapeHtml(mod.title)}">Delete</button>
                      </div>
                    </div>

                    <div>
                      ${
                        mod.lessons.length
                          ? mod.lessons
                              .map(
                                (les, lIdx) => `
                              <div class="builder-lesson-row">
                                <div>
                                  <div style="font-weight:600;font-size:0.95rem;">
                                    ${idx + 1}.${lIdx + 1} ${escapeHtml(les.title)}
                                  </div>
                                  <div class="meta-line" style="margin-top:2px;">
                                    <span class="tabular-nums">${formatDuration(les.duration_minutes)}</span>
                                    ${les.is_free_preview ? '<span aria-hidden="true">&middot;</span><span class="status-success">Free Preview</span>' : ''}
                                    ${les.has_video ? '<span aria-hidden="true">&middot;</span><span>Video attached</span>' : ''}
                                    ${les.has_resource ? '<span aria-hidden="true">&middot;</span><span>Resource attached</span>' : ''}
                                  </div>
                                </div>
                                <div class="table-actions">
                                  <button type="button" class="btn btn-secondary btn-sm" data-edit-lesson="${les.id}" data-mod-id="${mod.id}">Edit</button>
                                  <button type="button" class="btn btn-danger btn-sm" data-del-lesson="${les.id}" data-les-title="${escapeHtml(les.title)}">Delete</button>
                                </div>
                              </div>
                            `
                              )
                              .join('')
                          : '<p class="status-muted" style="font-size:0.88rem;">No lessons in this module yet. Click "Add Lesson" above.</p>'
                      }
                    </div>
                  </div>
                `
                  )
                  .join('')
              : '<div class="empty-state"><h3>No modules yet</h3><p style="color:var(--ink-muted);">Create your first module above to begin adding lessons.</p></div>'
          }
        </section>
      `;

      // Publish toggle
      document.getElementById('builder-publish-btn')?.addEventListener('click', async () => {
        const nextStatus = course.status === 'published' ? 'draft' : 'published';
        try {
          await apiRequest(`/api/courses/${course.id}/publish`, {
            method: 'PATCH',
            body: { status: nextStatus },
          });
          showToast(`Course ${nextStatus === 'published' ? 'published' : 'set to draft'}.`, 'success');
          await renderBuilder();
        } catch (err) {
          showToast(err.message, 'error');
        }
      });

      // Add module
      document.getElementById('add-module-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const title = document.getElementById('new-module-title').value.trim();
        const description = document.getElementById('new-module-desc').value.trim() || null;
        try {
          await apiRequest(`/api/courses/${course.id}/modules`, {
            method: 'POST',
            body: { title, description },
          });
          showToast('Module added.', 'success');
          await renderBuilder();
        } catch (err) {
          showToast(err.message, 'error');
        }
      });

      // Reorder modules
      mount.querySelectorAll('[data-move-mod]').forEach((btn) => {
        btn.addEventListener('click', async () => {
          const modId = Number(btn.getAttribute('data-move-mod'));
          const dir = Number(btn.getAttribute('data-dir'));
          const ids = modules.map((m) => m.id);
          const pos = ids.indexOf(modId);
          const target = pos + dir;
          if (target < 0 || target >= ids.length) return;
          [ids[pos], ids[target]] = [ids[target], ids[pos]];
          try {
            await apiRequest(`/api/courses/${course.id}/modules/reorder`, {
              method: 'PUT',
              body: { module_ids: ids },
            });
            await renderBuilder();
          } catch (err) {
            showToast(err.message, 'error');
          }
        });
      });

      // Edit module dialog
      mount.querySelectorAll('[data-edit-mod]').forEach((btn) => {
        btn.addEventListener('click', () => {
          const modId = Number(btn.getAttribute('data-edit-mod'));
          const mod = modules.find((m) => m.id === modId);
          if (mod) openModuleDialog(mod, renderBuilder);
        });
      });

      // Delete module
      mount.querySelectorAll('[data-del-mod]').forEach((btn) => {
        btn.addEventListener('click', async () => {
          const modId = btn.getAttribute('data-del-mod');
          const title = btn.getAttribute('data-mod-title');
          const ok = await confirmAction({
            title: 'Delete Module',
            message: `Delete module "${title}" and all its lessons?`,
            confirmLabel: 'Delete Module',
            danger: true,
          });
          if (!ok) return;
          try {
            await apiRequest(`/api/modules/${modId}`, { method: 'DELETE' });
            showToast('Module deleted.', 'success');
            await renderBuilder();
          } catch (err) {
            showToast(err.message, 'error');
          }
        });
      });

      // Add lesson modal
      mount.querySelectorAll('[data-add-lesson-mod]').forEach((btn) => {
        btn.addEventListener('click', () => {
          const modId = Number(btn.getAttribute('data-add-lesson-mod'));
          openLessonDialog({ moduleId: modId, lesson: null }, renderBuilder);
        });
      });

      // Edit lesson modal
      mount.querySelectorAll('[data-edit-lesson]').forEach((btn) => {
        btn.addEventListener('click', () => {
          const lessonId = Number(btn.getAttribute('data-edit-lesson'));
          const modId = Number(btn.getAttribute('data-mod-id'));
          const mod = modules.find((m) => m.id === modId);
          const lesson = mod?.lessons.find((l) => l.id === lessonId);
          if (lesson) openLessonDialog({ moduleId: modId, lesson }, renderBuilder);
        });
      });

      // Delete lesson
      mount.querySelectorAll('[data-del-lesson]').forEach((btn) => {
        btn.addEventListener('click', async () => {
          const lessonId = btn.getAttribute('data-del-lesson');
          const title = btn.getAttribute('data-les-title');
          const ok = await confirmAction({
            title: 'Delete Lesson',
            message: `Delete lesson "${title}"?`,
            confirmLabel: 'Delete Lesson',
            danger: true,
          });
          if (!ok) return;
          try {
            await apiRequest(`/api/lessons/${lessonId}`, { method: 'DELETE' });
            showToast('Lesson deleted.', 'success');
            await renderBuilder();
          } catch (err) {
            showToast(err.message, 'error');
          }
        });
      });
    } catch (err) {
      mount.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
    }
  }

  await renderBuilder();
}

function openModuleDialog(mod, onSaved) {
  let dialog = document.getElementById('module-edit-dialog');
  if (!dialog) {
    dialog = document.createElement('dialog');
    dialog.id = 'module-edit-dialog';
    dialog.className = 'app-dialog';
    document.body.appendChild(dialog);
  }
  dialog.innerHTML = `
    <div class="dialog-head">
      <h2 style="font-size:1.15rem;">Edit Module</h2>
      <button type="button" class="btn btn-ghost btn-sm" id="mod-dlg-close">Close</button>
    </div>
    <form id="mod-edit-form">
      <div class="dialog-body" style="display:grid;gap:14px;">
        <div class="field-group">
          <label class="field-label" for="mod-dlg-title">Module Title</label>
          <input id="mod-dlg-title" class="input" required minlength="2" value="${escapeHtml(mod.title)}" />
        </div>
        <div class="field-group">
          <label class="field-label" for="mod-dlg-desc">Description</label>
          <textarea id="mod-dlg-desc" class="textarea">${escapeHtml(mod.description || '')}</textarea>
        </div>
      </div>
      <div class="dialog-foot">
        <button type="button" class="btn btn-secondary" id="mod-dlg-cancel">Cancel</button>
        <button type="submit" class="btn btn-primary">Save Module</button>
      </div>
    </form>
  `;
  const close = () => dialog.close();
  dialog.querySelector('#mod-dlg-close').addEventListener('click', close);
  dialog.querySelector('#mod-dlg-cancel').addEventListener('click', close);
  dialog.querySelector('#mod-edit-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      await apiRequest(`/api/modules/${mod.id}`, {
        method: 'PUT',
        body: {
          title: dialog.querySelector('#mod-dlg-title').value.trim(),
          description: dialog.querySelector('#mod-dlg-desc').value.trim() || null,
        },
      });
      dialog.close();
      showToast('Module updated.', 'success');
      onSaved();
    } catch (err) {
      showToast(err.message, 'error');
    }
  });
  dialog.showModal();
}

function openLessonDialog({ moduleId, lesson }, onSaved) {
  let dialog = document.getElementById('lesson-editor-dialog');
  if (!dialog) {
    dialog = document.createElement('dialog');
    dialog.id = 'lesson-editor-dialog';
    dialog.className = 'app-dialog';
    dialog.style.maxWidth = '640px';
    document.body.appendChild(dialog);
  }
  const isEdit = Boolean(lesson);
  dialog.innerHTML = `
    <div class="dialog-head">
      <h2 style="font-size:1.15rem;">${isEdit ? 'Edit Lesson' : 'Add Lesson'}</h2>
      <button type="button" class="btn btn-ghost btn-sm" id="les-dlg-close">Close</button>
    </div>
    <form id="les-editor-form">
      <div class="dialog-body" style="display:grid;gap:14px;max-height:70vh;overflow-y:auto;">
        <div id="les-dlg-alert" hidden></div>
        <div class="form-grid-2">
          <div class="field-group">
            <label class="field-label" for="les-title">Lesson Title</label>
            <input id="les-title" class="input" required minlength="2" value="${escapeHtml(lesson?.title || '')}" />
          </div>
          <div class="field-group">
            <label class="field-label" for="les-duration">Duration (Minutes)</label>
            <input id="les-duration" class="input" type="number" min="1" max="1000" required value="${lesson?.duration_minutes || 15}" />
          </div>
        </div>
        <div class="field-group">
          <label class="field-label" for="les-desc">Short Description</label>
          <input id="les-desc" class="input" value="${escapeHtml(lesson?.description || '')}" placeholder="What this lesson covers" />
        </div>
        <div class="field-group">
          <label class="field-label" for="les-notes">Lesson Notes &amp; Code Snippets (Markdown supported)</label>
          <textarea id="les-notes" class="textarea" style="min-height:130px;">${escapeHtml(lesson?.notes || '')}</textarea>
        </div>
        <div class="form-grid-2">
          <div class="field-group">
            <label class="field-label" for="les-video-url">Video URL (Optional)</label>
            <input id="les-video-url" class="input" value="${escapeHtml(lesson?.video_url || '')}" placeholder="https://... or upload below" />
            <input id="les-video-file" type="file" accept="video/mp4,video/webm,video/quicktime" style="font-size:0.82rem;margin-top:4px;" />
          </div>
          <div class="field-group">
            <label class="field-label" for="les-resource-url">Downloadable Resource URL (Optional)</label>
            <input id="les-resource-url" class="input" value="${escapeHtml(lesson?.resource_url || '')}" placeholder="/uploads/resources/... or upload" />
            <input id="les-resource-name" class="input" value="${escapeHtml(lesson?.resource_name || '')}" placeholder="Resource label (e.g. Starter Code)" style="margin-top:4px;" />
            <input id="les-resource-file" type="file" accept=".pdf,.zip,.py,.js,.ts,.sql,.txt,.md,.json" style="font-size:0.82rem;margin-top:4px;" />
          </div>
        </div>
        <label style="display:flex;align-items:center;gap:8px;font-size:0.9rem;cursor:pointer;">
          <input id="les-preview" type="checkbox" ${lesson?.is_free_preview ? 'checked' : ''} />
          <span>Allow free preview for prospective learners</span>
        </label>
      </div>
      <div class="dialog-foot">
        <button type="button" class="btn btn-secondary" id="les-dlg-cancel">Cancel</button>
        <button type="submit" class="btn btn-primary">${isEdit ? 'Save Changes' : 'Create Lesson'}</button>
      </div>
    </form>
  `;

  const close = () => dialog.close();
  dialog.querySelector('#les-dlg-close').addEventListener('click', close);
  dialog.querySelector('#les-dlg-cancel').addEventListener('click', close);

  const wireMediaUpload = (fileElId, mediaType, urlElId, nameElId = null) => {
    dialog.querySelector(`#${fileElId}`)?.addEventListener('change', async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const fd = new FormData();
      fd.append('media_type', mediaType);
      fd.append('file', file);
      try {
        const res = await apiRequest('/api/lessons/upload-media', {
          method: 'POST',
          body: fd,
          isFormData: true,
        });
        dialog.querySelector(`#${urlElId}`).value = res.url;
        if (nameElId && !dialog.querySelector(`#${nameElId}`).value.trim()) {
          dialog.querySelector(`#${nameElId}`).value = res.filename;
        }
        showToast('File uploaded.', 'success');
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  };
  wireMediaUpload('les-video-file', 'videos', 'les-video-url');
  wireMediaUpload('les-resource-file', 'resources', 'les-resource-url', 'les-resource-name');

  dialog.querySelector('#les-editor-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const payload = {
      title: dialog.querySelector('#les-title').value.trim(),
      duration_minutes: Number(dialog.querySelector('#les-duration').value || 10),
      description: dialog.querySelector('#les-desc').value.trim() || null,
      notes: dialog.querySelector('#les-notes').value.trim() || null,
      video_url: dialog.querySelector('#les-video-url').value.trim() || null,
      resource_url: dialog.querySelector('#les-resource-url').value.trim() || null,
      resource_name: dialog.querySelector('#les-resource-name').value.trim() || null,
      is_free_preview: dialog.querySelector('#les-preview').checked,
    };
    try {
      if (isEdit) {
        await apiRequest(`/api/lessons/${lesson.id}`, { method: 'PUT', body: payload });
        showToast('Lesson updated.', 'success');
      } else {
        await apiRequest(`/api/modules/${moduleId}/lessons`, { method: 'POST', body: payload });
        showToast('Lesson created.', 'success');
      }
      dialog.close();
      onSaved();
    } catch (err) {
      const alertEl = dialog.querySelector('#les-dlg-alert');
      alertEl.textContent = err.message;
      alertEl.className = 'alert alert-error';
      alertEl.hidden = false;
    }
  });

  dialog.showModal();
}

export async function initInstructorStudentsPage() {
  const user = await requireRole('instructor');
  if (!user) return;
  renderNavigation('dashboard');
  renderFooter();

  const mount = document.getElementById('instructor-students-root');
  if (!mount) return;

  const params = new URLSearchParams(window.location.search);
  let selectedCourseId = params.get('courseId');

  try {
    const coursesData = await apiRequest('/api/instructors/courses');
    const courses = coursesData.courses || [];
    if (!courses.length) {
      mount.innerHTML = `<div class="empty-state"><h3>No courses yet</h3><a href="/create-course.html" class="btn btn-primary">Create Course</a></div>`;
      return;
    }
    if (!selectedCourseId || !courses.some((c) => String(c.id) === String(selectedCourseId))) {
      selectedCourseId = String(courses[0].id);
    }

    async function loadStudents(cid) {
      const res = await apiRequest(`/api/instructors/courses/${encodeURIComponent(cid)}/students`);
      const students = res.students || [];
      mount.innerHTML = `
        <div class="dash-topbar">
          <div>
            <h1>Enrolled Students</h1>
            <p>View learner enrollments and lesson completion progress per course.</p>
          </div>
          <div class="field-group" style="min-width:260px;">
            <label class="field-label" for="student-course-select">Select Course</label>
            <select id="student-course-select" class="select">
              ${courses
                .map(
                  (c) => `<option value="${c.id}" ${String(c.id) === String(cid) ? 'selected' : ''}>${escapeHtml(c.title)} (${c.enrolled_count})</option>`
                )
                .join('')}
            </select>
          </div>
        </div>

        ${
          students.length
            ? `
            <div class="table-wrap">
              <table class="data-table">
                <thead>
                  <tr>
                    <th>Learner</th>
                    <th>Email</th>
                    <th class="num-col">Lessons Completed</th>
                    <th class="num-col">Progress</th>
                    <th class="num-col">Amount Paid</th>
                    <th>Enrolled Date</th>
                  </tr>
                </thead>
                <tbody>
                  ${students
                    .map(
                      (s) => `
                    <tr>
                      <td><strong>${escapeHtml(s.full_name)}</strong></td>
                      <td>${escapeHtml(s.email)}</td>
                      <td class="num-col">${s.completed_lessons} / ${s.total_lessons}</td>
                      <td class="num-col">${s.progress_percent}%</td>
                      <td class="num-col">${escapeHtml(formatCurrency(s.amount_paid))}</td>
                      <td style="white-space:nowrap;">${escapeHtml(formatDate(s.enrolled_at))}</td>
                    </tr>
                  `
                    )
                    .join('')}
                </tbody>
              </table>
            </div>
          `
            : `<div class="empty-state"><h3>No learners enrolled in this course yet</h3><p style="color:var(--ink-muted);">Once learners enroll or purchase this course, their progress will appear here.</p></div>`
        }
      `;
      document.getElementById('student-course-select')?.addEventListener('change', (e) => {
        loadStudents(e.target.value);
      });
    }

    await loadStudents(selectedCourseId);
  } catch (err) {
    mount.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
  }
}

export async function initInstructorRevenuePage() {
  const user = await requireRole('instructor');
  if (!user) return;
  renderNavigation('dashboard');
  renderFooter();

  const mount = document.getElementById('instructor-revenue-root');
  if (!mount) return;

  try {
    const data = await apiRequest('/api/instructors/revenue');
    const { summary, course_breakdown, transactions } = data;

    mount.innerHTML = `
      <div class="dash-topbar">
        <div>
          <h1>Revenue &amp; Sales Analytics</h1>
          <p>Verified Razorpay transactions and per-course revenue breakdown.</p>
        </div>
        <a href="/instructor-dashboard.html" class="btn btn-secondary">Back to Studio</a>
      </div>

      <div class="kpi-grid kpi-grid-3">
        <div class="kpi-card">
          <span class="kpi-label">Gross Course Revenue</span>
          <span class="kpi-value">${escapeHtml(formatCurrency(summary.total_revenue))}</span>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">Completed Sales</span>
          <span class="kpi-value">${summary.total_sales}</span>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">Active Courses</span>
          <span class="kpi-value">${course_breakdown.length}</span>
        </div>
      </div>

      <section style="margin-bottom:28px;">
        <h2 style="font-size:1.25rem;margin-bottom:14px;">Revenue by Course</h2>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>Course</th>
                <th>Status</th>
                <th class="num-col">Price</th>
                <th class="num-col">Paid Sales</th>
                <th class="num-col">Revenue</th>
              </tr>
            </thead>
            <tbody>
              ${course_breakdown
                .map(
                  (c) => `
                <tr>
                  <td><strong>${escapeHtml(c.title)}</strong></td>
                  <td><span class="status-label ${c.status === 'published' ? 'status-success' : 'status-warning'}">${escapeHtml(capitalize(c.status))}</span></td>
                  <td class="num-col">${escapeHtml(formatPrice(c.price))}</td>
                  <td class="num-col">${c.sales_count}</td>
                  <td class="num-col"><strong>${escapeHtml(formatCurrency(c.revenue))}</strong></td>
                </tr>
              `
                )
                .join('')}
            </tbody>
          </table>
        </div>
      </section>

      <section>
        <h2 style="font-size:1.25rem;margin-bottom:14px;">Transaction Ledger</h2>
        ${
          transactions.length
            ? `
            <div class="table-wrap">
              <table class="data-table">
                <thead>
                  <tr>
                    <th>Learner</th>
                    <th>Course</th>
                    <th>Order ID</th>
                    <th class="num-col">Amount</th>
                    <th>Status</th>
                    <th>Date</th>
                  </tr>
                </thead>
                <tbody>
                  ${transactions
                    .map(
                      (t) => `
                    <tr>
                      <td>
                        <div style="font-weight:600;">${escapeHtml(t.learner_name)}</div>
                        <div style="font-size:0.78rem;color:var(--ink-muted);">${escapeHtml(t.learner_email)}</div>
                      </td>
                      <td>${escapeHtml(t.course_title)}</td>
                      <td class="font-mono" style="font-size:0.8rem;">${escapeHtml(t.razorpay_order_id)}</td>
                      <td class="num-col">${escapeHtml(formatCurrency(t.amount))}</td>
                      <td><span class="status-label ${t.status === 'success' ? 'status-success' : t.status === 'failed' || t.status === 'cancelled' ? 'status-danger' : 'status-warning'}">${escapeHtml(capitalize(t.status))}</span></td>
                      <td style="white-space:nowrap;">${escapeHtml(formatDate(t.created_at))}</td>
                    </tr>
                  `
                    )
                    .join('')}
                </tbody>
              </table>
            </div>
          `
            : '<p class="status-muted">No payment transactions recorded yet.</p>'
        }
      </section>
    `;
  } catch (err) {
    mount.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
  }
}
