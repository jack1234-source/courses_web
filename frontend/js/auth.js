import { apiRequest, clearSession, getCurrentUser, refreshAccessToken, setSession } from './api.js';
import { escapeHtml, showAlert, showToast } from './ui.js';

export async function initSession() {
  if (getCurrentUser()) return getCurrentUser();
  const data = await refreshAccessToken();
  return data ? data.user : null;
}

export function getDashboardUrl(user) {
  if (!user) return '/login.html';
  return user.role === 'instructor' ? '/instructor-dashboard.html' : '/learner-dashboard.html';
}

export function renderNavigation(activeKey = '') {
  const headerMount = document.getElementById('site-header');
  if (!headerMount) return;

  const user = getCurrentUser();
  const dashboardHref = getDashboardUrl(user);

  const navItems = [
    { key: 'home', label: 'Home', href: '/index.html' },
    { key: 'courses', label: 'Courses', href: '/courses.html' },
    ...(user
      ? [
          {
            key: 'dashboard',
            label: user.role === 'instructor' ? 'Instructor Studio' : 'My Learning',
            href: dashboardHref,
          },
          { key: 'profile', label: 'Profile', href: '/profile.html' },
        ]
      : [
          { key: 'login', label: 'Sign In', href: '/login.html' },
          { key: 'register', label: 'Register', href: '/register.html' },
        ]),
  ];

  const linksMarkup = navItems
    .map(
      (item) =>
        `<a href="${item.href}" class="nav-link ${activeKey === item.key ? 'active' : ''}">${escapeHtml(item.label)}</a>`
    )
    .join('');

  const primaryActionMarkup = user
    ? `<button type="button" id="nav-logout-btn" class="btn btn-secondary btn-sm desktop-only">Sign Out</button>`
    : `<a href="/courses.html" class="btn btn-primary btn-sm desktop-only">Browse Courses</a>`;

  const mobileItems = [
    ...navItems.map(
      (item) => `<a href="${item.href}" class="nav-link ${activeKey === item.key ? 'active' : ''}">${escapeHtml(item.label)}</a>`
    ),
    user
      ? `<button type="button" id="mobile-logout-btn" class="btn btn-secondary btn-sm">Sign Out</button>`
      : `<a href="/courses.html" class="btn btn-primary btn-sm">Browse Courses</a>`,
  ].join('');

  headerMount.className = 'site-header';
  headerMount.innerHTML = `
    <div class="container header-inner">
      <a href="/index.html" class="brand-wordmark">CodeCraft Academy</a>
      <nav class="nav-links" aria-label="Primary Navigation">
        ${linksMarkup}
      </nav>
      <div class="header-actions">
        ${primaryActionMarkup}
        <button type="button" id="mobile-menu-toggle" class="mobile-menu-btn" aria-label="Toggle navigation menu" aria-expanded="false">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
            <line x1="3" y1="6" x2="21" y2="6"></line>
            <line x1="3" y1="12" x2="21" y2="12"></line>
            <line x1="3" y1="18" x2="21" y2="18"></line>
          </svg>
        </button>
      </div>
    </div>
    <div id="mobile-drawer" class="mobile-drawer">
      ${mobileItems}
    </div>
  `;

  const toggleBtn = document.getElementById('mobile-menu-toggle');
  const drawer = document.getElementById('mobile-drawer');
  if (toggleBtn && drawer) {
    toggleBtn.addEventListener('click', () => {
      const open = drawer.classList.toggle('open');
      toggleBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
  }

  const handleLogout = async () => {
    try {
      await apiRequest('/api/auth/logout', { method: 'POST', body: {} });
    } catch {
      // ignore network error on logout
    }
    clearSession();
    window.location.href = '/login.html';
  };

  document.getElementById('nav-logout-btn')?.addEventListener('click', handleLogout);
  document.getElementById('mobile-logout-btn')?.addEventListener('click', handleLogout);
}

export function renderFooter() {
  const footerMount = document.getElementById('site-footer');
  if (!footerMount) return;
  footerMount.className = 'site-footer';
  footerMount.innerHTML = `
    <div class="container footer-inner">
      <span>CodeCraft Academy &middot; Structured Engineering Education</span>
      <div class="footer-links">
        <a href="/courses.html">Course Catalog</a>
        <a href="/register.html">Become an Instructor</a>
        <a href="/login.html">Sign In</a>
        <a href="/docs" target="_blank" rel="noopener">API Documentation</a>
      </div>
    </div>
  `;
}

export async function requireRole(expectedRole = null) {
  const user = await initSession();
  if (!user) {
    const next = encodeURIComponent(window.location.pathname + window.location.search);
    window.location.href = `/login.html?next=${next}`;
    return null;
  }
  if (expectedRole && user.role !== expectedRole) {
    window.location.href = getDashboardUrl(user);
    return null;
  }
  return user;
}

export function initLoginPage() {
  const form = document.getElementById('login-form');
  if (!form) return;

  const params = new URLSearchParams(window.location.search);
  if (params.get('verified') === '1') {
    showAlert('auth-alert', 'Email verified successfully. Sign in to continue.', 'success');
  } else if (params.get('reset') === '1') {
    showAlert('auth-alert', 'Password updated. Sign in with your new password.', 'success');
  }

  document.querySelectorAll('[data-demo-email]').forEach((btn) => {
    btn.addEventListener('click', () => {
      document.getElementById('email').value = btn.getAttribute('data-demo-email');
      document.getElementById('password').value = btn.getAttribute('data-demo-password');
    });
  });

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    showAlert('auth-alert', '');
    const submitBtn = form.querySelector('button[type="submit"]');
    submitBtn.disabled = true;
    submitBtn.textContent = 'Signing in...';

    const email = document.getElementById('email').value.trim();
    const password = document.getElementById('password').value;

    try {
      const data = await apiRequest('/api/auth/login', {
        method: 'POST',
        body: { email, password },
        retryOn401: false,
      });
      setSession(data.access_token, data.user);
      const nextUrl = params.get('next');
      if (nextUrl && nextUrl.startsWith('/') && !nextUrl.startsWith('//')) {
        window.location.href = nextUrl;
      } else {
        window.location.href = getDashboardUrl(data.user);
      }
    } catch (err) {
      if (err.status === 403 && err.message.toLowerCase().includes('not verified')) {
        showAlert('auth-alert', `${err.message} Redirecting to OTP verification...`, 'error');
        setTimeout(() => {
          window.location.href = `/verify-email.html?email=${encodeURIComponent(email)}`;
        }, 1200);
      } else {
        showAlert('auth-alert', err.message, 'error');
      }
      submitBtn.disabled = false;
      submitBtn.textContent = 'Sign In';
    }
  });
}

