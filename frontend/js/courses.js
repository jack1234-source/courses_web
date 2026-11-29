import { apiRequest, getCurrentUser } from './api.js';
import { initSession, renderFooter, renderNavigation } from './auth.js';
import { startCourseCheckout } from './payments.js';
import {
  capitalize,
  escapeHtml,
  formatDate,
  formatDuration,
  formatPrice,
  renderCourseCard,
  renderMarkdownNotes,
  safeUrl,
  showAlert,
  showToast,
} from './ui.js';

export async function initHomePage() {
  await initSession();
  renderNavigation('home');
  renderFooter();

  const mount = document.getElementById('featured-courses-grid');
  if (!mount) return;

  try {
    const data = await apiRequest('/api/courses?sort=popular');
    const featured = (data.courses || []).slice(0, 6);
    if (featured.length === 0) {
      mount.innerHTML = `<div class="empty-state"><p>No published courses yet.</p></div>`;
      return;
    }
    mount.innerHTML = featured.map(renderCourseCard).join('');
  } catch (err) {
    mount.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
  }
}

export async function initCoursesPage() {
  await initSession();
  renderNavigation('courses');
  renderFooter();

  const grid = document.getElementById('catalog-grid');
  const countEl = document.getElementById('catalog-count');
  const categorySelect = document.getElementById('filter-category');
  const form = document.getElementById('catalog-filter-form');
  if (!grid || !form) return;

  const params = new URLSearchParams(window.location.search);
  const searchInput = document.getElementById('filter-search');
  const diffSelect = document.getElementById('filter-difficulty');
  const priceSelect = document.getElementById('filter-price');
  const ratingSelect = document.getElementById('filter-rating');
  const sortSelect = document.getElementById('filter-sort');

  if (params.get('search')) searchInput.value = params.get('search');
  if (params.get('difficulty')) diffSelect.value = params.get('difficulty');
  if (params.get('price_type')) priceSelect.value = params.get('price_type');
  if (params.get('sort')) sortSelect.value = params.get('sort');

  let categoriesLoaded = false;

  async function loadCourses() {
    grid.innerHTML = Array.from({ length: 3 })
      .map(
        () => `<div class="course-card" style="padding:20px;gap:12px;">
          <div class="skeleton" style="height:170px;"></div>
          <div class="skeleton" style="height:22px;width:75%;"></div>
          <div class="skeleton" style="height:16px;width:90%;"></div>
        </div>`
      )
      .join('');

    const qs = new URLSearchParams();
    if (searchInput.value.trim()) qs.set('search', searchInput.value.trim());
    if (categorySelect.value) qs.set('category', categorySelect.value);
    if (diffSelect.value) qs.set('difficulty', diffSelect.value);
    if (priceSelect.value) qs.set('price_type', priceSelect.value);
    if (ratingSelect.value) qs.set('min_rating', ratingSelect.value);
    if (sortSelect.value) qs.set('sort', sortSelect.value);

    try {
      const data = await apiRequest(`/api/courses?${qs.toString()}`);
      if (!categoriesLoaded && Array.isArray(data.categories)) {
        const current = categorySelect.value;
        categorySelect.innerHTML = `<option value="">All Categories</option>` +
          data.categories.map((cat) => `<option value="${escapeHtml(cat)}">${escapeHtml(cat)}</option>`).join('');
        if (current) categorySelect.value = current;
        else if (params.get('category')) categorySelect.value = params.get('category');
        categoriesLoaded = true;
      }

      const list = data.courses || [];
      if (countEl) {
        countEl.textContent = `${list.length} ${list.length === 1 ? 'course' : 'courses'}`;
      }
      if (list.length === 0) {
        grid.innerHTML = `
          <div class="empty-state" style="grid-column:1 / -1;">
            <h3>No matching courses found</h3>
            <p style="color:var(--ink-muted);">Try clearing one or more filters or searching for another programming topic.</p>
            <button type="button" id="reset-filters-inline" class="btn btn-secondary">Reset Filters</button>
          </div>
        `;
        document.getElementById('reset-filters-inline')?.addEventListener('click', () => {
          form.reset();
          loadCourses();
        });
        return;
      }
      grid.innerHTML = list.map(renderCourseCard).join('');
    } catch (err) {
      grid.innerHTML = `<div class="alert alert-error" style="grid-column:1 / -1;">${escapeHtml(err.message)}</div>`;
    }
  }

  form.addEventListener('submit', (e) => {
    e.preventDefault();
    loadCourses();
  });
  [categorySelect, diffSelect, priceSelect, ratingSelect, sortSelect].forEach((el) => {
    el.addEventListener('change', loadCourses);
  });
  document.getElementById('reset-filters-btn')?.addEventListener('click', () => {
    form.reset();
    loadCourses();
  });

  await loadCourses();
}

