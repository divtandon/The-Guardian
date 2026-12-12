// The landing page's 3D scene, in plain WebGL with no library.
//
// It shows what the product does. Threads of tool replies (green and blue) stream toward the
// agent and pass through the shield. Red ones carry an attack, and break on it.

const SHIELD = "M12 2l8 4v6c0 5-3.5 8.5-8 10-4.5-1.5-8-5-8-10V6l8-4z";
const GREEN = [0.106, 0.686, 0.478];
const BLUE = [0.18, 0.5, 0.92];
const ORANGE = [0.922, 0.408, 0.204];
const RED = [1, 0.2, 0.16];
const CAMERA = 13;
const START = 18; // x where threads enter, on the right
const LENGTH = 37; // how far they travel to the left
const HITS = 4;

// where a thread is at u (0 = the tool, 1 = the agent); the same maths runs in JS for attacks
const PATH = `
  vec3 path(float u, vec4 seed, float time, vec3 shield) {
    float x = ${START.toFixed(1)} - u * ${LENGTH.toFixed(1)};
    float away = x - shield.x;
    float spread = smoothstep(0.0, 8.0, abs(away));
    float y = shield.y + seed.x * mix(0.9, 3.6, spread);
    float z = seed.y * mix(0.3, 2.4, spread) - away * 0.28;
    y += sin(x * seed.z + time * seed.w + seed.x * 9.0) * mix(0.08, 0.55, spread);
    return vec3(x, y, z);
  }`;

function path(u, seed, time, shield) {
  const x = START - u * LENGTH;
  const away = x - shield[0];
  const t = Math.min(1, Math.abs(away) / 8);
  const spread = t * t * (3 - 2 * t);
  const mix = (a, b) => a + (b - a) * spread;
  return [
    x,
    shield[1] + seed[0] * mix(0.9, 3.6) + Math.sin(x * seed[2] + time * seed[3] + seed[0] * 9) * mix(0.08, 0.55),
    seed[1] * mix(0.3, 2.4) - away * 0.28,
  ];
}

const HEAD = `
  precision highp float;
  uniform mat4 view;
  uniform float time;
  uniform float pixel;
  uniform vec3 shield;
  varying vec3 color;
  void place(vec3 point, float size) {
    gl_Position = view * vec4(point.xy, point.z - ${CAMERA.toFixed(1)}, 1.0);
    gl_PointSize = max(1.0, size * pixel / gl_Position.w);
  }`;

const FRAGMENT = `
  precision mediump float;
  varying vec3 color;
  void main() {
    float d = length(gl_PointCoord - 0.5) * 2.0;
    float light = exp(-d * d * 5.0) * (1.0 - smoothstep(0.8, 1.0, d));
    gl_FragColor = vec4(color * light, 1.0);
  }`;

const SHIELD_VERTEX = `${HEAD}
  attribute vec4 at;   // x, y, z on the shield, and how close to its rim
  attribute float seed;
  uniform vec2 tilt;
  uniform vec4 hits[${HITS}]; // where, seconds since, strength
  void main() {
    vec3 p = at.xyz;
    float ring = 0.0;
    for (int i = 0; i < ${HITS}; i++) {
      float far = distance(p.xy, hits[i].xy) - hits[i].z * 2.8;
      ring += exp(-far * far * 14.0) * exp(-hits[i].z * 1.7) * hits[i].w;
    }
    p.z += ring * 0.4;
    float sweep = p.y - (2.6 - mod(time * 0.8, 7.5));
    float glint = exp(-sweep * sweep * 9.0);
    float yaw = -0.5 + tilt.x + sin(time * 0.35) * 0.14;
    float pitch = tilt.y;
    p = vec3(p.x * cos(yaw) + p.z * sin(yaw), p.y, -p.x * sin(yaw) + p.z * cos(yaw));
    p = vec3(p.x, p.y * cos(pitch) - p.z * sin(pitch), p.y * sin(pitch) + p.z * cos(pitch));
    float twinkle = 0.75 + 0.25 * sin(time * 2.0 + seed * 40.0);
    float level = mix(0.2, 0.95, at.w) * twinkle + glint * mix(0.45, 0.6, at.w);
    color = vec3(${ORANGE.join(",")}) * level + vec3(1.0, 0.45, 0.3) * ring * 1.3;
    place(p + shield, mix(0.075, 0.1, at.w) + ring * 0.07);
  }`;

