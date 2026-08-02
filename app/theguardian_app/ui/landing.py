"""The marketing-style landing page (the home page, `/`). Deliberately distinct
from the rest of the dashboard's light, data-dense pages — this is the front
door, so it gets the flashier treatment. The animated background is a plain
<canvas> + vanilla JS sine-wave animation, hand-written below — no external
animation library, no paid service, nothing that needs a network request to
render. The canvas sits in its own full-bleed wrapper behind the hero text so
it spans the entire screen width, not just the width of the text column.

The "How it works" section exists specifically for a reader with zero security
or CS background — someone who has never heard "prompt injection" and just
wants to know what this thing does for them and why they'd want it. The
feature cards below it map 1:1 onto real functionality: the policy engine,
the scanner, the audit log, and the policy editor.
"""

from __future__ import annotations

REPO_URL = "https://github.com/divtandon/The-Guardian"

HERO_HTML = f"""
<div class="guardian-landing">
<style>
.guardian-landing {{
    min-height: 100vh;
    width: 100%;
    display: flex;
    flex-direction: column;
    background: #0a0a0a;
    color: #ffffff;
    font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
}}
.guardian-landing a {{ text-decoration: none; color: inherit; }}
.gl-nav {{
    position: sticky;
    top: 0;
    z-index: 10;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 16px 32px;
    background: rgba(10, 10, 10, 0.85);
    backdrop-filter: blur(8px);
    border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}}
.gl-logo {{ display: flex; align-items: center; gap: 8px; font-weight: 700; letter-spacing: 0.04em; }}
.gl-logo svg {{ color: #eb6834; width: 22px; height: 22px; }}
.gl-links {{ display: flex; align-items: center; gap: 28px; font-size: 14px; color: #c3c2b7; }}
.gl-links a:hover {{ color: #ffffff; }}
.gl-cta {{
    border: 1px solid rgba(255, 255, 255, 0.25);
    padding: 8px 16px;
    border-radius: 6px;
    font-size: 14px;
    white-space: nowrap;
}}
.gl-cta:hover {{ border-color: #eb6834; color: #eb6834; }}

/* the canvas lives in this full-width wrapper, behind the (narrower, centered)
   text column, so the animation spans the whole screen instead of just the
   text's max-width */
.gl-hero-wrap {{
    position: relative;
    flex: 1;
    display: flex;
    align-items: center;
    width: 100%;
    overflow: hidden;
}}
.gl-hero-wrap canvas {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    opacity: 0.9;
    pointer-events: none;
}}
.gl-hero {{
    position: relative;
    z-index: 1;
    width: 100%;
    max-width: 1100px;
    margin: 0 auto;
    padding: 64px 32px;
    box-sizing: border-box;
}}
.gl-hero-content {{ max-width: 620px; }}
.gl-eyebrow {{
    color: #eb6834;
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    margin-bottom: 16px;
}}
.gl-headline {{ font-size: 44px; font-weight: 800; line-height: 1.15; margin-bottom: 20px; }}
.gl-headline .accent {{ color: #eb6834; }}
.gl-sub {{ font-size: 17px; color: #c3c2b7; line-height: 1.6; margin-bottom: 32px; max-width: 560px; }}
.gl-actions {{ display: flex; gap: 12px; }}
.gl-btn-primary {{
    background: #eb6834;
    color: #0a0a0a;
    font-weight: 600;
    padding: 12px 22px;
    border-radius: 6px;
    font-size: 15px;
}}
.gl-btn-primary:hover {{ background: #f5804f; }}
.gl-btn-secondary {{
    border: 1px solid rgba(255, 255, 255, 0.25);
    color: #ffffff;
    font-weight: 600;
    padding: 12px 22px;
    border-radius: 6px;
    font-size: 15px;
}}
.gl-btn-secondary:hover {{ border-color: #ffffff; }}

/* "How it works" — written for someone who has never heard "prompt injection" */
.gl-explain {{
    background: #0d0d0d;
    border-top: 1px solid rgba(255, 255, 255, 0.08);
    padding: 72px 32px;
}}
.gl-explain-inner {{ max-width: 1100px; margin: 0 auto; }}
.gl-explain h2 {{ font-size: 28px; font-weight: 800; margin: 0 0 12px; }}
.gl-explain > .gl-explain-inner > p {{
    color: #c3c2b7;
    font-size: 16px;
    line-height: 1.6;
    max-width: 720px;
    margin: 0 0 40px;
}}
.gl-steps {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 24px; }}
.gl-step {{
    background: #151513;
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 10px;
    padding: 24px;
}}
.gl-step-num {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 28px;
    height: 28px;
    border-radius: 50%;
    background: #eb6834;
    color: #0a0a0a;
    font-weight: 800;
    font-size: 14px;
    margin-bottom: 14px;
}}
.gl-step h3 {{ font-size: 16px; font-weight: 700; margin: 0 0 8px; }}
.gl-step p {{ font-size: 14px; color: #898781; line-height: 1.6; margin: 0; }}

.gl-features {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 1px;
    background: rgba(255, 255, 255, 0.08);
    border-top: 1px solid rgba(255, 255, 255, 0.08);
}}
.gl-feature {{ background: #0a0a0a; padding: 28px 24px; }}
.gl-feature svg {{ color: #eb6834; width: 22px; height: 22px; margin-bottom: 14px; }}
.gl-feature h3 {{ font-size: 15px; font-weight: 700; margin: 0 0 8px; }}
.gl-feature p {{ font-size: 13px; color: #898781; line-height: 1.5; margin: 0; }}
@media (max-width: 900px) {{
    .gl-features {{ grid-template-columns: repeat(2, 1fr); }}
    .gl-steps {{ grid-template-columns: 1fr; }}
    .gl-headline {{ font-size: 32px; }}
}}
@media (max-width: 600px) {{
    .gl-links {{ display: none; }}
    .gl-features {{ grid-template-columns: 1fr; }}
}}
</style>

<nav class="gl-nav">
  <div class="gl-logo">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <path d="M12 2l8 4v6c0 5-3.5 8.5-8 10-4.5-1.5-8-5-8-10V6l8-4z"/>
    </svg>
    THE GUARDIAN
  </div>
  <div class="gl-links">
    <a href="#top">Overview</a>
    <a href="#how-it-works">How it works</a>
    <a href="#features">Features</a>
    <a href="/activity">Dashboard</a>
    <a href="{REPO_URL}#readme" target="_blank" rel="noopener">Docs</a>
  </div>
  <a class="gl-cta" href="{REPO_URL}" target="_blank" rel="noopener">View on GitHub</a>
</nav>

<div class="gl-hero-wrap" id="top">
  <canvas id="guardian-hero-canvas"></canvas>
  <section class="gl-hero">
    <div class="gl-hero-content">
      <div class="gl-eyebrow">MCP Security Gateway</div>
      <h1 class="gl-headline">Bridge the power of AI with the&nbsp;<span class="accent">safety</span> of control.</h1>
      <p class="gl-sub">
        The Guardian sits between your agent and the tools it uses, enforcing
        policy, detecting hidden instructions, and giving you a full record of
        every call, before any of it reaches the agent.
      </p>
      <div class="gl-actions">
        <a class="gl-btn-primary" href="/activity">Explore Dashboard</a>
        <a class="gl-btn-secondary" href="{REPO_URL}#readme" target="_blank" rel="noopener">Read the Docs</a>
      </div>
    </div>
  </section>
</div>

<section class="gl-explain" id="how-it-works">
  <div class="gl-explain-inner">
    <h2>New here? Here's what this actually does.</h2>
    <p>
      AI assistants are increasingly given real access to your files, your inbox, your
      company's internal tools. That's powerful, but it also means a single hidden
      instruction inside a document or webpage could trick the assistant into leaking data
      or taking an action nobody approved. That's called a <strong>prompt injection
      attack</strong>. The Guardian sits in between and stops it, in three steps:
    </p>
    <div class="gl-steps">
      <div class="gl-step">
        <div class="gl-step-num">1</div>
        <h3>The agent asks</h3>
        <p>Your AI assistant tries to use a tool: read a file, browse the web, call an internal API.</p>
      </div>
      <div class="gl-step">
        <div class="gl-step-num">2</div>
        <h3>The Guardian checks</h3>
        <p>The request is checked against a permission list, and the response is scanned for hidden instructions before any of it reaches the agent.</p>
      </div>
      <div class="gl-step">
        <div class="gl-step-num">3</div>
        <h3>You stay in control</h3>
        <p>Nothing unapproved gets through. Every decision is written to a log, so you always know what happened and why.</p>
      </div>
    </div>
  </div>
</section>

<section class="gl-features" id="features">
  <div class="gl-feature">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <path d="M12 2l8 4v6c0 5-3.5 8.5-8 10-4.5-1.5-8-5-8-10V6l8-4z"/>
    </svg>
    <h3>Deny-by-Default</h3>
    <p>Block by default. Allow intentionally.</p>
  </div>
  <div class="gl-feature">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <path d="M12 3l10 18H2L12 3z"/><line x1="12" y1="9" x2="12" y2="14"/><circle cx="12" cy="17" r="0.6" fill="currentColor" stroke="none"/>
    </svg>
    <h3>Injection Detection</h3>
    <p>Stop hidden instructions before they spread.</p>
  </div>
  <div class="gl-feature">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
      <line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/>
      <circle cx="4" cy="6" r="1" fill="currentColor" stroke="none"/><circle cx="4" cy="12" r="1" fill="currentColor" stroke="none"/><circle cx="4" cy="18" r="1" fill="currentColor" stroke="none"/>
    </svg>
    <h3>Everything Logged</h3>
    <p>Complete audit trail for every action.</p>
  </div>
  <div class="gl-feature">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <circle cx="7" cy="15" r="4"/><path d="M9.5 12.5L20 2M20 2v4h-4M20 2l-3 3"/>
    </svg>
    <h3>Policy, Your Way</h3>
    <p>Adapt and enforce policy in real time.</p>
  </div>
</section>
</div>
"""