export function initRegisterPage() {
  const form = document.getElementById('register-form');
  if (!form) return;

  let selectedRole = 'learner';
  const roleBtns = document.querySelectorAll('[data-role-choice]');
  roleBtns.forEach((btn) => {
    btn.addEventListener('click', () => {
      selectedRole = btn.getAttribute('data-role-choice');
      roleBtns.forEach((b) => {
        const active = b === btn;
        b.classList.toggle('selected', active);
        b.setAttribute('aria-pressed', active ? 'true' : 'false');
      });
    });
  });

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    showAlert('auth-alert', '');
    const submitBtn = form.querySelector('button[type="submit"]');
    submitBtn.disabled = true;
    submitBtn.textContent = 'Creating account...';

    const full_name = document.getElementById('full_name').value.trim();
    const email = document.getElementById('email').value.trim();
    const password = document.getElementById('password').value;

    try {
      const data = await apiRequest('/api/auth/register', {
        method: 'POST',
        body: { full_name, email, password, role: selectedRole },
        retryOn401: false,
      });
      const qs = new URLSearchParams({ email: data.email });
      if (data.dev_otp_preview) {
        qs.set('preview', data.dev_otp_preview);
      }
      window.location.href = `/verify-email.html?${qs.toString()}`;
    } catch (err) {
      showAlert('auth-alert', err.message, 'error');
      submitBtn.disabled = false;
      submitBtn.textContent = 'Create Account';
    }
  });
}

export function initVerifyEmailPage() {
  const form = document.getElementById('verify-form');
  if (!form) return;

  const params = new URLSearchParams(window.location.search);
  const emailInput = document.getElementById('email');
  if (params.get('email')) {
    emailInput.value = params.get('email');
  }
  const previewCode = params.get('preview');
  if (previewCode) {
    showAlert(
      'otp-preview-box',
      `Local email preview (SMTP not configured): Your 6-digit verification code is ${previewCode}`,
      'info'
    );
  }

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    showAlert('auth-alert', '');
    const submitBtn = form.querySelector('button[type="submit"]');
    submitBtn.disabled = true;
    submitBtn.textContent = 'Verifying...';

    const email = emailInput.value.trim();
    const otp_code = document.getElementById('otp_code').value.trim();

    try {
      await apiRequest('/api/auth/verify-email', {
        method: 'POST',
        body: { email, otp_code },
        retryOn401: false,
      });
      window.location.href = '/login.html?verified=1';
    } catch (err) {
      showAlert('auth-alert', err.message, 'error');
      submitBtn.disabled = false;
      submitBtn.textContent = 'Verify Email';
    }
  });

  const resendBtn = document.getElementById('resend-otp-btn');
  if (resendBtn) {
    resendBtn.addEventListener('click', async () => {
      const email = emailInput.value.trim();
      if (!email) {
        showAlert('auth-alert', 'Enter your registered email address first.', 'error');
        return;
      }
      resendBtn.disabled = true;
      try {
        const data = await apiRequest('/api/auth/resend-otp', {
          method: 'POST',
          body: { email },
          retryOn401: false,
        });
        showAlert('auth-alert', data.message, 'success');
        if (data.dev_otp_preview) {
          showAlert(
            'otp-preview-box',
            `Local email preview (SMTP not configured): Your new 6-digit code is ${data.dev_otp_preview}`,
            'info'
          );
        }
      } catch (err) {
        showAlert('auth-alert', err.message, 'error');
      } finally {
        setTimeout(() => {
          resendBtn.disabled = false;
        }, 5000);
      }
    });
  }
}

