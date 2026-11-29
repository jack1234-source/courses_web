import { apiRequest } from './api.js';
import { renderFooter, renderNavigation, requireRole } from './auth.js';
import {
  capitalize,
  escapeHtml,
  formatDate,
  formatDuration,
  formatPrice,
  renderMarkdownNotes,
  safeUrl,
  showAlert,
  showToast,
} from './ui.js';

function statusClass(status) {
  if (status === 'success') return 'status-success';
  if (status === 'failed' || status === 'cancelled') return 'status-danger';
  if (status === 'pending' || status === 'created') return 'status-warning';
  return 'status-muted';
}

export async function initLearnerDashboard() {
  const user = await requireRole('learner');
  if (!user) return;
  renderNavigation('dashboard');
  renderFooter();

  const mount = document.getElementById('learner-dashboard-root');
  if (!mount) return;

  try {
    const data = await apiRequest('/api/learners/dashboard');
    const { stats, continue_learning, courses, recent_activity, recent_payments } = data;

    const continueMarkup = continue_learning
      ? `
        <section class="surface-panel" style="margin-bottom:28px;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:20px;">
          <div style="flex:1;min-width:260px;">
            <div class="meta-line"><span>Continue Learning</span> &middot; <span>${escapeHtml(continue_learning.category)}</span></div>
            <h2 style="font-size:1.35rem;margin-top:4px;">${escapeHtml(continue_learning.title)}</h2>
            <p style="font-size:0.88rem;color:var(--ink-muted);margin-top:4px;">
              ${continue_learning.completed_lessons} of ${continue_learning.total_lessons} lessons completed (${continue_learning.progress_percent}%)
            </p>
            <div class="progress-track" style="margin-top:12px;max-width:420px;">
              <div class="progress-fill" style="width:${continue_learning.progress_percent}%;"></div>
            </div>
          </div>
          <a href="/learning.html?courseId=${encodeURIComponent(continue_learning.course_id)}${
            continue_learning.last_accessed_lesson_id ? `&lessonId=${continue_learning.last_accessed_lesson_id}` : ''
          }" class="btn btn-primary btn-lg">Resume Course</a>
        </section>
      `
      : `
        <section class="empty-state" style="margin-bottom:28px;">
          <h2>Start Your First Programming Course</h2>
          <p style="color:var(--ink-muted);max-width:46ch;">Browse our catalog of structured Python, Algorithms, Databases, and JavaScript courses.</p>
          <a href="/courses.html" class="btn btn-primary">Explore Courses</a>
        </section>
      `;

    const coursesMarkup = courses.length
      ? `
        <div class="course-grid" style="grid-template-columns:repeat(auto-fill, minmax(290px, 1fr));">
          ${courses
            .map(
              (c) => `
            <article class="course-card">
              <div class="course-body">
                <div class="meta-line">
                  <span>${escapeHtml(c.category)}</span>
                  <span aria-hidden="true">&middot;</span>
                  <span>${escapeHtml(capitalize(c.difficulty))}</span>
                </div>
                <h3 class="course-title">${escapeHtml(c.title)}</h3>
                <div style="margin-top:6px;">
                  <div style="display:flex;justify-content:space-between;font-size:0.82rem;margin-bottom:6px;color:var(--ink-secondary);">
                    <span>${c.completed_lessons}/${c.total_lessons} lessons</span>
                    <strong class="tabular-nums">${c.progress_percent}%</strong>
                  </div>
                  <div class="progress-track"><div class="progress-fill" style="width:${c.progress_percent}%;"></div></div>
                </div>
                <div class="course-footer">
                  <span class="status-label ${c.is_completed ? 'status-success' : 'status-muted'}">
                    ${c.is_completed ? 'Completed' : 'In Progress'}
                  </span>
                  <a href="/learning.html?courseId=${encodeURIComponent(c.course_id)}${
                    c.last_accessed_lesson_id ? `&lessonId=${c.last_accessed_lesson_id}` : ''
                  }" class="btn btn-secondary btn-sm">Open</a>
                </div>
              </div>
            </article>
          `
            )
            .join('')}
        </div>
      `
      : '<p class="status-muted">No enrolled courses yet.</p>';

    const activityMarkup = recent_activity.length
      ? `<ul style="list-style:none;margin:0;padding:0;display:grid;gap:12px;">
          ${recent_activity
            .map(
              (a) => `
            <li style="display:flex;justify-content:space-between;gap:12px;padding-bottom:12px;border-bottom:1px solid var(--border);">
              <div>
                <div style="font-weight:600;font-size:0.92rem;">Completed: ${escapeHtml(a.lesson_title)}</div>
                <div style="font-size:0.82rem;color:var(--ink-muted);">${escapeHtml(a.course_title)}</div>
              </div>
              <span class="font-mono" style="font-size:0.8rem;color:var(--ink-muted);white-space:nowrap;">${escapeHtml(formatDate(a.completed_at))}</span>
            </li>
          `
            )
            .join('')}
         </ul>`
      : '<p class="status-muted">Complete lessons to see your recent study activity here.</p>';

    const paymentsMarkup = recent_payments.length
      ? `
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>Course</th>
                <th>Order ID</th>
                <th class="num-col">Amount</th>
                <th>Status</th>
                <th>Date</th>
              </tr>
            </thead>
            <tbody>
              ${recent_payments
                .map(
                  (p) => `
                <tr>
                  <td><strong>${escapeHtml(p.course_title)}</strong></td>
                  <td class="font-mono" style="font-size:0.8rem;">${escapeHtml(p.razorpay_order_id)}</td>
                  <td class="num-col">${escapeHtml(formatPrice(p.amount))}</td>
                  <td><span class="status-label ${statusClass(p.status)}">${escapeHtml(capitalize(p.status))}</span></td>
                  <td style="white-space:nowrap;">${escapeHtml(formatDate(p.created_at))}</td>
                </tr>
              `
                )
                .join('')}
            </tbody>
          </table>
        </div>
      `
      : '<p class="status-muted">No payments recorded yet.</p>';

    mount.innerHTML = `
      <div class="dash-topbar">
        <div>
          <h1>Welcome back, ${escapeHtml(user.full_name)}</h1>
          <p>Track your active programming courses, resume lessons, and review your progress.</p>
        </div>
        <a href="/courses.html" class="btn btn-primary">Browse Catalog</a>
      </div>

      <div class="kpi-grid">
        <div class="kpi-card">
          <span class="kpi-label">Enrolled Courses</span>
          <span class="kpi-value">${stats.total_enrolled}</span>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">In Progress</span>
          <span class="kpi-value">${stats.in_progress}</span>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">Completed</span>
          <span class="kpi-value">${stats.completed}</span>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">Average Progress</span>
          <span class="kpi-value">${stats.average_progress}%</span>
        </div>
      </div>

      ${continueMarkup}

      <section style="margin-bottom:32px;">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;">
          <h2 style="font-size:1.3rem;">My Courses</h2>
          <a href="/my-courses.html" style="font-size:0.9rem;color:var(--accent);font-weight:600;">View All</a>
        </div>
        ${coursesMarkup}
      </section>

      <div class="form-grid-2" style="align-items:start;">
        <section class="surface-panel">
          <h2 style="font-size:1.15rem;margin-bottom:16px;">Recent Learning Activity</h2>
          ${activityMarkup}
        </section>
        <section>
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
            <h2 style="font-size:1.15rem;">Recent Payments</h2>
            <a href="/payment-history.html" style="font-size:0.86rem;color:var(--accent);font-weight:600;">Full History</a>
          </div>
          ${paymentsMarkup}
        </section>
      </div>
    `;
  } catch (err) {
    mount.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
  }
}