const THREAD_VERTEX = `${HEAD} ${PATH}
  attribute float along;
  attribute vec4 seed;
  attribute vec4 look; // color, and size (0 marks a dot that draws the thread itself)
  void main() {
    float u = look.w > 0.0 ? fract(along + time * 0.022) : along;
    vec3 p = path(u, seed, time, shield);
    float twinkle = look.w > 0.0 ? 0.7 + 0.5 * sin(time * 1.6 + along * 70.0) : 0.3;
    float ends = smoothstep(0.0, 0.08, u) * smoothstep(1.0, 0.85, u);
    float quiet = mix(0.4, 1.0, smoothstep(shield.x - 7.0, shield.x - 2.0, p.x)); // behind the words
    color = look.xyz * twinkle * ends * quiet;
    place(p, look.w > 0.0 ? look.w : 0.05);
  }`;

const LOOSE_VERTEX = `${HEAD}
  attribute vec4 at;
  attribute vec3 tint;
  void main() { color = tint; place(at.xyz, at.w); }`;

function compile(gl, vertex) {
  const program = gl.createProgram();
  for (const [type, source] of [
    [gl.VERTEX_SHADER, vertex],
    [gl.FRAGMENT_SHADER, FRAGMENT],
  ]) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader));
    gl.attachShader(program, shader);
  }
  gl.linkProgram(program);
  const uniforms = {};
  const count = gl.getProgramParameter(program, gl.ACTIVE_UNIFORMS);
  for (let i = 0; i < count; i++) {
    const name = gl.getActiveUniform(program, i).name;
    uniforms[name.replace("[0]", "")] = gl.getUniformLocation(program, name);
  }
  return { program, uniforms };
}

/** A list of points, stored as rows of numbers split between the named attributes. */
function cloud(gl, shader, layout, rows) {
  const stride = layout.reduce((sum, [, size]) => sum + size, 0);
  const buffer = gl.createBuffer();
  const self = { count: 0 };
  self.fill = (data) => {
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), rows ? gl.STATIC_DRAW : gl.DYNAMIC_DRAW);
    self.count = data.length / stride;
  };
  self.draw = () => {
    if (!self.count) return;
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    let offset = 0;
    for (const [name, size] of layout) {
      const slot = gl.getAttribLocation(shader.program, name);
      gl.enableVertexAttribArray(slot);
      gl.vertexAttribPointer(slot, size, gl.FLOAT, false, stride * 4, offset * 4);
      offset += size;
    }
    gl.drawArrays(gl.POINTS, 0, self.count);
  };
  if (rows) self.fill(rows);
  return self;
}

const onShield = (x, y) => [(x - 12) * 0.235, (12 - y) * 0.235];
const dome = (x, y) => 0.75 * (1 - (x * x) / 3.6 - (y * y) / 6);

