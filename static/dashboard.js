/* ── Socket.IO ─────────────────────────────────────────────────── */
const socket = io();

/* ── App state ─────────────────────────────────────────────────── */
const state = {
  totalVehicles:    0,
  totalViolations:  0,
  maxSpeed:         0,
  speedSum:         0,
  speedCount:       0,
  framesProcessed:  0,
  allViolations:    [],
  allDetections:    [],
  selectedFile:     null,
  running:          false,
  logRowCount:      0,
  chartPointCount:  0,
};

/* ── DOM refs ──────────────────────────────────────────────────── */
const videoFeed      = document.getElementById('videoFeed');
const placeholder    = document.getElementById('videoPlaceholder');
const btnStart       = document.getElementById('btnStart');
const fileInput      = document.getElementById('fileInput');
const uploadZone     = document.getElementById('uploadZone');
const uploadLabel    = document.getElementById('uploadLabel');
const progressBar    = document.getElementById('progressBar');
const detectionLog   = document.getElementById('detectionLog');
const violationsList = document.getElementById('violationsList');
const frameCounter   = document.getElementById('frameCounter');
const statusPill     = document.getElementById('statusPill');
const statusText     = document.getElementById('statusText');
const logCount       = document.getElementById('logCount');
const vioCount       = document.getElementById('vioCount');

/* ── Chart setup ───────────────────────────────────────────────── */
const chartLabels   = [];
const chartData     = [];
const chartVioData  = [];

const speedChart = new Chart(
  document.getElementById('speedChart').getContext('2d'), {
  type: 'line',
  data: {
    labels: chartLabels,
    datasets: [
      {
        label: 'Speed (km/h)',
        data: chartData,
        borderColor: 'rgba(0,229,160,0.8)',
        backgroundColor: 'rgba(0,229,160,0.05)',
        borderWidth: 1.5,
        pointRadius: 0,
        tension: 0.4,
        fill: true,
      },
      {
        label: 'Violation',
        data: chartVioData,
        borderColor: 'rgba(255,77,106,0)',
        backgroundColor: 'rgba(255,77,106,0)',
        pointBackgroundColor: 'rgba(255,77,106,0.9)',
        pointRadius: 3,
        pointHoverRadius: 5,
        showLine: false,
      }
    ]
  },
  options: {
    responsive: true,
    maintainAspectRatio: false,
    animation: { duration: 0 },
    plugins: { legend: { display: false } },
    scales: {
      x: { display: false },
      y: {
        display: true,
        min: 0,
        grid:  { color: 'rgba(255,255,255,0.04)' },
        ticks: {
          color: '#4a5060',
          font: { family: "'Share Tech Mono'", size: 9 },
          maxTicksLimit: 4,
        }
      }
    }
  }
});

/* ── Socket events ─────────────────────────────────────────────── */
socket.on('connect',    () => showToast('Connected to server'));
socket.on('disconnect', () => showToast('Server disconnected', true));

socket.on('frame', ({ image, detections }) => {
  // Update video feed
  videoFeed.src = 'data:image/jpeg;base64,' + image;
  videoFeed.style.display = 'block';
  placeholder.style.display = 'none';

  // Frame counter
  state.framesProcessed++;
  frameCounter.textContent = `frame: ${state.framesProcessed}`;
  document.getElementById('statFrames').textContent =
    state.framesProcessed.toLocaleString();

  // Indeterminate progress pulse
  const pct = Math.min(95, (state.framesProcessed % 300) / 300 * 100);
  progressBar.style.width = pct + '%';

  detections.forEach(processDetection);
});

socket.on('done', ({ total_violations }) => {
  progressBar.style.width = '100%';
  setStatus(false);
  showToast(`Done · ${total_violations} violations found`);
  setTimeout(() => progressBar.style.width = '0%', 2000);
});

