import { apiRequest } from './api.js';
import { escapeHtml, formatPrice, showToast } from './ui.js';

function loadRazorpayCheckoutScript() {
  return new Promise((resolve, reject) => {
    if (window.Razorpay) {
      resolve(true);
      return;
    }
    const script = document.createElement('script');
    script.src = 'https://checkout.razorpay.com/v1/checkout.js';
    script.onload = () => resolve(true);
    script.onerror = () => reject(new Error('Could not load Razorpay Checkout script.'));
    document.head.appendChild(script);
  });
}

function openSandboxCheckoutModal(order, onComplete) {
  let dialog = document.getElementById('razorpay-sandbox-dialog');
  if (!dialog) {
    dialog = document.createElement('dialog');
    dialog.id = 'razorpay-sandbox-dialog';
    dialog.className = 'app-dialog';
    document.body.appendChild(dialog);
  }

  dialog.innerHTML = `
    <div class="dialog-head">
      <div>
        <h2 style="font-size:1.12rem;">Razorpay Test Checkout</h2>
        <p style="font-size:0.82rem;color:var(--ink-muted);margin-top:2px;">
          Order <span class="font-mono">${escapeHtml(order.order_id)}</span>
        </p>
      </div>
      <span class="status-label status-warning">Test Mode</span>
    </div>
    <div class="dialog-body">
      <div style="padding:14px 16px;background:var(--surface-subtle);border-radius:var(--radius-sm);margin-bottom:16px;">
        <div style="font-size:0.84rem;color:var(--ink-muted);">Course Purchase</div>
        <div style="font-weight:700;font-size:1rem;margin-top:2px;">${escapeHtml(order.course_title)}</div>
        <div style="font-size:1.25rem;font-weight:800;margin-top:8px;" class="tabular-nums">${escapeHtml(formatPrice(order.amount))}</div>
      </div>
      <p style="font-size:0.88rem;color:var(--ink-secondary);margin-bottom:14px;">
        Choose an outcome to verify backend HMAC signature verification, failed payment handling, or cancellation:
      </p>
      <div id="sandbox-checkout-error" class="alert alert-error" hidden></div>
    </div>
    <div class="dialog-foot" style="flex-wrap:wrap;justify-content:space-between;">
      <button type="button" class="btn btn-secondary" id="sb-cancel-btn">Cancel Payment</button>
      <div style="display:flex;gap:10px;flex-wrap:wrap;">
        <button type="button" class="btn btn-danger" id="sb-fail-btn">Simulate Failure</button>
        <button type="button" class="btn btn-primary" id="sb-pay-btn">Complete Test Payment</button>
      </div>
    </div>
  `;

  const setBusy = (busy) => {
    dialog.querySelectorAll('button').forEach((b) => {
      b.disabled = busy;
    });
  };

  dialog.querySelector('#sb-pay-btn').addEventListener('click', async () => {
    setBusy(true);
    try {
      const creds = await apiRequest('/api/payments/test-complete', {
        method: 'POST',
        body: { razorpay_order_id: order.order_id },
      });
      const verified = await apiRequest('/api/payments/verify', {
        method: 'POST',
        body: creds,
      });
      dialog.close();
      onComplete({ success: true, verified });
    } catch (err) {
      const errBox = dialog.querySelector('#sandbox-checkout-error');
      errBox.textContent = err.message;
      errBox.hidden = false;
      setBusy(false);
    }
  });

  dialog.querySelector('#sb-fail-btn').addEventListener('click', async () => {
    setBusy(true);
    try {
      await apiRequest('/api/payments/test-fail', {
        method: 'POST',
        body: { razorpay_order_id: order.order_id, reason: 'Simulated gateway payment failure' },
      });
      dialog.close();
      onComplete({ success: false, status: 'failed', message: 'Payment failed at gateway. No enrollment created.' });
    } catch (err) {
      dialog.close();
      onComplete({ success: false, status: 'failed', message: err.message });
    }
  });

  dialog.querySelector('#sb-cancel-btn').addEventListener('click', async () => {
    setBusy(true);
    try {
      await apiRequest('/api/payments/test-fail', {
        method: 'POST',
        body: { razorpay_order_id: order.order_id, reason: 'Cancelled by learner during checkout' },
      });
    } catch {
      // ignore
    }
    dialog.close();
    onComplete({ success: false, status: 'cancelled', message: 'Checkout cancelled.' });
  });

  dialog.showModal();
}

export async function startCourseCheckout(courseId, onSuccess, onFailure) {
  try {
    const order = await apiRequest('/api/payments/create-order', {
      method: 'POST',
      body: { course_id: Number(courseId) },
    });

    if (order.mode === 'sandbox_test') {
      openSandboxCheckoutModal(order, (result) => {
        if (result.success) {
          showToast('Payment verified and enrollment confirmed.', 'success');
          onSuccess?.(result.verified);
        } else {
          showToast(result.message, 'error');
          onFailure?.(result);
        }
      });
      return;
    }

    await loadRazorpayCheckoutScript();
    const rzp = new window.Razorpay({
      key: order.key_id,
      amount: order.amount_paise,
      currency: order.currency,
      name: 'CodeCraft Academy',
      description: order.course_title,
      order_id: order.order_id,
      prefill: order.prefill,
      theme: { color: '#0F766E' },
      handler: async (response) => {
        try {
          const verified = await apiRequest('/api/payments/verify', {
            method: 'POST',
            body: {
              razorpay_order_id: response.razorpay_order_id,
              razorpay_payment_id: response.razorpay_payment_id,
              razorpay_signature: response.razorpay_signature,
            },
          });
          showToast('Payment verified and enrollment confirmed.', 'success');
          onSuccess?.(verified);
        } catch (err) {
          showToast(err.message, 'error');
          onFailure?.({ success: false, message: err.message });
        }
      },
      modal: {
        ondismiss: async () => {
          await apiRequest('/api/payments/test-fail', {
            method: 'POST',
            body: { razorpay_order_id: order.order_id, reason: 'Cancelled by learner' },
          }).catch(() => {});
          onFailure?.({ success: false, status: 'cancelled', message: 'Checkout cancelled.' });
        },
      },
    });
    rzp.open();
  } catch (err) {
    showToast(err.message, 'error');
    onFailure?.({ success: false, message: err.message });
  }
}