export function initForgotPasswordPage() {
  const requestForm = document.getElementById('forgot-request-form');
  const resetForm = document.getElementById('forgot-reset-form');
  if (!requestForm || !resetForm) return;

  requestForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    showAlert('auth-alert', '');
    const email = document.getElementById('reset-email').value.trim();
    const btn = requestForm.querySelector('button[type="submit"]');
    btn.disabled = true;
    try {
      const data = await apiRequest('/api/auth/forgot-password', {
        method: 'POST',
        body: { email },
        retryOn401: false,
      });
      showAlert('auth-alert', data.message, 'success');
      if (data.dev_otp_preview) {
        showAlert(
          'reset-preview-box',
          `Local email preview (SMTP not configured): Your reset code is ${data.dev_otp_preview}`,
          'info'
        );
      }
      document.getElementById('confirm-email').value = email;
      resetForm.hidden = false;
    } catch (err) {
      showAlert('auth-alert', err.message, 'error');
    } finally {
      btn.disabled = false;
    }
  });

  resetForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    showAlert('auth-alert', '');
    const email = document.getElementById('confirm-email').value.trim();
    const otp_code = document.getElementById('reset-otp').value.trim();
    const new_password = document.getElementById('new-password').value;
    const btn = resetForm.querySelector('button[type="submit"]');
    btn.disabled = true;
    try {
      await apiRequest('/api/auth/reset-password', {
        method: 'POST',
        body: { email, otp_code, new_password },
        retryOn401: false,
      });
      window.location.href = '/login.html?reset=1';
    } catch (err) {
      showAlert('auth-alert', err.message, 'error');
      btn.disabled = false;
    }
  });
}

export async function initProfilePage() {
  const user = await requireRole();
  if (!user) return;
  renderNavigation('profile');
  renderFooter();

  const sidebarMount = document.getElementById('profile-sidebar-links');
  if (sidebarMount) {
    if (user.role === 'instructor') {
      sidebarMount.innerHTML = `
        <a href="/instructor-dashboard.html" class="sidebar-link">Overview</a>
        <a href="/create-course.html" class="sidebar-link">Create Course</a>
        <a href="/instructor-revenue.html" class="sidebar-link">Revenue &amp; Sales</a>
        <a href="/profile.html" class="sidebar-link active">Profile Settings</a>
      `;
    } else {
      sidebarMount.innerHTML = `
        <a href="/learner-dashboard.html" class="sidebar-link">Dashboard</a>
        <a href="/my-courses.html" class="sidebar-link">My Courses</a>
        <a href="/payment-history.html" class="sidebar-link">Payment History</a>
        <a href="/profile.html" class="sidebar-link active">Profile Settings</a>
      `;
    }
  }

  try {
    const profile = await apiRequest('/api/users/me');
    document.getElementById('profile-full-name').value = profile.full_name || '';
    document.getElementById('profile-email').value = profile.email || '';
    document.getElementById('profile-role').value = profile.role === 'instructor' ? 'Instructor' : 'Learner';
    document.getElementById('profile-headline').value = profile.headline || '';
    document.getElementById('profile-expertise').value = profile.expertise || '';
    document.getElementById('profile-bio').value = profile.bio || '';
  } catch (err) {
    showAlert('profile-alert', err.message, 'error');
  }

  document.getElementById('profile-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    showAlert('profile-alert', '');
    try {
      const updated = await apiRequest('/api/users/me', {
        method: 'PUT',
        body: {
          full_name: document.getElementById('profile-full-name').value.trim(),
          headline: document.getElementById('profile-headline').value.trim() || null,
          expertise: document.getElementById('profile-expertise').value.trim() || null,
          bio: document.getElementById('profile-bio').value.trim() || null,
        },
      });
      setSession(null, updated);
      await refreshAccessToken();
      showToast('Profile saved successfully.', 'success');
    } catch (err) {
      showAlert('profile-alert', err.message, 'error');
    }
  });

  document.getElementById('password-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    showAlert('password-alert', '');
    const current_password = document.getElementById('current-password').value;
    const new_password = document.getElementById('new-password').value;
    try {
      await apiRequest('/api/users/me/change-password', {
        method: 'POST',
        body: { current_password, new_password },
      });
      document.getElementById('password-form').reset();
      showAlert('password-alert', 'Password updated successfully.', 'success');
    } catch (err) {
      showAlert('password-alert', err.message, 'error');
    }
  });
}