/* ── Core detection processor ──────────────────────────────────── */
function processDetection(d) {
  state.totalVehicles++;
  state.speedSum += d.speed;
  state.speedCount++;
  if (d.speed > state.maxSpeed) state.maxSpeed = d.speed;
  state.allDetections.push(d);

  // Update stat cards
  document.getElementById('statTotal').textContent    = state.totalVehicles.toLocaleString();
  document.getElementById('statMaxSpeed').textContent = Math.round(state.maxSpeed);
  document.getElementById('statAvgSpeed').textContent =
    Math.round(state.speedSum / state.speedCount);

  addDetectionRow(d);
  addChartPoint(d.speed, d.violated);

  if (d.violated) {
    state.totalViolations++;
    state.allViolations.push({ ...d, timestamp: new Date().toLocaleTimeString() });
    document.getElementById('statViolations').textContent =
      state.totalViolations.toLocaleString();
    vioCount.textContent = state.totalViolations + ' recorded';
    addViolationCard(d);
  }
}

/* ── Detection log row ─────────────────────────────────────────── */
function addDetectionRow(d) {
  if (state.logRowCount === 0) detectionLog.innerHTML = '';
  state.logRowCount++;
  logCount.textContent = state.logRowCount + ' events';

  const typeMap = { Car: 'car', Motorcycle: 'moto', Truck: 'truck', Bus: 'bus' };
  const cls = typeMap[d.type] || 'car';
  const now = new Date().toLocaleTimeString('en-US', {
    hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit'
  });

  const row = document.createElement('div');
  row.className = 'det-row';
  row.innerHTML = `
    <span class="det-badge ${cls}">${d.type}</span>
    <span class="det-speed">${d.speed} km/h</span>
    <span class="${d.violated ? 'det-vio' : 'det-ok'}">
      ${d.violated ? '⚠ VIOLATION' : '✓ OK'}
    </span>
    <span class="det-time">${now}</span>
  `;
  detectionLog.prepend(row);
  while (detectionLog.children.length > 50) detectionLog.removeChild(detectionLog.lastChild);
}

/* ── Violation card ────────────────────────────────────────────── */
function addViolationCard(d) {
  if (violationsList.querySelector('.empty-state')) violationsList.innerHTML = '';

  const over = d.speed - d.limit;
  const pct  = Math.min(100, (d.speed / (d.limit * 1.8)) * 100);
  const now  = new Date().toLocaleTimeString();

  const card = document.createElement('div');
  card.className = 'vio-card';
  card.innerHTML = `
    <div class="vio-top">
      <div>
        <div class="vio-type">${d.type}</div>
        <div class="vio-meta">
          Limit: ${d.limit} km/h &nbsp;·&nbsp; +${Math.round(over)} over &nbsp;·&nbsp; ${now}
        </div>
      </div>
      <div class="vio-speed">${Math.round(d.speed)}</div>
    </div>
    <div class="vio-bar">
      <div class="vio-bar-fill" style="width:${pct}%"></div>
    </div>
  `;
  violationsList.prepend(card);
  while (violationsList.children.length > 30) violationsList.removeChild(violationsList.lastChild);
}

/* ── Chart update ──────────────────────────────────────────────── */
function addChartPoint(speed, violated) {
  state.chartPointCount++;
  if (state.chartPointCount % 3 !== 0) return;

  chartLabels.push(state.chartPointCount.toString());
  chartData.push(Math.round(speed));
  chartVioData.push(violated ? Math.round(speed) : null);

  if (chartLabels.length > 60) {
    chartLabels.shift(); chartData.shift(); chartVioData.shift();
  }
  speedChart.update('none');
}

/* ── File upload ───────────────────────────────────────────────── */
fileInput.addEventListener('change', e => {
  const f = e.target.files[0];
  if (!f) return;
  state.selectedFile = f;
  uploadLabel.textContent = f.name;
  btnStart.disabled = false;
});