export async function initMyCoursesPage() {
  const user = await requireRole('learner');
  if (!user) return;
  renderNavigation('dashboard');
  renderFooter();

  const mount = document.getElementById('my-courses-root');
  if (!mount) return;

  try {
    const data = await apiRequest('/api/learners/my-courses');
    const allCourses = data.courses || [];
    let filter = 'all';

    const renderList = () => {
      const filtered = allCourses.filter((c) => {
        if (filter === 'in-progress') return !c.is_completed;
        if (filter === 'completed') return c.is_completed;
        return true;
      });

      const listEl = document.getElementById('my-courses-grid');
      if (!filtered.length) {
        listEl.innerHTML = `
          <div class="empty-state" style="grid-column:1 / -1;">
            <h3>No courses in this view</h3>
            <p style="color:var(--ink-muted);">Enroll in a course from the catalog to start learning.</p>
            <a href="/courses.html" class="btn btn-primary">Browse Courses</a>
          </div>
        `;
        return;
      }

      listEl.innerHTML = filtered
        .map(
          (c) => `
        <article class="course-card">
          <div class="course-body">
            <div class="meta-line">
              <span>${escapeHtml(c.category)}</span>
              <span aria-hidden="true">&middot;</span>
              <span>${escapeHtml(capitalize(c.difficulty))}</span>
              <span aria-hidden="true">&middot;</span>
              <span>${escapeHtml(formatDuration(c.duration_minutes))}</span>
            </div>
            <h3 class="course-title">${escapeHtml(c.title)}</h3>
            <p style="font-size:0.85rem;color:var(--ink-muted);">Instructor: ${escapeHtml(c.instructor_name)}</p>
            <div style="margin-top:8px;">
              <div style="display:flex;justify-content:space-between;font-size:0.82rem;margin-bottom:6px;">
                <span>${c.completed_lessons}/${c.total_lessons} lessons completed</span>
                <strong class="tabular-nums">${c.progress_percent}%</strong>
              </div>
              <div class="progress-track"><div class="progress-fill" style="width:${c.progress_percent}%;"></div></div>
            </div>
            <div class="course-footer">
              <span class="status-label ${c.is_completed ? 'status-success' : 'status-warning'}">
                ${c.is_completed ? 'Completed' : 'In Progress'}
              </span>
              <a href="/learning.html?courseId=${encodeURIComponent(c.course_id)}${
                c.last_accessed_lesson_id ? `&lessonId=${c.last_accessed_lesson_id}` : ''
              }" class="btn btn-primary btn-sm">${c.progress_percent > 0 ? 'Continue' : 'Start'}</a>
            </div>
          </div>
        </article>
      `
        )
        .join('');
    };

    mount.innerHTML = `
      <div class="dash-topbar">
        <div>
          <h1>My Enrolled Courses</h1>
          <p>Resume any course right where you left off.</p>
        </div>
        <div class="segmented-group" role="tablist" aria-label="Course progress filter">
          <button type="button" class="segmented-btn active" data-course-filter="all">All (${allCourses.length})</button>
          <button type="button" class="segmented-btn" data-course-filter="in-progress">In Progress</button>
          <button type="button" class="segmented-btn" data-course-filter="completed">Completed</button>
        </div>
      </div>
      <div id="my-courses-grid" class="course-grid" style="grid-template-columns:repeat(auto-fill, minmax(300px, 1fr));"></div>
    `;

    mount.querySelectorAll('[data-course-filter]').forEach((btn) => {
      btn.addEventListener('click', () => {
        filter = btn.getAttribute('data-course-filter');
        mount.querySelectorAll('[data-course-filter]').forEach((b) => b.classList.toggle('active', b === btn));
        renderList();
      });
    });

    renderList();
  } catch (err) {
    mount.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
  }
}