function shieldPoints() {
  const rows = [];
  const outline = document.createElementNS("http://www.w3.org/2000/svg", "path");
  outline.setAttribute("d", SHIELD);
  const length = outline.getTotalLength();
  const add = (x, y, z, rim) => rows.push(x, y, z, rim, Math.random());
  for (let i = 0; i < 2600; i++) {
    const at = outline.getPointAtLength((i / 2600) * length);
    const [x, y] = onShield(at.x, at.y);
    const z = dome(x, y);
    add(x, y, z, 1);
    if (i % 2) add(x, y, z - Math.random() * 0.5, 0.35); // the edge has depth
    if (i % 2) add(x * 0.8, y * 0.8, dome(x * 0.8, y * 0.8), 0.5); // an inner border
  }
  // the face is a fine grid, so it reads as a surface and not as fog
  const shape = new Path2D(SHIELD);
  const probe = document.createElement("canvas").getContext("2d");
  const step = 0.3;
  for (let row = 0, y = 2; y < 22; y += step * 0.866, row++) {
    for (let x = 4 + (row % 2) * (step / 2); x < 20; x += step) {
      if (!probe.isPointInPath(shape, x, y)) continue;
      const [px, py] = onShield(x, y);
      add(px, py, dome(px, py), Math.random() < 0.06 ? 0.6 : 0.04);
    }
  }
  return rows;
}

function threadPoints(seeds) {
  const rows = [];
  seeds.forEach((seed, index) => {
    const tint = [GREEN, BLUE, ORANGE][index % 3];
    for (let i = 0; i < 1700; i++) rows.push(i / 1700, ...seed, ...tint, 0);
    for (let i = 0; i < 20; i++) rows.push((i + Math.random() * 0.5) / 20, ...seed, ...tint, 0.13 + Math.random() * 0.14);
  });
  return rows;
}

function perspective(aspect) {
  const f = 1 / Math.tan((38 * Math.PI) / 360);
  const [near, far] = [0.1, 80];
  return [f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) / (near - far), -1, 0, 0, (2 * far * near) / (near - far), 0];
}