uploadZone.addEventListener('dragover', e => {
  e.preventDefault(); uploadZone.classList.add('drag');
});
uploadZone.addEventListener('dragleave', () => uploadZone.classList.remove('drag'));
uploadZone.addEventListener('drop', e => {
  e.preventDefault(); uploadZone.classList.remove('drag');
  const f = e.dataTransfer.files[0];
  if (!f) return;
  state.selectedFile = f;
  uploadLabel.textContent = f.name;
  btnStart.disabled = false;
});

btnStart.addEventListener('click', async () => {
  if (!state.selectedFile || state.running) return;
  const form = new FormData();
  form.append('video', state.selectedFile);

  try {
    const res  = await fetch('/upload', { method: 'POST', body: form });
    const data = await res.json();
    if (data.status === 'started') {
      setStatus(true);
      resetStats();
      showToast('Analysis started · GPU: MPS (M4)');
    }
  } catch {
    showToast('Cannot reach server', true);
  }
});

/* ── Export CSV ────────────────────────────────────────────────── */
function exportCSV() {
  if (!state.allViolations.length) {
    showToast('No violations to export', true); return;
  }
  const header = 'Vehicle Type,Speed (km/h),Speed Limit,Over By,Frame,Timestamp';
  const rows = state.allViolations.map(v =>
    `${v.type},${v.speed},${v.limit},${Math.round(v.speed - v.limit)},${v.frame_id},${v.timestamp}`
  );
  const blob = new Blob([header + '\n' + rows.join('\n')], { type: 'text/csv' });
  const a = Object.assign(document.createElement('a'), {
    href: URL.createObjectURL(blob), download: 'violations.csv'
  });
  a.click();
  showToast('CSV exported');
}

/* ── Export PDF ────────────────────────────────────────────────── */
function exportPDF() {
  fetch('/generate_report', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ violations: state.allViolations })
  })
  .then(r => r.ok ? r.blob() : Promise.reject())
  .then(blob => {
    const a = Object.assign(document.createElement('a'), {
      href: URL.createObjectURL(blob), download: 'violation_report.pdf'
    });
    a.click();
    showToast('PDF downloaded');
  })
  .catch(() => showToast('PDF failed — check report_gen.py', true));
}

/* ── Clear ─────────────────────────────────────────────────────── */
function clearData() { resetStats(); showToast('Cleared'); }

/* ── Helpers ───────────────────────────────────────────────────── */
function setStatus(active) {
  state.running = active;
  if (active) {
    statusPill.classList.add('active');
    statusText.textContent    = 'PROCESSING';
    btnStart.disabled         = true;
    btnStart.textContent      = '⏳ Analysing...';
  } else {
    statusPill.classList.remove('active');
    statusText.textContent    = 'IDLE';
    btnStart.disabled         = false;
    btnStart.textContent      = '▶ Start Analysis';
  }
}

function resetStats() {
  Object.assign(state, {
    totalVehicles: 0, totalViolations: 0, maxSpeed: 0,
    speedSum: 0, speedCount: 0, framesProcessed: 0,
    allViolations: [], allDetections: [], logRowCount: 0, chartPointCount: 0,
  });
  ['statTotal','statViolations','statMaxSpeed','statAvgSpeed','statFrames']
    .forEach(id => document.getElementById(id).textContent = '0');
  detectionLog.innerHTML    = '<div class="empty-state"><p>Detection events will appear<br>here in real-time</p></div>';
  violationsList.innerHTML  = '<div class="empty-state"><p>Speed violations will<br>appear here</p></div>';
  vioCount.textContent      = '0 recorded';
  logCount.textContent      = '0 events';
  frameCounter.textContent  = 'frame: 0';
  progressBar.style.width   = '0%';
  chartLabels.length = 0; chartData.length = 0; chartVioData.length = 0;
  speedChart.update();
}

function showToast(msg, isError = false) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.className   = 'show' + (isError ? ' error' : '');
  setTimeout(() => t.className = '', 3000);
}