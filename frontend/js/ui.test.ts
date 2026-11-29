import test from 'node:test';
import assert from 'node:assert/strict';
import { escapeHtml, safeUrl, formatCurrency, formatPrice, formatDuration } from './ui.js';

test('escapeHtml neutralizes script and quote injection', () => {
  const dirty = `<script>alert("xss")</script>'&`;
  const clean = escapeHtml(dirty);
  assert.equal(clean, '&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;&#39;&amp;');
});

test('safeUrl blocks javascript and data URLs while allowing https and local paths', () => {
  assert.equal(safeUrl('javascript:alert(1)', ''), '');
  assert.equal(safeUrl('data:text/html,<script>1</script>', ''), '');
  assert.equal(safeUrl('https://example.com/video.mp4', ''), 'https://example.com/video.mp4');
  assert.equal(safeUrl('/uploads/videos/sample.mp4', ''), '/uploads/videos/sample.mp4');
});

test('formatPrice and formatCurrency format free and INR amounts consistently', () => {
  assert.equal(formatPrice(0), 'Free');
  assert.match(formatPrice(1499), /1,499/);
  assert.match(formatCurrency(0), /0/);
  assert.doesNotMatch(formatCurrency(0), /Free/);
  assert.match(formatCurrency(1499), /1,499/);
});

test('formatDuration converts minutes into human-readable hours and minutes', () => {
  assert.equal(formatDuration(45), '45m');
  assert.equal(formatDuration(60), '1h');
  assert.equal(formatDuration(95), '1h 35m');
});