HERO_SCRIPT = """
<script>
(function() {
  // NiceGUI mounts page content reactively over a websocket after the initial
  // page load, so the canvas may not exist in the DOM yet when this <script>
  // (injected via ui.add_body_html) first runs — getElementById would return
  // null and the whole animation would silently no-op. Poll for it instead of
  // assuming it's already there.
  function whenCanvasReady(callback, attemptsLeft) {
    const canvas = document.getElementById('guardian-hero-canvas');
    if (canvas) { callback(canvas); return; }
    if (attemptsLeft <= 0) return;
    setTimeout(() => whenCanvasReady(callback, attemptsLeft - 1), 100);
  }

  whenCanvasReady(initHero, 50);  // ~5s of polling before giving up

  function initHero(canvas) {
  if (canvas.dataset.glInit) return;
  canvas.dataset.glInit = '1';
  const ctx = canvas.getContext('2d');
  const dpr = window.devicePixelRatio || 1;
  let width = 0, height = 0;

  function resize() {
    const rect = canvas.parentElement.getBoundingClientRect();
    width = canvas.width = Math.max(1, rect.width) * dpr;
    height = canvas.height = Math.max(1, rect.height) * dpr;
  }
  // ResizeObserver fires once immediately on observe() with the real box size,
  // which is what a synchronous getBoundingClientRect() call right after mount
  // could not guarantee — this is what actually fixes the 300x150 fallback size.
  new ResizeObserver(resize).observe(canvas.parentElement);

  // more threads than a typical hero animation, spread across the full width
  // of the screen now that the canvas isn't confined to the text column
  const colors = ['#1baf7a', '#2a78d6', '#eb6834', '#1baf7a', '#2a78d6', '#eb6834'];
  const threads = Array.from({length: 9}, (_, i) => ({
    amplitude: (18 + Math.random() * 34) * dpr,
    frequency: 0.0009 + Math.random() * 0.0013,
    phase: Math.random() * Math.PI * 2,
    speed: 0.006 + Math.random() * 0.012,
    yOffset: 0.12 + (i / 8) * 0.76,
    color: colors[i % colors.length],
    lineWidth: (1.1 + Math.random() * 1.4) * dpr,
  }));

  // particles riding each thread, evenly spaced along it, drifting forward over
  // time and twinkling - this is what gives the starfield/particle-stream look
  // rather than just plain smooth lines
  const PARTICLES_PER_THREAD = 14;
  threads.forEach((th) => {
    th.particles = Array.from({length: PARTICLES_PER_THREAD}, (_, i) => ({
      offset: i / PARTICLES_PER_THREAD,
      twinklePhase: Math.random() * Math.PI * 2,
      twinkleSpeed: 0.03 + Math.random() * 0.04,
      baseRadius: (1.2 + Math.random() * 1.6) * dpr,
    }));
  });

  function waveY(th, x) {
    return height * th.yOffset + Math.sin(x * th.frequency + th.phase + t * th.speed) * th.amplitude;
  }

  let t = 0;
  function drawFrame() {
    ctx.clearRect(0, 0, width, height);
    threads.forEach((th) => {
      ctx.beginPath();
      ctx.shadowBlur = 12 * dpr;
      ctx.shadowColor = th.color;
      ctx.strokeStyle = th.color;
      ctx.globalAlpha = 0.45;
      ctx.lineWidth = th.lineWidth;
      for (let x = 0; x <= width; x += 6 * dpr) {
        const y = waveY(th, x);
        if (x === 0) { ctx.moveTo(x, y); } else { ctx.lineTo(x, y); }
      }
      ctx.stroke();

      th.particles.forEach((p) => {
        // drift the particle's position along the thread over time, wrapping
        // around so the stream looks continuous rather than resetting visibly
        const drift = (t * th.speed * 40) / width;
        const x = ((p.offset + drift) % 1) * width;
        const y = waveY(th, x);
        const twinkle = 0.5 + 0.5 * Math.sin(t * p.twinkleSpeed + p.twinklePhase);
        ctx.beginPath();
        ctx.shadowBlur = 8 * dpr;
        ctx.shadowColor = th.color;
        ctx.fillStyle = th.color;
        ctx.globalAlpha = 0.35 + 0.5 * twinkle;
        ctx.arc(x, y, p.baseRadius * (0.6 + 0.6 * twinkle), 0, Math.PI * 2);
        ctx.fill();
      });
    });
    ctx.globalAlpha = 1;
  }

  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (reduceMotion) {
    requestAnimationFrame(drawFrame);  // wait one frame so ResizeObserver has fired
  } else {
    (function animate() {
      drawFrame();
      t += 1;
      requestAnimationFrame(animate);
    })();
  }
  }  // end initHero
})();
</script>
"""
