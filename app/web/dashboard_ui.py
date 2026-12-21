"""Responsive dark-mode HTML/JS UI for the built-in VayuFit web dashboard."""
from __future__ import annotations

DASHBOARD_HTML = """<!doctype html>
<html lang="en" class="dark">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>VayuFit — AI Fitness Coach Dashboard</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.4/dist/chart.umd.min.js"></script>
  <script>
    tailwind.config = {
      darkMode: 'class',
      theme: {
        extend: {
          colors: {
            bg: '#0d1016',
            panel: '#151922',
            border: '#262c3a',
            accent: '#4ff7a8',
            brand: '#4f8ff7',
          }
        }
      }
    }
  </script>
  <style>
    body { background: #0d1016; color: #e8ecf4; }
    .tab-active { background: #1e2533; color: #4ff7a8; border-color: #4ff7a8; }
    .heat-0 { background: #1b212e; }
    .heat-1 { background: #1e5f4a; }
    .heat-2 { background: #2d9e73; }
    .heat-3 { background: #4ff7a8; }
    pre { white-space: pre-wrap; word-break: break-word; }
  </style>
</head>
<body class="min-h-screen font-sans antialiased">
  <!-- Auth Modal (only shown when DASHBOARD_PASSWORD is set and API returns 401) -->
  <div id="authModal" class="hidden fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4">
    <div class="w-full max-w-sm rounded-xl border border-border bg-panel p-6 shadow-2xl">
      <h2 class="text-lg font-bold text-white mb-1">VayuFit Access</h2>
      <p class="text-sm text-slate-400 mb-4">Enter your dashboard password to unlock your training data.</p>
      <input id="authInput" type="password" placeholder="Dashboard password"
        class="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm text-white focus:border-accent focus:outline-none mb-3" />
      <button onclick="submitAuth()"
        class="w-full rounded-lg bg-accent py-2 text-sm font-semibold text-black hover:opacity-90 transition">
        Unlock Dashboard
      </button>
      <p id="authErr" class="hidden text-xs text-rose-400 mt-2">Invalid password.</p>
    </div>
  </div>

  <!-- Detail Modal -->
  <div id="detailModal" class="hidden fixed inset-0 z-40 flex items-center justify-center bg-black/75 p-4" onclick="if(event.target===this) closeDetail()">
    <div class="w-full max-w-2xl max-h-[85vh] overflow-y-auto rounded-xl border border-border bg-panel p-6 shadow-2xl">
      <div class="flex items-start justify-between mb-4">
        <div>
          <h3 id="detailTitle" class="text-xl font-bold text-white"></h3>
          <p id="detailMeta" class="text-xs text-slate-400 mt-0.5"></p>
        </div>
        <button onclick="closeDetail()" class="text-slate-400 hover:text-white text-lg px-2">&times;</button>
      </div>
      <div id="detailBody" class="space-y-4 text-sm"></div>
    </div>
  </div>

  <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
    <!-- Header -->
    <header class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-6 border-b border-border">
      <div class="flex items-center gap-3">
        <div class="h-10 w-10 rounded-xl bg-gradient-to-br from-brand to-accent flex items-center justify-center text-black font-black text-lg">V</div>
        <div>
          <h1 class="text-xl font-bold tracking-tight text-white">VayuFit <span class="text-xs font-medium text-slate-400 ml-1">pacepilot-ai</span></h1>
          <p id="goalBanner" class="text-xs text-slate-400">Loading athlete profile…</p>
        </div>
      </div>
      <nav class="flex flex-wrap gap-2">
        <button data-tab="overview" onclick="switchTab('overview')" class="tab-btn tab-active px-3.5 py-1.5 rounded-lg border border-border text-xs font-semibold transition">Overview</button>
        <button data-tab="history" onclick="switchTab('history')" class="tab-btn px-3.5 py-1.5 rounded-lg border border-border text-xs font-semibold text-slate-300 hover:text-white transition">Workouts</button>
        <button data-tab="prs" onclick="switchTab('prs')" class="tab-btn px-3.5 py-1.5 rounded-lg border border-border text-xs font-semibold text-slate-300 hover:text-white transition">PRs</button>
        <button data-tab="log" onclick="switchTab('log')" class="tab-btn px-3.5 py-1.5 rounded-lg border border-border text-xs font-semibold text-slate-300 hover:text-white transition">+ Log Workout</button>
        <button data-tab="chat" onclick="switchTab('chat'); loadChatHistory()" class="tab-btn px-3.5 py-1.5 rounded-lg border border-border text-xs font-semibold text-slate-300 hover:text-white transition">AI Coach Chat</button>
        <button data-tab="readiness" onclick="switchTab('readiness'); loadReadiness()" class="tab-btn px-3.5 py-1.5 rounded-lg border border-border text-xs font-semibold text-slate-300 hover:text-white transition">Readiness</button>
        <button data-tab="muscles" onclick="switchTab('muscles'); loadMuscles()" class="tab-btn px-3.5 py-1.5 rounded-lg border border-border text-xs font-semibold text-slate-300 hover:text-white transition">Muscles</button>
        <button data-tab="profile" onclick="switchTab('profile')" class="tab-btn px-3.5 py-1.5 rounded-lg border border-border text-xs font-semibold text-slate-300 hover:text-white transition">Profile</button>
      </nav>
    </header>

    <!-- Tab: Overview -->
    <section id="tab-overview" class="tab-pane mt-6 space-y-6">
      <div class="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div class="rounded-xl border border-border bg-panel p-4">
          <div class="text-xs text-slate-400 uppercase tracking-wider">7d Lifting Volume</div>
          <div id="kpiVolume" class="text-2xl font-bold text-accent mt-1">—</div>
        </div>
        <div class="rounded-xl border border-border bg-panel p-4">
          <div class="text-xs text-slate-400 uppercase tracking-wider">7d Distance</div>
          <div id="kpiDistance" class="text-2xl font-bold text-brand mt-1">—</div>
        </div>
        <div class="rounded-xl border border-border bg-panel p-4">
          <div class="text-xs text-slate-400 uppercase tracking-wider">7d Sessions</div>
          <div id="kpiSessions" class="text-2xl font-bold text-white mt-1">—</div>
        </div>
        <div class="rounded-xl border border-border bg-panel p-4">
          <div class="text-xs text-slate-400 uppercase tracking-wider">All-Time PRs</div>
          <div id="kpiPrs" class="text-2xl font-bold text-amber-300 mt-1">—</div>
        </div>
      </div>

      <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div class="rounded-xl border border-border bg-panel p-5">
          <h2 class="text-sm font-semibold text-white mb-3">Session Volume Trend (kg)</h2>
          <div class="h-64 relative"><canvas id="volumeChart"></canvas></div>
          <p id="volumeEmpty" class="hidden text-xs text-slate-400 text-center py-8">No lifting sessions logged yet. Use "+ Log Workout" or message @vayufit_bot!</p>
        </div>

        <div class="rounded-xl border border-border bg-panel p-5">
          <div class="flex items-center justify-between gap-2 mb-3">
            <h2 class="text-sm font-semibold text-white">Estimated 1RM Trend</h2>
            <select id="exercisePicker" onchange="loadE1rmChart()"
              class="rounded-lg border border-border bg-bg px-2.5 py-1 text-xs text-slate-200 focus:border-accent focus:outline-none">
              <option value="">No exercises yet</option>
            </select>
          </div>
          <div class="h-64 relative"><canvas id="e1rmChart"></canvas></div>
          <p id="e1rmEmpty" class="hidden text-xs text-slate-400 text-center py-8">Log a strength workout to track e1RM progression.</p>
        </div>

        <div class="rounded-xl border border-border bg-panel p-5">
          <h2 class="text-sm font-semibold text-white mb-3">30-Day Muscle Group Volume (kg)</h2>
          <div class="h-64 relative"><canvas id="muscleChart"></canvas></div>
          <p id="muscleEmpty" class="hidden text-xs text-slate-400 text-center py-8">No muscle-group volume recorded in the last 30 days.</p>
        </div>

        <div class="rounded-xl border border-border bg-panel p-5">
          <div class="flex items-center justify-between mb-3">
            <h2 class="text-sm font-semibold text-white">12-Week Consistency</h2>
            <span class="text-xs text-slate-400">UTC days</span>
          </div>
          <div id="heatmap" class="grid grid-flow-col grid-rows-7 gap-1.5 overflow-x-auto pb-2"></div>
          <div class="flex items-center gap-2 text-[11px] text-slate-400 mt-3">
            <span>Less</span>
            <span class="w-3 h-3 rounded-sm heat-0"></span>
            <span class="w-3 h-3 rounded-sm heat-1"></span>
            <span class="w-3 h-3 rounded-sm heat-2"></span>
            <span class="w-3 h-3 rounded-sm heat-3"></span>
            <span>More</span>
          </div>
        </div>
      </div>

      <!-- New Analytics Charts Row -->
      <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div class="rounded-xl border border-border bg-panel p-5">
          <div class="flex items-center justify-between mb-3">
            <h2 class="text-sm font-semibold text-white">Push vs Pull (30d)</h2>
            <span id="ppBadge" class="text-[11px] px-2 py-0.5 rounded-full bg-bg text-slate-300">—</span>
          </div>
          <div class="h-52 relative"><canvas id="pushPullChart"></canvas></div>
          <p id="ppEmpty" class="hidden text-xs text-slate-400 text-center py-6">No push/pull volume recorded yet.</p>
        </div>

        <div class="rounded-xl border border-border bg-panel p-5">
          <h2 class="text-sm font-semibold text-white mb-3">Rep-Range Mix (30d)</h2>
          <div class="h-52 relative"><canvas id="repMixChart"></canvas></div>
          <p id="repMixEmpty" class="hidden text-xs text-slate-400 text-center py-6">No working sets recorded yet.</p>
        </div>

        <div class="rounded-xl border border-border bg-panel p-5">
          <h2 class="text-sm font-semibold text-white mb-3">Running Distance & Pace</h2>
          <div class="h-52 relative"><canvas id="runChart"></canvas></div>
          <p id="runEmpty" class="hidden text-xs text-slate-400 text-center py-6">No runs logged yet.</p>
        </div>
      </div>

      <!-- Smart Coaching Insights Panel -->
      <div class="rounded-xl border border-border bg-panel p-5 space-y-5">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 class="text-sm font-semibold text-white">Smart Sports-Science Insights</h2>
            <p class="text-xs text-slate-400">Pure-Python stalled-lift/deload alerts, muscle frequency gaps, next-session targets & relative strength.</p>
          </div>
          <span id="readinessBanner" class="hidden text-xs px-3 py-1 rounded-full bg-amber-500/15 text-amber-300 font-semibold">Low readiness detected — loads reduced ~8%</span>
        </div>
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div class="space-y-4">
            <div>
              <h3 class="text-xs uppercase tracking-wider text-slate-400 mb-2">Stalled Lifts & Deload Alerts (3+ Sessions)</h3>
              <div id="stalledBox" class="space-y-2 text-xs text-slate-300"></div>
            </div>
            <div>
              <h3 class="text-xs uppercase tracking-wider text-slate-400 mb-2">Muscle Frequency Gaps (&lt;2x / 7 Days)</h3>
              <div id="freqGapBox" class="flex flex-wrap gap-2 text-xs"></div>
            </div>
            <div>
              <h3 class="text-xs uppercase tracking-wider text-slate-400 mb-2">Relative Strength (Best e1RM / Bodyweight)</h3>
              <div id="relStrengthBox" class="space-y-1.5 text-xs"></div>
            </div>
          </div>
          <div>
            <h3 class="text-xs uppercase tracking-wider text-slate-400 mb-2">Recommended Next-Session Weights</h3>
            <div class="overflow-x-auto">
              <table class="w-full text-xs">
                <thead class="text-slate-400 border-b border-border">
                  <tr>
                    <th class="text-left py-1.5">Exercise</th>
                    <th class="text-right py-1.5">Last</th>
                    <th class="text-right py-1.5">Target</th>
                    <th class="text-right py-1.5">Action</th>
                  </tr>
                </thead>
                <tbody id="nextWeightRows" class="divide-y divide-border"></tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- Tab: Workouts -->
    <section id="tab-history" class="tab-pane hidden mt-6">
      <div class="rounded-xl border border-border bg-panel overflow-hidden">
        <div class="px-5 py-4 border-b border-border flex flex-wrap items-center justify-between gap-2">
          <div class="flex items-center gap-3">
            <h2 class="text-sm font-semibold text-white">Recent Workouts</h2>
            <span id="historyCount" class="text-xs text-slate-400"></span>
          </div>
          <div class="flex items-center gap-2">
            <button onclick="downloadExport('csv')" class="px-3 py-1.5 rounded-lg border border-border bg-bg text-xs text-slate-200 hover:border-accent transition">Export CSV</button>
            <button onclick="downloadExport('json')" class="px-3 py-1.5 rounded-lg border border-border bg-bg text-xs text-slate-200 hover:border-brand transition">Export JSON</button>
          </div>
        </div>
        <div class="overflow-x-auto">
          <table class="w-full text-sm">
            <thead class="text-xs uppercase text-slate-400 bg-bg/60">
              <tr>
                <th class="text-left px-5 py-3">Date</th>
                <th class="text-left px-5 py-3">Workout</th>
                <th class="text-left px-5 py-3">Sport</th>
                <th class="text-right px-5 py-3">Volume / Dist</th>
                <th class="text-right px-5 py-3">Duration</th>
                <th class="text-right px-5 py-3">PRs</th>
              </tr>
            </thead>
            <tbody id="historyRows" class="divide-y divide-border"></tbody>
          </table>
        </div>
        <p id="historyEmpty" class="hidden text-sm text-slate-400 text-center py-10">No workouts logged yet. Paste one in "+ Log Workout" or send it to @vayufit_bot on Telegram.</p>
      </div>
    </section>

    <!-- Tab: PRs -->
    <section id="tab-prs" class="tab-pane hidden mt-6">
      <div class="rounded-xl border border-border bg-panel overflow-hidden">
        <div class="px-5 py-4 border-b border-border">
          <h2 class="text-sm font-semibold text-white">Personal Records</h2>
        </div>
        <div class="overflow-x-auto">
          <table class="w-full text-sm">
            <thead class="text-xs uppercase text-slate-400 bg-bg/60">
              <tr>
                <th class="text-left px-5 py-3">Exercise</th>
                <th class="text-left px-5 py-3">Record Type</th>
                <th class="text-right px-5 py-3">Value</th>
                <th class="text-right px-5 py-3">Achieved</th>
              </tr>
            </thead>
            <tbody id="prRows" class="divide-y divide-border"></tbody>
          </table>
        </div>
        <p id="prEmpty" class="hidden text-sm text-slate-400 text-center py-10">No personal records yet — log your first strength workout!</p>
      </div>
    </section>

    <!-- Tab: Log Workout -->
    <section id="tab-log" class="tab-pane hidden mt-6">
      <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div class="rounded-xl border border-border bg-panel p-5">
          <h2 class="text-sm font-semibold text-white mb-1">Paste Lift or 1-Line Run</h2>
          <p class="text-xs text-slate-400 mb-3">Paste a Hevy workout (e.g. <code>Bench Press / Set 1: 80 kg x 8</code>) or type a quick run (e.g. <code>Run 5.2 km in 29 min avg hr 152</code>).</p>
          <textarea id="logText" rows="9" placeholder="Logged with hevyapp.com&#10;&#10;Bench Press (Barbell)&#10;Set 1: 60 kg x 10&#10;Set 2: 70 kg x 8"
            class="w-full rounded-lg border border-border bg-bg p-3 text-xs font-mono text-white focus:border-accent focus:outline-none"></textarea>
          <button onclick="submitTextWorkout()" id="logTextBtn"
            class="mt-3 px-4 py-2 rounded-lg bg-accent text-black text-xs font-bold hover:opacity-90 transition">
            Analyze & Save Workout
          </button>
        </div>

        <div class="rounded-xl border border-border bg-panel p-5">
          <h2 class="text-sm font-semibold text-white mb-1">Upload GPX / TCX File</h2>
          <p class="text-xs text-slate-400 mb-3">Upload a GPS workout export from OpenTracks, Garmin, Coros, or any phone tracker.</p>
          <label class="flex flex-col items-center justify-center h-44 rounded-lg border-2 border-dashed border-border bg-bg/50 cursor-pointer hover:border-brand transition">
            <span class="text-sm text-slate-300 font-medium">Click to choose .gpx or .tcx</span>
            <span id="chosenFile" class="text-xs text-slate-500 mt-1">No file selected</span>
            <input id="fileInput" type="file" accept=".gpx,.tcx" class="hidden" onchange="updateFileLabel()" />
          </label>
          <button onclick="submitFileWorkout()" id="logFileBtn"
            class="mt-3 px-4 py-2 rounded-lg bg-brand text-white text-xs font-bold hover:opacity-90 transition">
            Parse & Save GPS File
          </button>
        </div>
      </div>
      <div id="ingestStatus" class="hidden mt-4 rounded-xl border border-border bg-panel p-4 text-sm"></div>
      <div id="ingestReport" class="hidden mt-4 rounded-xl border border-border bg-panel p-5">
        <h3 class="text-sm font-semibold text-accent mb-2">AI Coaching Report</h3>
        <pre id="ingestReportBody" class="text-xs text-slate-200 font-sans leading-relaxed"></pre>
      </div>
    </section>

    <!-- Tab: AI Coach Chat -->
    <section id="tab-chat" class="tab-pane hidden mt-6">
      <div class="rounded-xl border border-border bg-panel flex flex-col h-[540px]">
        <div class="px-5 py-3 border-b border-border flex items-center justify-between gap-2">
          <div>
            <h2 class="text-sm font-semibold text-white">VayuFit AI Coach <span class="text-[11px] font-normal text-slate-400">(30-min shared memory with @vayufit_bot)</span></h2>
            <p id="chatFocus" class="text-[11px] text-accent mt-0.5">Focus: none yet</p>
          </div>
          <button onclick="clearChat()" class="px-3 py-1 rounded-lg border border-border bg-bg text-xs text-slate-300 hover:text-rose-300 hover:border-rose-400/50 transition">Clear Chat</button>
        </div>
        <div id="chatMessages" class="flex-1 overflow-y-auto p-5 space-y-3 text-sm">
          <p class="text-xs text-slate-400 text-center py-8">Ask about your latest workout, PRs (e.g. "what's my bench PR?"), or weekly stats ("how's this week?").</p>
        </div>
        <form onsubmit="sendChatMessage(event)" class="p-4 border-t border-border flex gap-2">
          <input id="chatInput" type="text" placeholder="Ask VayuFit anything about your training…"
            class="flex-1 rounded-lg border border-border bg-bg px-3.5 py-2 text-sm text-white focus:border-accent focus:outline-none" />
          <button id="chatSendBtn" type="submit"
            class="px-5 py-2 rounded-lg bg-accent text-black text-xs font-bold hover:opacity-90 transition">Send</button>
        </form>
      </div>
    </section>

    <!-- Tab: Readiness -->
    <section id="tab-readiness" class="tab-pane hidden mt-6 space-y-6">
      <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div class="rounded-xl border border-border bg-panel p-5 space-y-3">
          <h2 class="text-sm font-semibold text-white">Log Daily Bodyweight & Readiness</h2>
          <div class="grid grid-cols-2 gap-3">
            <div>
              <label class="block text-xs text-slate-400 mb-1">Date</label>
              <input id="rDate" type="date" class="w-full rounded-lg border border-border bg-bg px-3 py-2 text-xs text-white" />
            </div>
            <div>
              <label class="block text-xs text-slate-400 mb-1">Bodyweight (kg)</label>
              <input id="rBw" type="number" step="0.1" placeholder="e.g. 74.5" class="w-full rounded-lg border border-border bg-bg px-3 py-2 text-xs text-white" />
            </div>
            <div>
              <label class="block text-xs text-slate-400 mb-1">Sleep (hours)</label>
              <input id="rSleep" type="number" step="0.5" placeholder="e.g. 7.5" class="w-full rounded-lg border border-border bg-bg px-3 py-2 text-xs text-white" />
            </div>
            <div>
              <label class="block text-xs text-slate-400 mb-1">Soreness (1–10)</label>
              <input id="rSore" type="number" min="1" max="10" placeholder="1=fresh, 10=wrecked" class="w-full rounded-lg border border-border bg-bg px-3 py-2 text-xs text-white" />
            </div>
            <div>
              <label class="block text-xs text-slate-400 mb-1">Energy (1–10)</label>
              <input id="rEnergy" type="number" min="1" max="10" placeholder="1=low, 10=peak" class="w-full rounded-lg border border-border bg-bg px-3 py-2 text-xs text-white" />
            </div>
            <div>
              <label class="block text-xs text-slate-400 mb-1">Notes</label>
              <input id="rNotes" type="text" placeholder="Optional note" class="w-full rounded-lg border border-border bg-bg px-3 py-2 text-xs text-white" />
            </div>
          </div>
          <button onclick="saveReadiness()" class="px-4 py-2 rounded-lg bg-accent text-black text-xs font-bold hover:opacity-90 transition">Save Readiness Entry</button>
          <p id="rStatus" class="hidden text-xs"></p>
        </div>

        <div class="rounded-xl border border-border bg-panel p-5">
          <h2 class="text-sm font-semibold text-white mb-3">Bodyweight & Sleep Trend</h2>
          <div class="h-60 relative"><canvas id="readinessChart"></canvas></div>
          <p id="readinessEmpty" class="hidden text-xs text-slate-400 text-center py-8">Log your first daily readiness entry to track bodyweight and recovery.</p>
        </div>
      </div>

      <div class="rounded-xl border border-border bg-panel overflow-hidden">
        <div class="px-5 py-3 border-b border-border"><h2 class="text-sm font-semibold text-white">Recent Readiness Logs</h2></div>
        <div class="overflow-x-auto">
          <table class="w-full text-xs">
            <thead class="text-slate-400 bg-bg/60 uppercase">
              <tr>
                <th class="text-left px-5 py-2.5">Date</th>
                <th class="text-right px-5 py-2.5">BW (kg)</th>
                <th class="text-right px-5 py-2.5">Sleep</th>
                <th class="text-right px-5 py-2.5">Soreness</th>
                <th class="text-right px-5 py-2.5">Energy</th>
                <th class="text-left px-5 py-2.5">Notes</th>
                <th class="text-right px-5 py-2.5"></th>
              </tr>
            </thead>
            <tbody id="readinessRows" class="divide-y divide-border"></tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- Tab: Muscles -->
    <section id="tab-muscles" class="tab-pane hidden mt-6 space-y-6">
      <div class="rounded-xl border border-border bg-panel p-5 space-y-3">
        <h2 class="text-sm font-semibold text-white">Override Exercise Muscle Mapping</h2>
        <p class="text-xs text-slate-400">Saved with <code>source='manual'</code> — protected from automatic LLM overwrites. Allowed groups: <span id="allowedGroupsHint" class="font-mono text-slate-300"></span></p>
        <div class="grid grid-cols-1 md:grid-cols-3 gap-3">
          <input id="mName" type="text" placeholder="Exercise name (e.g. Cable Crossover)" class="rounded-lg border border-border bg-bg px-3 py-2 text-xs text-white" />
          <input id="mPrimary" type="text" placeholder="Primary (comma-sep, e.g. chest)" class="rounded-lg border border-border bg-bg px-3 py-2 text-xs text-white" />
          <input id="mSecondary" type="text" placeholder="Secondary (optional, e.g. shoulders, triceps)" class="rounded-lg border border-border bg-bg px-3 py-2 text-xs text-white" />
        </div>
        <button onclick="saveMuscleOverride()" class="px-4 py-2 rounded-lg bg-accent text-black text-xs font-bold hover:opacity-90 transition">Save Manual Override</button>
        <p id="mStatus" class="hidden text-xs"></p>
      </div>

      <div class="rounded-xl border border-border bg-panel overflow-hidden">
        <div class="px-5 py-3 border-b border-border"><h2 class="text-sm font-semibold text-white">Learned & Manual Exercise Mappings</h2></div>
        <div class="overflow-x-auto">
          <table class="w-full text-xs">
            <thead class="text-slate-400 bg-bg/60 uppercase">
              <tr>
                <th class="text-left px-5 py-2.5">Exercise</th>
                <th class="text-left px-5 py-2.5">Primary</th>
                <th class="text-left px-5 py-2.5">Secondary</th>
                <th class="text-left px-5 py-2.5">Source</th>
                <th class="text-right px-5 py-2.5">Edit</th>
              </tr>
            </thead>
            <tbody id="muscleMapRows" class="divide-y divide-border"></tbody>
          </table>
        </div>
        <p id="muscleMapEmpty" class="hidden text-xs text-slate-400 text-center py-8">No runtime-learned mappings yet. Log an uncommon exercise or add a manual override above.</p>
      </div>
    </section>

    <!-- Tab: Profile -->
    <section id="tab-profile" class="tab-pane hidden mt-6">
      <div class="max-w-xl rounded-xl border border-border bg-panel p-6 space-y-4">
        <h2 class="text-sm font-semibold text-white">Athlete Profile & Heart Rate Zones</h2>
        <div>
          <label class="block text-xs text-slate-400 mb-1">Training Goal</label>
          <input id="profGoal" type="text" class="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm text-white focus:border-accent focus:outline-none" />
        </div>
        <div class="grid grid-cols-2 gap-4">
          <div>
            <label class="block text-xs text-slate-400 mb-1">Max HR (bpm)</label>
            <input id="profMaxHr" type="number" class="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm text-white focus:border-accent focus:outline-none" />
          </div>
          <div>
            <label class="block text-xs text-slate-400 mb-1">Resting HR (bpm)</label>
            <input id="profRestHr" type="number" class="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm text-white focus:border-accent focus:outline-none" />
          </div>
          <div>
            <label class="block text-xs text-slate-400 mb-1">LTHR (bpm)</label>
            <input id="profLthr" type="number" class="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm text-white focus:border-accent focus:outline-none" />
          </div>
          <div>
            <label class="block text-xs text-slate-400 mb-1">Bodyweight (kg)</label>
            <input id="profBw" type="number" step="0.1" class="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm text-white focus:border-accent focus:outline-none" />
          </div>
        </div>
        <div class="grid grid-cols-2 gap-4">
          <div>
            <label class="block text-xs text-slate-400 mb-1">Weight Unit</label>
            <select id="profWeightUnit" class="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm text-white">
              <option value="kg">kg</option><option value="lbs">lbs</option>
            </select>
          </div>
          <div>
            <label class="block text-xs text-slate-400 mb-1">Distance Unit</label>
            <select id="profDistUnit" class="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm text-white">
              <option value="km">km</option><option value="mi">mi</option>
            </select>
          </div>
        </div>
        <button onclick="saveProfile()" class="px-5 py-2 rounded-lg bg-accent text-black text-xs font-bold hover:opacity-90 transition">Save Profile</button>
        <p id="profStatus" class="hidden text-xs"></p>
      </div>
    </section>
  </div>

<script>
let volumeChart = null, e1rmChart = null, muscleChart = null;
let pushPullChart = null, repMixChart = null, runChart = null, readinessChart = null;
let authToken = localStorage.getItem('vayufit_dash_key') || '';

async function api(path, opts = {}) {
  const headers = Object.assign({ 'Content-Type': 'application/json' }, opts.headers || {});
  if (authToken) headers['X-Dashboard-Key'] = authToken;
  const res = await fetch(path, { ...opts, headers });
  if (res.status === 401) {
    document.getElementById('authModal').classList.remove('hidden');
    throw new Error('unauthorized');
  }
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

async function submitAuth() {
  authToken = document.getElementById('authInput').value.trim();
  localStorage.setItem('vayufit_dash_key', authToken);
  document.getElementById('authErr').classList.add('hidden');
  try {
    await refreshAll();
    document.getElementById('authModal').classList.add('hidden');
  } catch {
    document.getElementById('authErr').classList.remove('hidden');
  }
}

function switchTab(name) {
  document.querySelectorAll('.tab-pane').forEach(el => el.classList.add('hidden'));
  document.getElementById(`tab-${name}`).classList.remove('hidden');
  document.querySelectorAll('.tab-btn').forEach(btn => {
    const active = btn.dataset.tab === name;
    btn.classList.toggle('tab-active', active);
    btn.classList.toggle('text-slate-300', !active);
  });
}

function fmtDuration(s) {
  const mins = Math.round((s || 0) / 60);
  if (mins < 60) return `${mins}m`;
  return `${Math.floor(mins / 60)}h ${mins % 60}m`;
}

function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

async function loadOverview() {
  const d = await api('/api/dashboard/overview');
  document.getElementById('kpiVolume').textContent = `${Math.round(d.volume_7d_kg).toLocaleString()} kg`;
  document.getElementById('kpiDistance').textContent = `${d.distance_7d_km.toFixed(1)} km`;
  document.getElementById('kpiSessions').textContent = d.sessions_7d;
  document.getElementById('kpiPrs').textContent = d.total_prs;
  document.getElementById('goalBanner').textContent = `Goal: ${d.profile.training_goal}`;

  document.getElementById('profGoal').value = d.profile.training_goal || '';
  document.getElementById('profMaxHr').value = d.profile.max_hr ?? '';
  document.getElementById('profRestHr').value = d.profile.resting_hr ?? '';
  document.getElementById('profLthr').value = d.profile.lthr ?? '';
  document.getElementById('profBw').value = d.profile.bodyweight_kg ?? '';
  document.getElementById('profWeightUnit').value = d.profile.weight_unit || 'kg';
  document.getElementById('profDistUnit').value = d.profile.distance_unit || 'km';
}

async function loadVolumeChart() {
  const d = await api('/api/dashboard/charts/volume');
  const empty = document.getElementById('volumeEmpty');
  const canvas = document.getElementById('volumeChart');
  if (!d.points.length) {
    empty.classList.remove('hidden'); canvas.parentElement.classList.add('hidden'); return;
  }
  empty.classList.add('hidden'); canvas.parentElement.classList.remove('hidden');
  if (volumeChart) volumeChart.destroy();
  volumeChart = new Chart(canvas, {
    type: 'line',
    data: {
      labels: d.points.map(p => p.date),
      datasets: [{
        label: 'Volume (kg)',
        data: d.points.map(p => p.volume_kg),
        borderColor: '#4f8ff7',
        backgroundColor: 'rgba(79,143,247,0.18)',
        fill: true, tension: 0.3, pointRadius: 4
      }]
    },
    options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } },
      scales: { x: { ticks: { color: '#94a3b8' }, grid: { color: '#1e2533' } },
                y: { ticks: { color: '#94a3b8' }, grid: { color: '#1e2533' } } } }
  });
}

async function loadExercisesAndE1rm() {
  const d = await api('/api/dashboard/exercises');
  const picker = document.getElementById('exercisePicker');
  if (!d.exercises.length) {
    picker.innerHTML = '<option value="">No exercises yet</option>';
    document.getElementById('e1rmEmpty').classList.remove('hidden');
    document.getElementById('e1rmChart').parentElement.classList.add('hidden');
    return;
  }
  const prev = picker.value;
  picker.innerHTML = d.exercises.map(e => `<option value="${esc(e.key)}">${esc(e.name)}</option>`).join('');
  if (prev && d.exercises.some(e => e.key === prev)) picker.value = prev;
  await loadE1rmChart();
}

async function loadE1rmChart() {
  const key = document.getElementById('exercisePicker').value;
  const empty = document.getElementById('e1rmEmpty');
  const canvas = document.getElementById('e1rmChart');
  if (!key) return;
  const d = await api(`/api/dashboard/charts/e1rm?exercise=${encodeURIComponent(key)}`);
  if (!d.points.length) {
    empty.classList.remove('hidden'); canvas.parentElement.classList.add('hidden'); return;
  }
  empty.classList.add('hidden'); canvas.parentElement.classList.remove('hidden');
  if (e1rmChart) e1rmChart.destroy();
  e1rmChart = new Chart(canvas, {
    type: 'line',
    data: {
      labels: d.points.map(p => p.date),
      datasets: [{
        label: 'Best e1RM (kg)',
        data: d.points.map(p => p.e1rm_kg),
        borderColor: '#4ff7a8',
        backgroundColor: 'rgba(79,247,168,0.14)',
        fill: true, tension: 0.3, pointRadius: 4
      }]
    },
    options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } },
      scales: { x: { ticks: { color: '#94a3b8' }, grid: { color: '#1e2533' } },
                y: { ticks: { color: '#94a3b8' }, grid: { color: '#1e2533' } } } }
  });
}

async function loadMuscleChart() {
  const d = await api('/api/dashboard/charts/muscles?days=30');
  const empty = document.getElementById('muscleEmpty');
  const canvas = document.getElementById('muscleChart');
  if (!d.muscles.length) {
    empty.classList.remove('hidden'); canvas.parentElement.classList.add('hidden'); return;
  }
  empty.classList.add('hidden'); canvas.parentElement.classList.remove('hidden');
  if (muscleChart) muscleChart.destroy();
  muscleChart = new Chart(canvas, {
    type: 'bar',
    data: {
      labels: d.muscles.map(m => m.muscle),
      datasets: [{
        label: 'Volume (kg)',
        data: d.muscles.map(m => m.volume_kg),
        backgroundColor: '#4f8ff7', borderRadius: 6
      }]
    },
    options: { indexAxis: 'y', responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } },
      scales: { x: { ticks: { color: '#94a3b8' }, grid: { color: '#1e2533' } },
                y: { ticks: { color: '#cbd5e1' }, grid: { display: false } } } }
  });
}

async function loadHeatmap() {
  const d = await api('/api/dashboard/charts/calendar');
  const el = document.getElementById('heatmap');
  el.innerHTML = '';
  const today = new Date();
  for (let i = 83; i >= 0; i--) {
    const dt = new Date(today);
    dt.setUTCDate(today.getUTCDate() - i);
    const key = dt.toISOString().slice(0, 10);
    const count = d.days[key] || 0;
    const lvl = count === 0 ? 0 : count === 1 ? 1 : count === 2 ? 2 : 3;
    const cell = document.createElement('div');
    cell.className = `w-4 h-4 rounded-sm heat-${lvl}`;
    cell.title = `${key}: ${count} session(s)`;
    el.appendChild(cell);
  }
}

async function loadHistory() {
  const d = await api('/api/dashboard/activities');
  const rows = document.getElementById('historyRows');
  document.getElementById('historyCount').textContent = `${d.activities.length} shown`;
  if (!d.activities.length) {
    rows.innerHTML = ''; document.getElementById('historyEmpty').classList.remove('hidden'); return;
  }
  document.getElementById('historyEmpty').classList.add('hidden');
  rows.innerHTML = d.activities.map(a => {
    const metric = a.sport_type === 'WeightTraining'
      ? `${Math.round(a.total_volume_kg || 0).toLocaleString()} kg`
      : `${(a.distance_km || 0).toFixed(2)} km`;
    const badge = a.sport_type === 'WeightTraining'
      ? 'bg-emerald-500/15 text-emerald-300'
      : 'bg-blue-500/15 text-blue-300';
    return `<tr class="hover:bg-bg/50 cursor-pointer transition" onclick="openDetail(${a.id})">
      <td class="px-5 py-3 text-xs text-slate-400">${esc(a.start_date.slice(0,10))}</td>
      <td class="px-5 py-3 font-medium text-white">${esc(a.title)}</td>
      <td class="px-5 py-3"><span class="px-2 py-0.5 rounded-full text-[11px] font-semibold ${badge}">${esc(a.sport_type)}</span></td>
      <td class="px-5 py-3 text-right font-mono text-slate-200">${metric}</td>
      <td class="px-5 py-3 text-right text-slate-400">${fmtDuration(a.duration_s)}</td>
      <td class="px-5 py-3 text-right text-amber-300 font-semibold">${a.pr_count || '—'}</td>
    </tr>`;
  }).join('');
}

async function openDetail(id) {
  const a = await api(`/api/dashboard/activity?id=${id}`);
  document.getElementById('detailTitle').textContent = a.title;
  document.getElementById('detailMeta').textContent = `${a.sport_type} • ${a.start_date.slice(0,16).replace('T',' ')} UTC • ${fmtDuration(a.duration_s)}`;
  let html = '';
  if (a.sets.length) {
    html += `<div><h4 class="font-semibold text-white mb-2">Sets</h4><div class="overflow-x-auto"><table class="w-full text-xs">
      <thead class="text-slate-400"><tr><th class="text-left py-1">Exercise</th><th class="text-left py-1">Type</th><th class="text-right py-1">Weight</th><th class="text-right py-1">Reps</th></tr></thead>
      <tbody class="divide-y divide-border">${a.sets.map(s => `<tr><td class="py-1.5 text-slate-200">${esc(s.exercise_name)}</td><td class="py-1.5 text-slate-400">${esc(s.set_type)}</td><td class="py-1.5 text-right font-mono">${s.weight_kg} kg</td><td class="py-1.5 text-right font-mono">${s.reps}</td></tr>`).join('')}</tbody>
    </table></div></div>`;
  }
  const mkeys = Object.keys(a.metrics || {});
  if (mkeys.length) {
    html += `<div><h4 class="font-semibold text-white mb-2">Computed Metrics</h4><div class="grid grid-cols-2 sm:grid-cols-3 gap-2">${mkeys.map(k => `<div class="rounded-lg border border-border bg-bg px-3 py-2"><div class="text-[10px] text-slate-400">${esc(k)}</div><div class="text-sm font-mono text-accent">${Number(a.metrics[k]).toFixed(1)}</div></div>`).join('')}</div></div>`;
  }
  if (a.analysis_text) {
    html += `<div><h4 class="font-semibold text-white mb-2">Coaching Analysis</h4><pre class="rounded-lg border border-border bg-bg p-3 text-xs text-slate-300 font-sans">${esc(a.analysis_text)}</pre></div>`;
  }
  html += `<div class="pt-3 border-t border-border flex justify-end">
    <button onclick="deleteActivity(${a.id})" class="px-4 py-1.5 rounded-lg border border-rose-500/40 bg-rose-500/10 text-rose-300 text-xs font-semibold hover:bg-rose-500/20 transition">Delete Workout</button>
  </div>`;
  document.getElementById('detailBody').innerHTML = html || '<p class="text-slate-400">No extra details stored.</p>';
  document.getElementById('detailModal').classList.remove('hidden');
}

function closeDetail() { document.getElementById('detailModal').classList.add('hidden'); }

async function deleteActivity(id) {
  if (!confirm('Delete this workout and all its sets, PRs, metrics, and coaching report?')) return;
  try {
    await api(`/api/dashboard/activity?id=${id}`, { method: 'DELETE' });
    closeDetail();
    await refreshAll();
  } catch (e) {
    alert(`Delete failed: ${e.message}`);
  }
}

async function downloadExport(fmt) {
  const headers = {};
  if (authToken) headers['X-Dashboard-Key'] = authToken;
  const res = await fetch(`/api/dashboard/export?format=${fmt}`, { headers });
  if (res.status === 401) { document.getElementById('authModal').classList.remove('hidden'); return; }
  if (!res.ok) { alert(`Export failed: HTTP ${res.status}`); return; }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `vayufit-export.${fmt}`;
  document.body.appendChild(a); a.click(); a.remove();
  URL.revokeObjectURL(url);
}

function renderChatTurns(turns, focus) {
  document.getElementById('chatFocus').textContent = focus ? `Focus: ${focus}` : 'Focus: none yet';
  const box = document.getElementById('chatMessages');
  if (!turns || !turns.length) {
    box.innerHTML = '<p class="text-xs text-slate-400 text-center py-8">Ask about your latest workout, PRs (e.g. "what\\'s my bench PR?"), or weekly stats ("how\\'s this week?").</p>';
    return;
  }
  box.innerHTML = turns.map(t => {
    const isUser = t.role === 'user';
    return `<div class="flex ${isUser ? 'justify-end' : 'justify-start'}">
      <div class="max-w-[80%] rounded-xl px-3.5 py-2.5 text-xs leading-relaxed ${isUser ? 'bg-brand text-white' : 'bg-bg border border-border text-slate-200'}">
        <pre class="font-sans">${esc(t.text)}</pre>
      </div>
    </div>`;
  }).join('');
  box.scrollTop = box.scrollHeight;
}

async function loadChatHistory() {
  try {
    const d = await api('/api/dashboard/chat/history');
    renderChatTurns(d.turns, d.focus);
  } catch {}
}

async function sendChatMessage(ev) {
  ev.preventDefault();
  const input = document.getElementById('chatInput');
  const msg = input.value.trim();
  if (!msg) return;
  const btn = document.getElementById('chatSendBtn');
  input.value = ''; btn.disabled = true; btn.textContent = 'Thinking…';
  try {
    const d = await api('/api/dashboard/chat', { method: 'POST', body: JSON.stringify({ message: msg }) });
    renderChatTurns(d.turns, d.focus);
  } catch (e) {
    alert(`Chat error: ${e.message}`);
  } finally {
    btn.disabled = false; btn.textContent = 'Send';
  }
}

async function clearChat() {
  await api('/api/dashboard/chat/forget', { method: 'POST', body: '{}' });
  renderChatTurns([], null);
}

async function loadPrs() {
  const d = await api('/api/dashboard/prs');
  const rows = document.getElementById('prRows');
  if (!d.prs.length) {
    rows.innerHTML = ''; document.getElementById('prEmpty').classList.remove('hidden'); return;
  }
  document.getElementById('prEmpty').classList.add('hidden');
  rows.innerHTML = d.prs.map(p => `<tr class="hover:bg-bg/50">
    <td class="px-5 py-3 font-medium text-white">${esc(p.exercise_label)}</td>
    <td class="px-5 py-3 text-xs text-slate-400 font-mono">${esc(p.record_type)}</td>
    <td class="px-5 py-3 text-right font-mono text-amber-300 font-semibold">${p.value.toFixed(1)}</td>
    <td class="px-5 py-3 text-right text-xs text-slate-400">${esc(p.achieved_at.slice(0,10))}</td>
  </tr>`).join('');
}

function showIngestStatus(msg, ok = true) {
  const el = document.getElementById('ingestStatus');
  el.classList.remove('hidden', 'border-emerald-500/40', 'text-emerald-300', 'border-rose-500/40', 'text-rose-300');
  el.classList.add(ok ? 'border-emerald-500/40' : 'border-rose-500/40', ok ? 'text-emerald-300' : 'text-rose-300');
  el.textContent = msg;
}

function showIngestReport(text) {
  const card = document.getElementById('ingestReport');
  if (!text) { card.classList.add('hidden'); return; }
  document.getElementById('ingestReportBody').textContent = text;
  card.classList.remove('hidden');
}

async function submitTextWorkout() {
  const text = document.getElementById('logText').value.trim();
  if (!text) return showIngestStatus('Paste a lifting workout or 1-line run first.', false);
  const btn = document.getElementById('logTextBtn');
  btn.disabled = true; btn.textContent = 'Analyzing with AI…';
  try {
    const res = await api('/api/dashboard/ingest', { method: 'POST', body: JSON.stringify({ text }) });
    showIngestStatus(`Saved ${res.sport_type}: "${res.title}" — ${res.summary}`);
    showIngestReport(res.analysis_text);
    document.getElementById('logText').value = '';
    await refreshAll();
  } catch (e) {
    showIngestStatus(`Error: ${e.message}`, false);
  } finally {
    btn.disabled = false; btn.textContent = 'Analyze & Save Workout';
  }
}

function updateFileLabel() {
  const f = document.getElementById('fileInput').files[0];
  document.getElementById('chosenFile').textContent = f ? `${f.name} (${Math.round(f.size/1024)} KB)` : 'No file selected';
}

async function submitFileWorkout() {
  const f = document.getElementById('fileInput').files[0];
  if (!f) return showIngestStatus('Choose a .gpx or .tcx file first.', false);
  const btn = document.getElementById('logFileBtn');
  btn.disabled = true; btn.textContent = 'Analyzing GPS file…';
  try {
    const buf = await f.arrayBuffer();
    const bytes = new Uint8Array(buf);
    let bin = '';
    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    const res = await api('/api/dashboard/ingest', {
      method: 'POST',
      body: JSON.stringify({ filename: f.name, content_base64: btoa(bin) })
    });
    showIngestStatus(`Saved ${res.sport_type}: "${res.title}" — ${res.summary}`);
    showIngestReport(res.analysis_text);
    await refreshAll();
  } catch (e) {
    showIngestStatus(`Error: ${e.message}`, false);
  } finally {
    btn.disabled = false; btn.textContent = 'Parse & Save GPS File';
  }
}

async function saveProfile() {
  const status = document.getElementById('profStatus');
  const numOrNull = id => { const v = document.getElementById(id).value; return v === '' ? null : Number(v); };
  try {
    await api('/api/dashboard/profile', {
      method: 'POST',
      body: JSON.stringify({
        training_goal: document.getElementById('profGoal').value.trim(),
        max_hr: numOrNull('profMaxHr'),
        resting_hr: numOrNull('profRestHr'),
        lthr: numOrNull('profLthr'),
        bodyweight_kg: numOrNull('profBw'),
        weight_unit: document.getElementById('profWeightUnit').value,
        distance_unit: document.getElementById('profDistUnit').value,
      })
    });
    status.className = 'text-xs text-emerald-300';
    status.textContent = 'Profile saved to PostgreSQL.';
    await loadOverview();
  } catch (e) {
    status.className = 'text-xs text-rose-400';
    status.textContent = `Error: ${e.message}`;
  }
  status.classList.remove('hidden');
}

async function loadInsights() {
  const d = await api('/api/dashboard/insights');
  document.getElementById('readinessBanner').classList.toggle('hidden', !d.low_readiness_active);

  const stalledBox = document.getElementById('stalledBox');
  if (!d.stalled_lifts.length) {
    stalledBox.innerHTML = '<div class="rounded-lg border border-border bg-bg px-3 py-2 text-emerald-300">No stalled lifts detected — keep progressing!</div>';
  } else {
    stalledBox.innerHTML = d.stalled_lifts.map(s => `<div class="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2">
      <div class="font-semibold text-amber-200">${esc(s.exercise_name)} (${s.change_pct}% over ${s.sessions_checked} sessions)</div>
      <div class="text-slate-300 mt-0.5">${esc(s.recommendation)}</div>
    </div>`).join('');
  }

  const gapBox = document.getElementById('freqGapBox');
  if (!d.frequency_gaps.length) {
    gapBox.innerHTML = '<span class="px-2.5 py-1 rounded-full bg-emerald-500/15 text-emerald-300">All core muscles trained 2x+ this week</span>';
  } else {
    gapBox.innerHTML = d.frequency_gaps.map(g => `<span class="px-2.5 py-1 rounded-full bg-rose-500/15 text-rose-300 border border-rose-500/30">${esc(g.muscle)} (${g.sessions_7d}/${g.target_7d}x)</span>`).join('');
  }

  const relBox = document.getElementById('relStrengthBox');
  if (!d.relative_strength.length) {
    relBox.innerHTML = '<div class="text-slate-400">Log your bodyweight in Readiness or Profile to see e1RM / BW ratios.</div>';
  } else {
    relBox.innerHTML = d.relative_strength.map(r => `<div class="flex items-center justify-between rounded-lg border border-border bg-bg px-3 py-1.5">
      <span class="text-slate-200">${esc(r.exercise_name)}</span>
      <span class="font-mono text-accent">${r.ratio_bw.toFixed(2)}x BW <span class="text-slate-500">(${r.best_e1rm_kg} kg)</span></span>
    </div>`).join('');
  }

  const wRows = document.getElementById('nextWeightRows');
  if (!d.next_session_weights.length) {
    wRows.innerHTML = '<tr><td colspan="4" class="py-4 text-center text-slate-400">Log a strength session to unlock load targets.</td></tr>';
  } else {
    wRows.innerHTML = d.next_session_weights.map(w => {
      const cls = w.status === 'progress' ? 'text-emerald-300' : (w.status === 'deload' ? 'text-amber-300' : 'text-blue-300');
      return `<tr title="${esc(w.reason)}">
        <td class="py-2 text-slate-200">${esc(w.exercise_name)}</td>
        <td class="py-2 text-right font-mono text-slate-400">${w.last_weight_kg}x${w.last_reps}</td>
        <td class="py-2 text-right font-mono text-white font-semibold">${w.target_weight_kg} kg</td>
        <td class="py-2 text-right uppercase text-[10px] font-bold ${cls}">${esc(w.status)}</td>
      </tr>`;
    }).join('');
  }
}

async function loadAnalyticsCharts() {
  const d = await api('/api/dashboard/charts/analytics?days=30');
  // Push vs Pull
  const pp = d.push_pull;
  const ppEmpty = document.getElementById('ppEmpty');
  const ppCanvas = document.getElementById('pushPullChart');
  document.getElementById('ppBadge').textContent = pp.ratio !== null ? `${pp.ratio.toFixed(2)} (${pp.status})` : pp.status;
  if (pp.push_kg + pp.pull_kg <= 0) {
    ppEmpty.classList.remove('hidden'); ppCanvas.parentElement.classList.add('hidden');
  } else {
    ppEmpty.classList.add('hidden'); ppCanvas.parentElement.classList.remove('hidden');
    if (pushPullChart) pushPullChart.destroy();
    pushPullChart = new Chart(ppCanvas, {
      type: 'doughnut',
      data: { labels: ['Push (kg)', 'Pull (kg)'], datasets: [{ data: [pp.push_kg, pp.pull_kg], backgroundColor: ['#4f8ff7', '#4ff7a8'], borderWidth: 0 }] },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: 'bottom', labels: { color: '#cbd5e1', font: { size: 11 } } } } }
    });
  }

  // Rep-Range Mix
  const rm = d.rep_range_mix;
  const rmEmpty = document.getElementById('repMixEmpty');
  const rmCanvas = document.getElementById('repMixChart');
  if (!rm.total_sets) {
    rmEmpty.classList.remove('hidden'); rmCanvas.parentElement.classList.add('hidden');
  } else {
    rmEmpty.classList.add('hidden'); rmCanvas.parentElement.classList.remove('hidden');
    if (repMixChart) repMixChart.destroy();
    repMixChart = new Chart(rmCanvas, {
      type: 'doughnut',
      data: {
        labels: ['Strength (1–5)', 'Hypertrophy (6–12)', 'Endurance (13+)'],
        datasets: [{ data: [rm.counts.strength, rm.counts.hypertrophy, rm.counts.endurance], backgroundColor: ['#f59e0b', '#4ff7a8', '#4f8ff7'], borderWidth: 0 }]
      },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: 'bottom', labels: { color: '#cbd5e1', font: { size: 11 } } } } }
    });
  }

  // Running Distance & Pace Trend
  const rt = d.running_trend;
  const rEmpty = document.getElementById('runEmpty');
  const rCanvas = document.getElementById('runChart');
  if (!rt.length) {
    rEmpty.classList.remove('hidden'); rCanvas.parentElement.classList.add('hidden');
  } else {
    rEmpty.classList.add('hidden'); rCanvas.parentElement.classList.remove('hidden');
    if (runChart) runChart.destroy();
    runChart = new Chart(rCanvas, {
      type: 'bar',
      data: {
        labels: rt.map(r => r.date),
        datasets: [
          { label: 'Distance (km)', data: rt.map(r => r.distance_km), backgroundColor: 'rgba(79,143,247,0.65)', yAxisID: 'y' },
          { type: 'line', label: 'Pace (min/km)', data: rt.map(r => r.pace_min_per_km), borderColor: '#f59e0b', backgroundColor: '#f59e0b', tension: 0.3, yAxisID: 'y1' }
        ]
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: { legend: { position: 'bottom', labels: { color: '#cbd5e1', font: { size: 10 } } } },
        scales: {
          x: { ticks: { color: '#94a3b8' }, grid: { color: '#1e2533' } },
          y: { position: 'left', ticks: { color: '#94a3b8' }, grid: { color: '#1e2533' } },
          y1: { position: 'right', reverse: true, ticks: { color: '#f59e0b' }, grid: { display: false } }
        }
      }
    });
  }
}

async function loadReadiness() {
  if (!document.getElementById('rDate').value) {
    document.getElementById('rDate').value = new Date().toISOString().slice(0, 10);
  }
  const d = await api('/api/dashboard/readiness?limit=30');
  const rows = document.getElementById('readinessRows');
  const empty = document.getElementById('readinessEmpty');
  const canvas = document.getElementById('readinessChart');
  if (!d.entries.length) {
    rows.innerHTML = '<tr><td colspan="7" class="py-6 text-center text-slate-400">No entries yet.</td></tr>';
    empty.classList.remove('hidden'); canvas.parentElement.classList.add('hidden');
    return;
  }
  empty.classList.add('hidden'); canvas.parentElement.classList.remove('hidden');
  rows.innerHTML = [...d.entries].reverse().map(e => `<tr>
    <td class="px-5 py-2 text-slate-200">${esc(e.log_date)}</td>
    <td class="px-5 py-2 text-right font-mono text-accent">${e.bodyweight_kg ?? '—'}</td>
    <td class="px-5 py-2 text-right font-mono text-brand">${e.sleep_hours ?? '—'}</td>
    <td class="px-5 py-2 text-right">${e.soreness ?? '—'}</td>
    <td class="px-5 py-2 text-right">${e.energy ?? '—'}</td>
    <td class="px-5 py-2 text-slate-400">${esc(e.notes)}</td>
    <td class="px-5 py-2 text-right"><button onclick="deleteReadiness('${esc(e.log_date)}')" class="text-rose-400 hover:text-rose-300">Delete</button></td>
  </tr>`).join('');
  if (readinessChart) readinessChart.destroy();
  readinessChart = new Chart(canvas, {
    type: 'line',
    data: {
      labels: d.entries.map(e => e.log_date),
      datasets: [
        { label: 'Bodyweight (kg)', data: d.entries.map(e => e.bodyweight_kg), borderColor: '#4ff7a8', spanGaps: true, yAxisID: 'y' },
        { label: 'Sleep (hrs)', data: d.entries.map(e => e.sleep_hours), borderColor: '#4f8ff7', spanGaps: true, yAxisID: 'y1' }
      ]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { position: 'bottom', labels: { color: '#cbd5e1', font: { size: 11 } } } },
      scales: {
        x: { ticks: { color: '#94a3b8' }, grid: { color: '#1e2533' } },
        y: { position: 'left', ticks: { color: '#4ff7a8' }, grid: { color: '#1e2533' } },
        y1: { position: 'right', ticks: { color: '#4f8ff7' }, grid: { display: false } }
      }
    }
  });
}

async function saveReadiness() {
  const status = document.getElementById('rStatus');
  const numOrNull = id => { const v = document.getElementById(id).value; return v === '' ? null : Number(v); };
  try {
    await api('/api/dashboard/readiness', {
      method: 'POST',
      body: JSON.stringify({
        log_date: document.getElementById('rDate').value,
        bodyweight_kg: numOrNull('rBw'),
        sleep_hours: numOrNull('rSleep'),
        soreness: numOrNull('rSore'),
        energy: numOrNull('rEnergy'),
        notes: document.getElementById('rNotes').value.trim(),
      })
    });
    status.className = 'text-xs text-emerald-300';
    status.textContent = 'Readiness saved & relative strength updated.';
    await Promise.all([loadReadiness(), loadInsights(), loadOverview()]);
  } catch (e) {
    status.className = 'text-xs text-rose-400';
    status.textContent = `Error: ${e.message}`;
  }
  status.classList.remove('hidden');
}

async function deleteReadiness(dt) {
  await api(`/api/dashboard/readiness?date=${encodeURIComponent(dt)}`, { method: 'DELETE' });
  await Promise.all([loadReadiness(), loadInsights()]);
}

async function loadMuscles() {
  const d = await api('/api/dashboard/muscles');
  document.getElementById('allowedGroupsHint').textContent = d.allowed_groups.join(', ');
  const rows = document.getElementById('muscleMapRows');
  const empty = document.getElementById('muscleMapEmpty');
  if (!d.mappings.length) {
    rows.innerHTML = ''; empty.classList.remove('hidden'); return;
  }
  empty.classList.add('hidden');
  rows.innerHTML = d.mappings.map(m => {
    const badge = m.source === 'manual' ? 'bg-emerald-500/15 text-emerald-300' : 'bg-blue-500/15 text-blue-300';
    const prim = m.primary_groups.join(', ');
    const sec = m.secondary_groups.join(', ');
    return `<tr>
      <td class="px-5 py-2.5 text-white font-medium">${esc(m.display_name)}</td>
      <td class="px-5 py-2.5 text-slate-200">${esc(prim)}</td>
      <td class="px-5 py-2.5 text-slate-400">${esc(sec || '—')}</td>
      <td class="px-5 py-2.5"><span class="px-2 py-0.5 rounded-full text-[10px] font-bold ${badge}">${esc(m.source)}</span></td>
      <td class="px-5 py-2.5 text-right"><button onclick="prefillMuscle(${esc(JSON.stringify(m.display_name))}, ${esc(JSON.stringify(prim))}, ${esc(JSON.stringify(sec))})" class="text-brand hover:underline">Edit</button></td>
    </tr>`;
  }).join('');
}

function prefillMuscle(name, prim, sec) {
  document.getElementById('mName').value = name;
  document.getElementById('mPrimary').value = prim;
  document.getElementById('mSecondary').value = sec;
  document.getElementById('mName').focus();
}

async function saveMuscleOverride() {
  const status = document.getElementById('mStatus');
  const splitList = id => document.getElementById(id).value.split(',').map(s => s.trim().toLowerCase()).filter(Boolean);
  try {
    await api('/api/dashboard/muscles', {
      method: 'POST',
      body: JSON.stringify({
        display_name: document.getElementById('mName').value.trim(),
        primary_groups: splitList('mPrimary'),
        secondary_groups: splitList('mSecondary'),
      })
    });
    status.className = 'text-xs text-emerald-300';
    status.textContent = 'Manual override saved (protected from LLM overwrites).';
    await loadMuscles();
  } catch (e) {
    status.className = 'text-xs text-rose-400';
    status.textContent = `Error: ${e.message}`;
  }
  status.classList.remove('hidden');
}

async function refreshAll() {
  await Promise.all([
    loadOverview(),
    loadVolumeChart(),
    loadExercisesAndE1rm(),
    loadMuscleChart(),
    loadHeatmap(),
    loadAnalyticsCharts(),
    loadInsights(),
    loadHistory(),
    loadPrs(),
  ]);
}

refreshAll().catch(() => {});
</script>
</body>
</html>
"""