export async function initCourseDetailsPage() {
  await initSession();
  renderNavigation('courses');
  renderFooter();

  const params = new URLSearchParams(window.location.search);
  const courseId = params.get('id');
  const mount = document.getElementById('course-detail-root');
  if (!mount || !courseId) {
    if (mount) mount.innerHTML = `<div class="alert alert-error">Course ID is missing.</div>`;
    return;
  }

  async function renderCourse() {
    try {
      const [course, reviewsData] = await Promise.all([
        apiRequest(`/api/courses/${encodeURIComponent(courseId)}`),
        apiRequest(`/api/courses/${encodeURIComponent(courseId)}/reviews`).catch(() => ({ reviews: [], total_reviews: 0 })),
      ]);

      document.title = `${course.title} — CodeCraft Academy`;
      const user = getCurrentUser();

      let ctaMarkup = '';
      if (course.is_owner) {
        ctaMarkup = `
          <a href="/manage-curriculum.html?courseId=${encodeURIComponent(course.id)}" class="btn btn-primary btn-lg" style="width:100%;">Manage Curriculum</a>
          <a href="/edit-course.html?id=${encodeURIComponent(course.id)}" class="btn btn-secondary" style="width:100%;margin-top:10px;">Edit Course Details</a>
        `;
      } else if (course.is_enrolled) {
        const resumeParam = course.last_accessed_lesson_id ? `&lessonId=${course.last_accessed_lesson_id}` : '';
        ctaMarkup = `
          <div style="margin-bottom:14px;">
            <div style="display:flex;justify-content:space-between;font-size:0.85rem;margin-bottom:6px;">
              <span>Your Progress</span>
              <strong class="tabular-nums">${course.progress_percent}%</strong>
            </div>
            <div class="progress-track"><div class="progress-fill" style="width:${course.progress_percent}%;"></div></div>
          </div>
          <a href="/learning.html?courseId=${encodeURIComponent(course.id)}${resumeParam}" class="btn btn-primary btn-lg" style="width:100%;">
            ${course.progress_percent > 0 ? 'Continue Learning' : 'Start Learning'}
          </a>
        `;
      } else if (!user) {
        const nextUrl = encodeURIComponent(window.location.pathname + window.location.search);
        ctaMarkup = `
          <a href="/login.html?next=${nextUrl}" class="btn btn-primary btn-lg" style="width:100%;">
            ${course.price > 0 ? `Sign In to Buy (${formatPrice(course.price)})` : 'Sign In to Enroll Free'}
          </a>
        `;
      } else if (user.role === 'instructor') {
        ctaMarkup = `<p class="status-muted" style="font-size:0.88rem;">Signed in as Instructor. Switch to a Learner account to enroll in courses.</p>`;
      } else if (course.price <= 0) {
        ctaMarkup = `<button type="button" id="enroll-free-btn" class="btn btn-primary btn-lg" style="width:100%;">Enroll for Free</button>`;
      } else {
        ctaMarkup = `<button type="button" id="buy-course-btn" class="btn btn-primary btn-lg" style="width:100%;">Buy Now &middot; ${escapeHtml(formatPrice(course.price))}</button>`;
      }

      const objectivesHtml = (course.learning_objectives || []).length
        ? `<ul style="margin:12px 0 0;padding-left:20px;display:grid;gap:8px;color:var(--ink-secondary);">
            ${course.learning_objectives.map((obj) => `<li>${escapeHtml(obj)}</li>`).join('')}
           </ul>`
        : '<p class="status-muted">Structured lessons with hands-on exercises.</p>';

      const prereqHtml = (course.prerequisites || []).length
        ? `<ul style="margin:12px 0 0;padding-left:20px;display:grid;gap:8px;color:var(--ink-secondary);">
            ${course.prerequisites.map((p) => `<li>${escapeHtml(p)}</li>`).join('')}
           </ul>`
        : '<p class="status-muted">No strict prerequisites.</p>';

      const modulesHtml = (course.modules || []).length
        ? course.modules
            .map(
              (mod, idx) => `
              <div class="curriculum-module">
                <button type="button" class="curriculum-module-header" aria-expanded="true" data-toggle-module="${mod.id}">
                  <div>
                    <strong style="font-size:1rem;">${idx + 1}. ${escapeHtml(mod.title)}</strong>
                    ${mod.description ? `<div style="font-size:0.84rem;color:var(--ink-muted);margin-top:2px;">${escapeHtml(mod.description)}</div>` : ''}
                  </div>
                  <span class="meta-line tabular-nums">${mod.lessons.length} lessons</span>
                </button>
                <div class="curriculum-lessons" id="mod-lessons-${mod.id}">
                  ${mod.lessons
                    .map(
                      (les, lIdx) => `
                    <div class="curriculum-lesson-row">
                      <div>
                        <div style="font-weight:500;font-size:0.94rem;">${idx + 1}.${lIdx + 1} ${escapeHtml(les.title)}</div>
                        ${les.description ? `<div style="font-size:0.82rem;color:var(--ink-muted);">${escapeHtml(les.description)}</div>` : ''}
                      </div>
                      <div style="display:flex;align-items:center;gap:12px;flex-shrink:0;">
                        ${
                          les.is_free_preview
                            ? `<button type="button" class="btn btn-secondary btn-sm" data-preview-lesson="${les.id}">Free Preview</button>`
                            : `<span class="status-muted" style="font-size:0.8rem;">${course.is_enrolled ? 'Unlocked' : 'Enrolled only'}</span>`
                        }
                        <span class="font-mono" style="font-size:0.82rem;color:var(--ink-muted);">${formatDuration(les.duration_minutes)}</span>
                      </div>
                    </div>
                  `
                    )
                    .join('')}
                </div>
              </div>
            `
            )
            .join('')
        : '<p class="status-muted">Curriculum modules are being prepared.</p>';

      const reviews = reviewsData.reviews || [];
      const reviewsHtml = reviews.length
        ? reviews
            .map(
              (r) => `
              <div class="review-item">
                <div style="display:flex;justify-content:space-between;gap:12px;align-items:center;">
                  <strong>${escapeHtml(r.learner_name)}</strong>
                  <span class="meta-line tabular-nums">${r.rating}/5 &middot; ${escapeHtml(formatDate(r.created_at))}</span>
                </div>
                <p style="margin-top:8px;color:var(--ink-secondary);">${escapeHtml(r.comment)}</p>
              </div>
            `
            )
            .join('')
        : '<p class="status-muted">No reviews yet. Enroll to leave the first rating.</p>';

      const reviewFormHtml = course.is_enrolled && user?.role === 'learner'
        ? `
          <form id="course-review-form" style="margin-top:20px;padding-top:20px;border-top:1px solid var(--border);display:grid;gap:12px;">
            <h3 style="font-size:1.05rem;">Write a Review</h3>
            <div id="review-alert" hidden></div>
            <div class="field-group">
              <label class="field-label" for="review-rating">Rating</label>
              <select id="review-rating" class="select" style="max-width:200px;">
                <option value="5">5 - Excellent</option>
                <option value="4">4 - Very Good</option>
                <option value="3">3 - Solid</option>
                <option value="2">2 - Needs Work</option>
                <option value="1">1 - Poor</option>
              </select>
            </div>
            <div class="field-group">
              <label class="field-label" for="review-comment">Your Feedback</label>
              <textarea id="review-comment" class="textarea" required minlength="5" placeholder="Share what you built or learned in this course..."></textarea>
            </div>
            <div>
              <button type="submit" class="btn btn-primary">Submit Review</button>
            </div>
          </form>
        `
        : '';

      const thumbSrc = safeUrl(course.thumbnail_url, '');
      mount.innerHTML = `
        <div class="detail-layout">
          <div>
            <div class="meta-line" style="margin-bottom:10px;">
              <span>${escapeHtml(course.category)}</span>
              <span aria-hidden="true">&middot;</span>
              <span>${escapeHtml(capitalize(course.difficulty))}</span>
              <span aria-hidden="true">&middot;</span>
              <span class="tabular-nums">${escapeHtml(formatDuration(course.duration_minutes))}</span>
              <span aria-hidden="true">&middot;</span>
              <span class="tabular-nums">${course.enrolled_count} enrolled</span>
            </div>
            <h1 style="font-size:clamp(1.85rem, 3vw, 2.5rem);line-height:1.15;">${escapeHtml(course.title)}</h1>
            <p style="margin-top:14px;font-size:1.05rem;color:var(--ink-secondary);">${escapeHtml(course.short_description)}</p>
            <div style="margin-top:16px;font-size:0.92rem;color:var(--ink-secondary);">
              Taught by <a href="/instructor-profile.html?id=${encodeURIComponent(course.instructor.id)}" style="color:var(--accent);font-weight:600;">${escapeHtml(course.instructor.full_name)}</a>
              ${course.instructor.headline ? ` &middot; ${escapeHtml(course.instructor.headline)}` : ''}
            </div>

            <div style="margin-top:32px;display:grid;gap:28px;">
              <section class="surface-panel">
                <h2 style="font-size:1.25rem;">What You Will Learn</h2>
                ${objectivesHtml}
              </section>

              <section class="surface-panel">
                <h2 style="font-size:1.25rem;">About This Course</h2>
                <p style="margin-top:12px;color:var(--ink-secondary);white-space:pre-line;">${escapeHtml(course.detailed_description)}</p>
                <h3 style="font-size:1.05rem;margin-top:20px;">Prerequisites</h3>
                ${prereqHtml}
              </section>

              <section>
                <div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:14px;">
                  <h2 style="font-size:1.35rem;">Course Curriculum</h2>
                  <span class="meta-line tabular-nums">${course.modules.length} ${course.modules.length === 1 ? 'module' : 'modules'} &middot; ${course.lesson_count} ${course.lesson_count === 1 ? 'lesson' : 'lessons'}</span>
                </div>
                ${modulesHtml}
              </section>

              <section class="surface-panel">
                <div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:12px;">
                  <h2 style="font-size:1.25rem;">Student Ratings &amp; Reviews</h2>
                  <span class="meta-line tabular-nums">${course.average_rating > 0 ? `${course.average_rating.toFixed(1)} average` : 'No ratings yet'} &middot; ${course.review_count} ${course.review_count === 1 ? 'review' : 'reviews'}</span>
                </div>
                ${reviewsHtml}
                ${reviewFormHtml}
              </section>
            </div>
          </div>

          <aside class="surface-panel sticky-purchase">
            ${
              thumbSrc
                ? `<img src="${escapeHtml(thumbSrc)}" alt="${escapeHtml(course.title)}" referrerpolicy="no-referrer" style="width:100%;aspect-ratio:4/3;object-fit:cover;border-radius:var(--radius-sm);margin-bottom:18px;" />`
                : ''
            }
            <div style="display:flex;align-items:baseline;justify-content:space-between;margin-bottom:16px;">
              <span style="font-size:1.75rem;font-weight:800;font-family:var(--font-display);" class="tabular-nums">${escapeHtml(formatPrice(course.price))}</span>
              <span class="meta-line tabular-nums">${course.lesson_count} ${course.lesson_count === 1 ? 'lesson' : 'lessons'}</span>
            </div>
            ${ctaMarkup}
            <div style="margin-top:18px;padding-top:16px;border-top:1px solid var(--border);display:grid;gap:8px;font-size:0.86rem;color:var(--ink-secondary);">
              <div style="display:flex;justify-content:space-between;"><span>Skill Level</span><strong>${escapeHtml(capitalize(course.difficulty))}</strong></div>
              <div style="display:flex;justify-content:space-between;"><span>Total Duration</span><strong class="tabular-nums">${escapeHtml(formatDuration(course.duration_minutes))}</strong></div>
              <div style="display:flex;justify-content:space-between;"><span>Access</span><strong>Full Lifetime Access</strong></div>
            </div>
          </aside>
        </div>
      `;

      // Bind module toggles
      mount.querySelectorAll('[data-toggle-module]').forEach((btn) => {
        btn.addEventListener('click', () => {
          const modId = btn.getAttribute('data-toggle-module');
          const panel = document.getElementById(`mod-lessons-${modId}`);
          const expanded = btn.getAttribute('aria-expanded') === 'true';
          btn.setAttribute('aria-expanded', expanded ? 'false' : 'true');
          panel.hidden = expanded;
        });
      });

      // Bind free preview buttons
      mount.querySelectorAll('[data-preview-lesson]').forEach((btn) => {
        btn.addEventListener('click', async () => {
          const lessonId = btn.getAttribute('data-preview-lesson');
          try {
            const lesson = await apiRequest(`/api/lessons/${lessonId}`);
            openPreviewModal(lesson);
          } catch (err) {
            showToast(err.message, 'error');
          }
        });
      });

      // Free enrollment
      document.getElementById('enroll-free-btn')?.addEventListener('click', async (e) => {
        const btn = e.currentTarget;
        btn.disabled = true;
        btn.textContent = 'Enrolling...';
        try {
          await apiRequest(`/api/courses/${course.id}/enroll-free`, { method: 'POST' });
          showToast('Enrolled successfully!', 'success');
          await renderCourse();
        } catch (err) {
          showToast(err.message, 'error');
          btn.disabled = false;
          btn.textContent = 'Enroll for Free';
        }
      });

      // Paid Razorpay checkout
      document.getElementById('buy-course-btn')?.addEventListener('click', () => {
        startCourseCheckout(course.id, () => {
          renderCourse();
        });
      });

      // Review submission
      document.getElementById('course-review-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        showAlert('review-alert', '');
        const rating = Number(document.getElementById('review-rating').value);
        const comment = document.getElementById('review-comment').value.trim();
        try {
          const res = await apiRequest(`/api/courses/${course.id}/reviews`, {
            method: 'POST',
            body: { rating, comment },
          });
          showToast(res.message || 'Review saved.', 'success');
          await renderCourse();
        } catch (err) {
          showAlert('review-alert', err.message, 'error');
        }
      });
    } catch (err) {
      mount.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
    }
  }

  await renderCourse();
}