/** Draws into the canvas and returns true, or returns false if the browser has no WebGL. */
export function startHero(canvas) {
  const gl = canvas.getContext("webgl", { antialias: false, alpha: false, powerPreference: "low-power" });
  if (!gl) return false;

  const shaders = [SHIELD_VERTEX, THREAD_VERTEX, LOOSE_VERTEX].map((vertex) => compile(gl, vertex));
  const [shieldShader, threadShader, looseShader] = shaders;
  const seeds = Array.from({ length: 12 }, (_, i) => [
    ((i + 0.5) / 12) * 2 - 1,
    Math.sin(i * 2.4),
    0.2 + Math.random() * 0.22,
    0.25 + Math.random() * 0.35,
  ]);
  const shieldCloud = cloud(gl, shieldShader, [["at", 4], ["seed", 1]], shieldPoints());
  const threads = cloud(gl, threadShader, [["along", 1], ["seed", 4], ["look", 4]], threadPoints(seeds));
  const loose = cloud(gl, looseShader, [["at", 4], ["tint", 3]]);

  let shield = [3.6, 0, 0];
  let view = perspective(1);
  let pixel = 1;
  const pointer = { x: 0, y: 0 };
  const tilt = { x: 0, y: 0 };
  let attacks = [];
  let sparks = [];
  let hits = [];
  let nextAttack = 0.6;
  let time = 4;

  new ResizeObserver(() => {
    const { width, height } = canvas.getBoundingClientRect();
    if (!width || !height) return;
    const density = Math.min(devicePixelRatio || 1, 2);
    canvas.width = width * density;
    canvas.height = height * density;
    const aspect = width / height;
    view = perspective(aspect);
    pixel = canvas.height * 1.45;
    // beside the words on a wide screen, above them on a narrow one
    shield = aspect > 1.15 ? [Math.min(4.6, aspect * 2.15), 0.1, 0] : [0.2, 4.2, -7.5];
    gl.viewport(0, 0, canvas.width, canvas.height);
    if (!running) draw();
  }).observe(canvas);

  function step(seconds) {
    time += seconds;
    tilt.x += (pointer.x * 0.35 - tilt.x) * Math.min(1, seconds * 3);
    tilt.y += (pointer.y * 0.18 - tilt.y) * Math.min(1, seconds * 3);

    nextAttack -= seconds;
    if (nextAttack <= 0) {
      nextAttack = 1.5 + Math.random() * 1.4;
      // only threads near the middle, so every attack meets the shield
      attacks.push({ u: 0.1, seed: seeds[2 + Math.floor(Math.random() * 8)] });
    }
    const wall = (START - shield[0] - 0.5) / LENGTH;
    attacks = attacks.filter((attack) => {
      attack.u += seconds * 0.16;
      if (attack.u < wall) return true;
      const [x, y, z] = path(wall, attack.seed, time, shield);
      hits = [{ x: 0.15, y: y - shield[1], age: 0 }, ...hits].slice(0, HITS);
      for (let i = 0; i < 46; i++) {
        const angle = Math.random() * Math.PI * 2;
        const push = 0.6 + Math.random() * 2.6;
        sparks.push({
          at: [x, y, z],
          go: [0.8 + Math.random() * 2.4, Math.sin(angle) * push, Math.cos(angle) * push],
          age: 0,
          life: 0.5 + Math.random() * 0.9,
        });
      }
      return false;
    });
    for (const hit of hits) hit.age += seconds;
    sparks = sparks.filter((spark) => {
      spark.age += seconds;
      for (let i = 0; i < 3; i++) spark.at[i] += spark.go[i] * seconds;
      spark.go[1] -= seconds * 1.4;
      return spark.age < spark.life;
    });
  }

  function draw() {
    const rows = [];
    for (const attack of attacks) {
      for (let i = 0; i < 34; i++) {
        const u = attack.u - i * 0.0022;
        if (u < 0) break;
        const fade = (1 - i / 34) ** 1.6;
        rows.push(...path(u, attack.seed, time, shield), i ? 0.16 * fade + 0.05 : 0.46, ...RED.map((c) => c * fade));
      }
    }
    for (const spark of sparks) {
      const left = 1 - spark.age / spark.life;
      rows.push(...spark.at, 0.05 + 0.1 * left, ...RED.map((c, i) => (c + (i ? 0.25 : 0)) * left));
    }
    loose.fill(rows);

    gl.clearColor(0.039, 0.039, 0.039, 1);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE);
    for (const [shader, points] of [
      [threadShader, threads],
      [shieldShader, shieldCloud],
      [looseShader, loose],
    ]) {
      const { program, uniforms } = shader;
      gl.useProgram(program);
      gl.uniformMatrix4fv(uniforms.view, false, view);
      gl.uniform1f(uniforms.pixel, pixel);
      if (uniforms.time) gl.uniform1f(uniforms.time, time);
      if (uniforms.shield) gl.uniform3fv(uniforms.shield, shield);
      if (uniforms.tilt) gl.uniform2f(uniforms.tilt, tilt.x, tilt.y);
      if (uniforms.hits) {
        const padded = Array.from({ length: HITS }, (_, i) => hits[i] ?? { x: 0, y: 0, age: 99 });
        gl.uniform4fv(uniforms.hits, padded.flatMap((hit) => [hit.x, hit.y, hit.age, 1]));
      }
      points.draw();
    }
  }

  // run only while it's on screen, and hold still for people who asked for less motion
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  let running = false;
  let visible = true;
  let previous = 0;
  function frame(now) {
    if (!running) return;
    step(Math.min(0.05, (now - previous) / 1000));
    previous = now;
    draw();
    requestAnimationFrame(frame);
  }
  function update() {
    const should = visible && !document.hidden && !still.matches;
    if (should && !running) {
      running = true;
      previous = performance.now();
      requestAnimationFrame(frame);
    } else if (!should) running = false;
  }
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    update();
  }).observe(canvas);
  document.addEventListener("visibilitychange", update);
  still.addEventListener("change", update);
  addEventListener("pointermove", (event) => {
    pointer.x = (event.clientX / innerWidth) * 2 - 1;
    pointer.y = (event.clientY / innerHeight) * 2 - 1;
  });
  for (let i = 0; i < 90; i++) step(0.05); // begin mid-scene, not empty
  update();
  return true;
}