export async function initPaymentHistoryPage() {
  const user = await requireRole('learner');
  if (!user) return;
  renderNavigation('dashboard');
  renderFooter();

  const mount = document.getElementById('payment-history-root');
  if (!mount) return;

  try {
    const data = await apiRequest('/api/learners/payments');
    const payments = data.payments || [];

    mount.innerHTML = `
      <div class="dash-topbar">
        <div>
          <h1>Payment &amp; Enrollment History</h1>
          <p>Verified Razorpay orders, payment IDs, and transaction statuses.</p>
        </div>
        <a href="/courses.html" class="btn btn-secondary">Browse Courses</a>
      </div>
      ${
        payments.length
          ? `
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Course</th>
                  <th>Order ID</th>
                  <th>Payment ID</th>
                  <th class="num-col">Amount</th>
                  <th>Status</th>
                  <th>Date</th>
                </tr>
              </thead>
              <tbody>
                ${payments
                  .map(
                    (p) => `
                  <tr>
                    <td><a href="/course-details.html?id=${encodeURIComponent(p.course_id)}" style="font-weight:600;color:var(--accent);">${escapeHtml(p.course_title)}</a></td>
                    <td class="font-mono" style="font-size:0.8rem;">${escapeHtml(p.razorpay_order_id)}</td>
                    <td class="font-mono" style="font-size:0.8rem;">${escapeHtml(p.razorpay_payment_id || '—')}</td>
                    <td class="num-col">${escapeHtml(formatPrice(p.amount))}</td>
                    <td>
                      <span class="status-label ${statusClass(p.status)}">${escapeHtml(capitalize(p.status))}</span>
                      ${p.failure_reason ? `<div style="font-size:0.78rem;color:var(--ink-muted);">${escapeHtml(p.failure_reason)}</div>` : ''}
                    </td>
                    <td style="white-space:nowrap;">${escapeHtml(formatDate(p.created_at))}</td>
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
            <h3>No payment transactions yet</h3>
            <p style="color:var(--ink-muted);">Your Razorpay course purchases will appear here.</p>
            <a href="/courses.html" class="btn btn-primary">Explore Paid Courses</a>
          </div>
        `
      }
    `;
  } catch (err) {
    mount.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
  }
}

export async function initLearningPage() {
  const user = await requireRole('learner');
  if (!user) return;
  renderNavigation('dashboard');

  const params = new URLSearchParams(window.location.search);
  const courseId = params.get('courseId');
  const requestedLessonId = params.get('lessonId');
  const mount = document.getElementById('learning-workspace-root');
  if (!mount || !courseId) {
    if (mount) mount.innerHTML = `<div class="container section"><div class="alert alert-error">Course ID missing.</div></div>`;
    return;
  }

  let course = null;
  let flatLessons = [];
  let currentLesson = null;

  async function loadCourseAndLesson() {
    try {
      course = await apiRequest(`/api/courses/${encodeURIComponent(courseId)}`);
      if (!course.is_enrolled) {
        window.location.href = `/course-details.html?id=${encodeURIComponent(courseId)}`;
        return;
      }

      document.title = `${course.title} — Learning Workspace`;
      flatLessons = [];
      for (const mod of course.modules || []) {
        for (const les of mod.lessons || []) {
          flatLessons.push({ ...les, moduleTitle: mod.title });
        }
      }

      if (flatLessons.length === 0) {
        mount.innerHTML = `<div class="container section"><div class="empty-state"><h2>No lessons published yet</h2><a href="/learner-dashboard.html" class="btn btn-secondary">Back to Dashboard</a></div></div>`;
        return;
      }

      const targetId = Number(requestedLessonId) || course.last_accessed_lesson_id || flatLessons[0].id;
      const initial = flatLessons.find((l) => l.id === targetId) || flatLessons[0];
      await selectLesson(initial.id, false);
    } catch (err) {
      mount.innerHTML = `<div class="container section"><div class="alert alert-error">${escapeHtml(err.message)}</div></div>`;
    }
  }

  async function selectLesson(lessonId, updateUrl = true) {
    const lessonData = await apiRequest(`/api/lessons/${encodeURIComponent(lessonId)}`);
    currentLesson = lessonData;
    if (updateUrl) {
      const nextQs = new URLSearchParams(window.location.search);
      nextQs.set('lessonId', String(lessonId));
      window.history.replaceState({}, '', `${window.location.pathname}?${nextQs.toString()}`);
    }
    renderWorkspace();
  }

  function renderVideoOrStage(lesson) {
    const vUrl = safeUrl(lesson.video_url, '');
    if (vUrl) {
      if (vUrl.includes('youtube.com/embed/') || vUrl.includes('player.vimeo.com/')) {
        return `<div class="video-frame"><iframe src="${escapeHtml(vUrl)}" allowfullscreen title="${escapeHtml(lesson.title)}"></iframe></div>`;
      }
      return `<div class="video-frame"><video controls preload="metadata" src="${escapeHtml(vUrl)}"></video></div>`;
    }

    return `
      <div class="video-frame">
        <div class="interactive-lesson-stage">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;">
            <span class="font-mono" style="font-size:0.82rem;color:#99F6E4;">${escapeHtml(course.category)} &middot; ${escapeHtml(formatDuration(lesson.duration_minutes))}</span>
            <span class="font-mono" style="font-size:0.82rem;color:#CBD5E1;">Guided Lesson</span>
          </div>
          <div>
            <h2 style="color:#FFFFFF;font-size:clamp(1.35rem, 2.5vw, 1.9rem);max-width:34ch;">${escapeHtml(lesson.title)}</h2>
            ${lesson.description ? `<p style="color:#CBD5E1;margin-top:10px;max-width:60ch;">${escapeHtml(lesson.description)}</p>` : ''}
          </div>
          <div style="font-size:0.86rem;color:#94A3B8;">
            Review the structured lesson notes and code walkthrough below, then mark this lesson complete to advance your progress.
          </div>
        </div>
      </div>
    `;
  }

  function renderWorkspace() {
    const idx = flatLessons.findIndex((l) => l.id === currentLesson.id);
    const prevLesson = idx > 0 ? flatLessons[idx - 1] : null;
    const nextLesson = idx >= 0 && idx < flatLessons.length - 1 ? flatLessons[idx + 1] : null;
    const completedCount = flatLessons.filter((l) => l.is_completed).length;
    const pct = flatLessons.length > 0 ? Math.round((completedCount / flatLessons.length) * 1000) / 10 : 0;

    const resourceSafe = safeUrl(currentLesson.resource_url, '');

    mount.innerHTML = `
      <div class="learning-workspace">
        <section class="lesson-stage">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;margin-bottom:18px;">
            <div>
              <a href="/learner-dashboard.html" style="font-size:0.85rem;color:var(--accent);font-weight:600;">&larr; Back to Dashboard</a>
              <h1 style="font-size:1.45rem;margin-top:4px;">${escapeHtml(course.title)}</h1>
            </div>
            <div style="display:flex;gap:10px;align-items:center;">
              <button type="button" id="toggle-complete-btn" class="btn ${currentLesson.is_completed ? 'btn-secondary' : 'btn-primary'}">
                ${currentLesson.is_completed ? 'Completed (Undo)' : 'Mark Lesson Complete'}
              </button>
            </div>
          </div>

          ${renderVideoOrStage(currentLesson)}

          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;">
            <div>
              <h2 style="font-size:1.3rem;">${escapeHtml(currentLesson.title)}</h2>
              ${currentLesson.description ? `<p style="color:var(--ink-secondary);margin-top:4px;">${escapeHtml(currentLesson.description)}</p>` : ''}
            </div>
            <div style="display:flex;gap:8px;">
              <button type="button" id="prev-lesson-btn" class="btn btn-secondary btn-sm" ${prevLesson ? '' : 'disabled'}>Previous</button>
              <button type="button" id="next-lesson-btn" class="btn btn-secondary btn-sm" ${nextLesson ? '' : 'disabled'}>Next Lesson</button>
            </div>
          </div>

          <div class="notes-panel">
            <h3 style="font-size:1.05rem;margin-bottom:12px;">Lesson Notes &amp; Code Reference</h3>
            ${renderMarkdownNotes(currentLesson.notes)}
            ${
              resourceSafe
                ? `<div style="margin-top:20px;padding-top:16px;border-top:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;gap:12px;">
                    <div>
                      <strong style="font-size:0.9rem;">Downloadable Resource</strong>
                      <div style="font-size:0.82rem;color:var(--ink-muted);">${escapeHtml(currentLesson.resource_name || 'Starter Materials')}</div>
                    </div>
                    <a href="${escapeHtml(resourceSafe)}" download class="btn btn-secondary btn-sm">Download</a>
                  </div>`
                : ''
            }
          </div>

          <div class="notes-panel">
            <h3 style="font-size:1.05rem;margin-bottom:8px;">Rate &amp; Review This Course</h3>
            <div id="learning-review-alert" hidden></div>
            <form id="learning-review-form" style="display:grid;gap:12px;margin-top:10px;">
              <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center;">
                <label class="field-label" for="learning-rating">Rating</label>
                <select id="learning-rating" class="select" style="width:160px;">
                  <option value="5">5 - Excellent</option>
                  <option value="4">4 - Very Good</option>
                  <option value="3">3 - Solid</option>
                  <option value="2">2 - Fair</option>
                  <option value="1">1 - Needs Work</option>
                </select>
              </div>
              <textarea id="learning-comment" class="textarea" required minlength="5" placeholder="Share your review with future learners..."></textarea>
              <div>
                <button type="submit" class="btn btn-secondary btn-sm">Submit Review</button>
              </div>
            </form>
          </div>
        </section>

        <aside class="syllabus-rail" aria-label="Course Curriculum">
          <div style="margin-bottom:16px;">
            <div style="display:flex;justify-content:space-between;font-size:0.84rem;margin-bottom:6px;">
              <strong>Course Progress</strong>
              <span class="tabular-nums" id="rail-progress-text">${completedCount}/${flatLessons.length} (${pct}%)</span>
            </div>
            <div class="progress-track"><div class="progress-fill" id="rail-progress-bar" style="width:${pct}%;"></div></div>
          </div>

          ${(course.modules || [])
            .map(
              (mod, mIdx) => `
            <div style="margin-bottom:18px;">
              <div style="font-size:0.85rem;font-weight:700;color:var(--ink);margin-bottom:8px;">
                ${mIdx + 1}. ${escapeHtml(mod.title)}
              </div>
              <div style="display:grid;gap:4px;">
                ${(mod.lessons || [])
                  .map((les) => {
                    const isActive = les.id === currentLesson.id;
                    const done = flatLessons.find((f) => f.id === les.id)?.is_completed;
                    return `
                      <button type="button" class="rail-lesson-btn ${isActive ? 'active' : ''}" data-select-lesson="${les.id}">
                        <span>${escapeHtml(les.title)}</span>
                        <span class="font-mono" style="font-size:0.76rem;flex-shrink:0;color:${done ? 'var(--success)' : 'var(--ink-muted)'};">
                          ${done ? 'Done' : formatDuration(les.duration_minutes)}
                        </span>
                      </button>
                    `;
                  })
                  .join('')}
              </div>
            </div>
          `
            )
            .join('')}
        </aside>
      </div>
    `;

    mount.querySelectorAll('[data-select-lesson]').forEach((btn) => {
      btn.addEventListener('click', () => {
        selectLesson(Number(btn.getAttribute('data-select-lesson')));
      });
    });

    document.getElementById('prev-lesson-btn')?.addEventListener('click', () => {
      if (prevLesson) selectLesson(prevLesson.id);
    });
    document.getElementById('next-lesson-btn')?.addEventListener('click', () => {
      if (nextLesson) selectLesson(nextLesson.id);
    });

    document.getElementById('toggle-complete-btn')?.addEventListener('click', async (e) => {
      const btn = e.currentTarget;
      btn.disabled = true;
      const nextState = !currentLesson.is_completed;
      try {
        const res = await apiRequest(`/api/lessons/${currentLesson.id}/complete`, {
          method: 'POST',
          body: { completed: nextState },
        });
        currentLesson.is_completed = res.is_completed;
        const flatItem = flatLessons.find((f) => f.id === currentLesson.id);
        if (flatItem) flatItem.is_completed = res.is_completed;
        showToast(res.is_completed ? 'Lesson marked complete.' : 'Lesson marked incomplete.', 'success');
        renderWorkspace();
      } catch (err) {
        showToast(err.message, 'error');
        btn.disabled = false;
      }
    });

    document.getElementById('learning-review-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      showAlert('learning-review-alert', '');
      const rating = Number(document.getElementById('learning-rating').value);
      const comment = document.getElementById('learning-comment').value.trim();
      try {
        const res = await apiRequest(`/api/courses/${course.id}/reviews`, {
          method: 'POST',
          body: { rating, comment },
        });
        showAlert('learning-review-alert', res.message || 'Review submitted.', 'success');
      } catch (err) {
        showAlert('learning-review-alert', err.message, 'error');
      }
    });
  }

  await loadCourseAndLesson();
}