function openPreviewModal(lesson) {
  let dialog = document.getElementById('lesson-preview-dialog');
  if (!dialog) {
    dialog = document.createElement('dialog');
    dialog.id = 'lesson-preview-dialog';
    dialog.className = 'app-dialog';
    dialog.style.maxWidth = '680px';
    document.body.appendChild(dialog);
  }

  const videoSafe = safeUrl(lesson.video_url, '');
  const videoMarkup = videoSafe
    ? `<div class="video-frame" style="margin-bottom:16px;"><video controls src="${escapeHtml(videoSafe)}"></video></div>`
    : '';

  dialog.innerHTML = `
    <div class="dialog-head">
      <div>
        <div class="meta-line"><span>Free Preview</span> &middot; <span>${formatDuration(lesson.duration_minutes)}</span></div>
        <h2 style="font-size:1.15rem;margin-top:4px;">${escapeHtml(lesson.title)}</h2>
      </div>
      <button type="button" class="btn btn-ghost btn-sm" id="close-preview-btn">Close</button>
    </div>
    <div class="dialog-body" style="max-height:70vh;overflow-y:auto;">
      ${videoMarkup}
      ${lesson.description ? `<p style="margin-bottom:14px;color:var(--ink-secondary);">${escapeHtml(lesson.description)}</p>` : ''}
      <div class="notes-panel" style="margin-top:0;">${renderMarkdownNotes(lesson.notes)}</div>
    </div>
  `;
  dialog.querySelector('#close-preview-btn').addEventListener('click', () => dialog.close(), { once: true });
  dialog.showModal();
}

export async function initInstructorProfilePage() {
  await initSession();
  renderNavigation('courses');
  renderFooter();

  const params = new URLSearchParams(window.location.search);
  const instructorId = params.get('id');
  const mount = document.getElementById('instructor-profile-root');
  if (!mount || !instructorId) {
    if (mount) mount.innerHTML = `<div class="alert alert-error">Instructor ID missing.</div>`;
    return;
  }

  try {
    const data = await apiRequest(`/api/users/instructors/${encodeURIComponent(instructorId)}`);
    const { instructor, stats, courses } = data;
    document.title = `${instructor.full_name} — Instructor Profile`;

    mount.innerHTML = `
      <div class="surface-panel" style="margin-bottom:32px;">
        <div class="meta-line">
          <span>Instructor</span>
          ${instructor.expertise ? `<span aria-hidden="true">&middot;</span><span>${escapeHtml(instructor.expertise)}</span>` : ''}
        </div>
        <h1 style="font-size:2rem;margin-top:6px;">${escapeHtml(instructor.full_name)}</h1>
        ${instructor.headline ? `<p style="margin-top:6px;font-size:1.05rem;color:var(--ink-secondary);">${escapeHtml(instructor.headline)}</p>` : ''}
        ${instructor.bio ? `<p style="margin-top:14px;color:var(--ink-secondary);max-width:72ch;">${escapeHtml(instructor.bio)}</p>` : ''}
        <div class="proof-strip" style="margin-top:24px;padding-top:20px;grid-template-columns:repeat(3, minmax(0, 1fr));">
          <div class="proof-item">
            <span class="proof-value">${stats.published_courses}</span>
            <span class="proof-label">Published Courses</span>
          </div>
          <div class="proof-item">
            <span class="proof-value">${stats.total_students}</span>
            <span class="proof-label">Enrolled Learners</span>
          </div>
          <div class="proof-item">
            <span class="proof-value">${stats.average_rating > 0 ? stats.average_rating.toFixed(1) : 'New'}</span>
            <span class="proof-label">Average Course Rating</span>
          </div>
        </div>
      </div>

      <h2 style="font-size:1.4rem;margin-bottom:20px;">Courses by ${escapeHtml(instructor.full_name)}</h2>
      <div class="course-grid">
        ${
          courses.length
            ? courses
                .map((c) =>
                  renderCourseCard({
                    ...c,
                    instructor: { id: instructor.id, full_name: instructor.full_name },
                  })
                )
                .join('')
            : '<div class="empty-state"><p>No published courses yet.</p></div>'
        }
      </div>
    `;
  } catch (err) {
    mount.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
  }
}
