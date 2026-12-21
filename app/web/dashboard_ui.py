"""Responsive tactical dark-mode HUD frontend for the VayuFit web dashboard.

Served directly from `api/index.py` with zero build step (Tailwind CSS CDN,
Chart.js 4, Lucide Icons, Inter & JetBrains Mono) and wired end-to-end to the
live `/api/dashboard/*` PostgreSQL + Upstash Redis + Gemini endpoints.
"""
from __future__ import annotations

DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="en" class="dark">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <title>VayuFit — Hybrid Performance Telemetry</title>

  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap" rel="stylesheet" />

  <script src="https://cdn.tailwindcss.com"></script>
  <script>
    tailwind.config = {
      darkMode: 'class',
      theme: {
        extend: {
          fontFamily: {
            sans: ['Inter', 'system-ui', 'sans-serif'],
            mono: ['JetBrains Mono', 'ui-monospace', 'monospace'],
          },
          colors: {
            canvas: '#0A0A0A',
            surface: '#121212',
            elevated: '#1A1A1A',
            hairline: '#262626',
            txtPrimary: '#F5F5F5',
            txtSecondary: '#A3A3A3',
            txtMuted: '#666666',
            lime: '#C8FF00',
            amberWarn: '#F59E0B',
            danger: '#EF4444',
          }
        }
      }
    };
  </script>

  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.4/dist/chart.umd.min.js"></script>
  <script src="https://unpkg.com/lucide@latest/dist/umd/lucide.min.js"></script>

  <style>
    * { box-sizing: border-box; }
    html, body {
      margin: 0;
      padding: 0;
      background-color: #0A0A0A;
      color: #F5F5F5;
      font-family: 'Inter', system-ui, sans-serif;
      -webkit-font-smoothing: antialiased;
    }
    body {
      background-image:
        linear-gradient(to right, rgba(255,255,255,0.025) 1px, transparent 1px),
        linear-gradient(to bottom, rgba(255,255,255,0.025) 1px, transparent 1px);
      background-size: 32px 32px;
    }
    .tabular-nums { font-variant-numeric: tabular-nums; }
    .card {
      background: #121212;
      border: 1px solid #262626;
      border-radius: 10px;
    }
    .kpi-card {
      position: relative;
      background: #121212;
      border: 1px solid #262626;
      border-radius: 10px;
      transition: border-color 0.2s ease, transform 0.2s ease;
    }
    .kpi-card:hover {
      border-color: rgba(200, 255, 0, 0.35);
      transform: translateY(-1px);
    }
    .kpi-card::before, .kpi-card::after {
      content: '';
      position: absolute;
      width: 8px;
      height: 8px;
      pointer-events: none;
    }
    .kpi-card::before {
      top: -1px; left: -1px;
      border-top: 2px solid rgba(200, 255, 0, 0.55);
      border-left: 2px solid rgba(200, 255, 0, 0.55);
      border-top-left-radius: 10px;
    }
    .kpi-card::after {
      bottom: -1px; right: -1px;
      border-bottom: 2px solid rgba(200, 255, 0, 0.55);
      border-right: 2px solid rgba(200, 255, 0, 0.55);
      border-bottom-right-radius: 10px;
    }
    .xp-glow { box-shadow: 0 0 10px rgba(200, 255, 0, 0.35); }
    .hud-pulse { animation: hudPulse 2s ease-in-out infinite; }
    @keyframes hudPulse {
      0%, 100% { opacity: 1; box-shadow: 0 0 0 0 rgba(200, 255, 0, 0.5); }
      50% { opacity: 0.7; box-shadow: 0 0 0 4px rgba(200, 255, 0, 0); }
    }
    .muscle-part {
      cursor: pointer;
      transition: fill 0.18s ease, stroke 0.18s ease, filter 0.18s ease;
    }
    .muscle-part:hover { stroke: #C8FF00; stroke-width: 1.8; }
    .muscle-part.selected {
      stroke: #C8FF00 !important;
      stroke-width: 2.2 !important;
      filter: drop-shadow(0 0 6px rgba(200, 255, 0, 0.45));
    }
    ::-webkit-scrollbar { width: 6px; height: 6px; }
    ::-webkit-scrollbar-track { background: #0A0A0A; }
    ::-webkit-scrollbar-thumb { background: #2A2A2A; border-radius: 3px; }
    ::-webkit-scrollbar-thumb:hover { background: #3D3D3D; }
    @keyframes xpFloat {
      0% { transform: translateY(6px); opacity: 0; }
      15% { transform: translateY(0); opacity: 1; }
      85% { transform: translateY(-4px); opacity: 1; }
      100% { transform: translateY(-10px); opacity: 0; }
    }
    .xp-toast { animation: xpFloat 2.6s ease forwards; }
    .pb-safe { padding-bottom: max(0.5rem, env(safe-area-inset-bottom)); }
    @media (max-width: 639px) {
      .modal-sheet { align-items: flex-end !important; padding: 0 !important; }
      .modal-sheet > .card {
        border-bottom-left-radius: 0 !important;
        border-bottom-right-radius: 0 !important;
        border-top-left-radius: 14px !important;
        border-top-right-radius: 14px !important;
        max-height: 90vh !important;
        width: 100% !important;
        max-width: 100% !important;
      }
    }
    body.preview-mobile { background: #050505; background-image: none; }
    body.preview-mobile #sidebar { display: none !important; }
    body.preview-mobile #mainShell {
      padding-left: 0 !important;
      max-width: 412px;
      margin: 16px auto 88px auto;
      min-height: calc(100vh - 32px);
      border: 1px solid #2A2A2A;
      border-radius: 28px;
      overflow-x: hidden;
      background: #0A0A0A;
      box-shadow: 0 24px 80px rgba(0, 0, 0, 0.75);
    }
    body.preview-mobile #mobileBottomNav {
      display: flex !important;
      max-width: 412px;
      left: 50%;
      transform: translateX(-50%);
      border-left: 1px solid #2A2A2A;
      border-right: 1px solid #2A2A2A;
      border-bottom: 1px solid #2A2A2A;
      border-bottom-left-radius: 28px;
      border-bottom-right-radius: 28px;
    }
    body.preview-mobile #mobHudStrip { display: flex !important; }
    body.preview-mobile #desktopHud { display: none !important; }
    body.preview-mobile header { padding-left: 12px !important; padding-right: 12px !important; gap: 8px !important; }
    body.preview-mobile .range-btn,
    body.preview-mobile header .xl\:flex,
    body.preview-mobile #viewportToggle span,
    body.preview-mobile header button[onclick="openGuide()"] { display: none !important; }
    body.preview-mobile .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)) !important; }
    body.preview-mobile .lg\:grid-cols-12,
    body.preview-mobile .lg\:grid-cols-2,
    body.preview-mobile .md\:grid-cols-2,
    body.preview-mobile .md\:grid-cols-3 { grid-template-columns: minmax(0, 1fr) !important; }
    body.preview-mobile .lg\:col-span-6,
    body.preview-mobile .lg\:col-span-7,
    body.preview-mobile .lg\:col-span-5 { grid-column: 1 / -1 !important; }
    body.preview-mobile .grid-cols-2 { grid-template-columns: repeat(2, minmax(0, 1fr)) !important; }
    body.preview-mobile svg.w-32 { width: 112px !important; max-width: 100%; }
    body.preview-mobile main { padding: 12px !important; }
    body.preview-mobile .min-h-\[260px\] { min-height: 220px !important; }
    body.preview-mobile .modal-sheet { align-items: flex-end !important; padding: 0 !important; }
    body.preview-mobile .modal-sheet > .card {
      max-width: 412px !important;
      width: 100% !important;
      margin: 0 auto 16px auto !important;
      border-radius: 20px !important;
      max-height: 85vh !important;
      overflow-y: auto !important;
    }
    body.preview-mobile #workoutsTableCard { display: none !important; }
    body.preview-mobile #workoutsMobileList { display: block !important; }
  </style>
</head>
<body class="bg-canvas text-txtPrimary min-h-screen">

  <!-- ==================== SIDEBAR ==================== -->
  <aside id="sidebar" class="hidden md:flex fixed top-0 left-0 bottom-0 h-screen w-[220px] flex-col bg-surface border-r border-hairline z-30">
    <div class="h-16 px-4 flex items-center justify-between border-b border-hairline shrink-0">
      <div class="flex items-center gap-2.5 min-w-0">
        <div class="w-9 h-9 rounded-lg bg-canvas border border-lime/40 flex items-center justify-center shrink-0 shadow-[0_0_14px_rgba(200,255,0,0.18)]">
          <svg class="w-5 h-5 text-lime" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
            <polyline points="2 12 6 12 9 4 13 20 16 12 22 12"></polyline>
          </svg>
        </div>
        <div class="leading-tight min-w-0">
          <div class="font-bold text-[15px] tracking-tight flex items-center gap-1.5">
            <span class="text-txtPrimary">Vayu</span><span class="text-lime">Fit</span>
          </div>
          <div class="font-mono text-[9px] uppercase tracking-[0.14em] text-txtMuted flex items-center gap-1">
            <span class="w-1.5 h-1.5 rounded-full bg-lime hud-pulse"></span>
            pacepilot-ai
          </div>
        </div>
      </div>
    </div>

    <div class="p-3 shrink-0">
      <button onclick="openCmdPalette()" class="w-full flex items-center justify-between px-3 py-2 rounded-md bg-canvas border border-hairline text-xs text-txtMuted hover:border-lime/40 hover:text-txtSecondary transition">
        <span class="flex items-center gap-2"><i data-lucide="search" class="w-3.5 h-3.5"></i>Search...</span>
        <kbd class="font-mono text-[10px] px-1.5 py-0.5 rounded bg-elevated border border-hairline text-txtSecondary">⌘K</kbd>
      </button>
    </div>

    <nav class="flex-1 overflow-y-auto px-2.5 space-y-0.5">
      <button data-tab="overview" class="nav-item w-full flex items-center gap-2.5 px-3 py-2.5 rounded-md text-xs font-medium transition">
        <i data-lucide="layout-grid" class="w-4 h-4 shrink-0"></i><span class="flex-1 text-left">HUD Overview</span>
      </button>
      <button data-tab="workouts" class="nav-item w-full flex items-center gap-2.5 px-3 py-2.5 rounded-md text-xs font-medium transition">
        <i data-lucide="dumbbell" class="w-4 h-4 shrink-0"></i><span class="flex-1 text-left">Activity Log</span>
      </button>
      <button data-tab="prs" class="nav-item w-full flex items-center gap-2.5 px-3 py-2.5 rounded-md text-xs font-medium transition">
        <i data-lucide="trophy" class="w-4 h-4 shrink-0"></i><span class="flex-1 text-left">Trophy Room</span>
      </button>
      <button data-tab="log" class="nav-item w-full flex items-center gap-2.5 px-3 py-2.5 rounded-md text-xs font-medium transition">
        <i data-lucide="plus-circle" class="w-4 h-4 shrink-0"></i><span class="flex-1 text-left">+ Mission Log</span>
      </button>
      <button data-tab="chat" class="nav-item w-full flex items-center gap-2.5 px-3 py-2.5 rounded-md text-xs font-medium transition">
        <i data-lucide="terminal" class="w-4 h-4 shrink-0"></i><span class="flex-1 text-left">AI Coach</span>
      </button>
      <button data-tab="readiness" class="nav-item w-full flex items-center gap-2.5 px-3 py-2.5 rounded-md text-xs font-medium transition">
        <i data-lucide="heart-pulse" class="w-4 h-4 shrink-0"></i><span class="flex-1 text-left">Stamina &amp; Sleep</span>
      </button>
      <button data-tab="muscles" class="nav-item w-full flex items-center gap-2.5 px-3 py-2.5 rounded-md text-xs font-medium transition">
        <i data-lucide="layers" class="w-4 h-4 shrink-0"></i><span class="flex-1 text-left">Muscle Loadout</span>
      </button>
      <button data-tab="profile" class="nav-item w-full flex items-center gap-2.5 px-3 py-2.5 rounded-md text-xs font-medium transition">
        <i data-lucide="sliders-horizontal" class="w-4 h-4 shrink-0"></i><span class="flex-1 text-left">Athlete Sheet</span>
      </button>
    </nav>

    <div class="p-3 border-t border-hairline shrink-0">
      <div class="flex items-center justify-between text-[10px] font-mono text-txtMuted">
        <span id="connStatus" class="flex items-center gap-1.5">
          <span class="w-1.5 h-1.5 rounded-full bg-amberWarn"></span>CONNECTING
        </span>
        <span>__BOT_HANDLE__</span>
      </div>
    </div>
  </aside>

  <!-- ==================== MAIN SHELL ==================== -->
  <div id="mainShell" class="md:pl-[220px] min-h-screen flex flex-col pb-20 md:pb-8 transition-all duration-200">
    <header class="sticky top-0 z-20 h-16 px-4 md:px-6 bg-canvas/90 backdrop-blur border-b border-hairline flex items-center justify-between gap-3">
      <div class="flex items-center gap-3 min-w-0">
        <h1 id="pageTitle" class="text-sm md:text-base font-semibold tracking-tight truncate">HUD Overview</h1>
        <div id="desktopHud" class="hidden lg:flex items-center gap-3 pl-3 ml-1 border-l border-hairline">
          <div class="flex items-center gap-2 font-mono text-[10px]">
            <span class="w-1.5 h-1.5 rounded-full bg-lime hud-pulse"></span>
            <span id="hudLevel" class="text-lime font-semibold tracking-wider">LVL 1</span>
            <span id="hudGoalTag" class="text-txtMuted truncate max-w-[140px]">HYBRID ATHLETE</span>
          </div>
          <div class="w-28 h-1.5 rounded-sm bg-elevated overflow-hidden border border-hairline">
            <div id="hudXpBar" class="h-full bg-lime xp-glow transition-all duration-300" style="width: 0%"></div>
          </div>
          <span id="hudXpText" class="font-mono text-[10px] text-txtMuted tabular-nums">0 / 500 XP</span>
          <span id="hudStreak" class="font-mono text-[9px] uppercase tracking-wider px-2 py-0.5 rounded border border-lime/35 bg-lime/10 text-lime tabular-nums">0D STREAK</span>
        </div>
      </div>

      <div class="flex items-center gap-2 shrink-0">
        <div class="hidden xl:flex items-center gap-0.5 p-0.5 rounded-md bg-surface border border-hairline">
          <button data-range="7" class="range-btn px-2 py-1 rounded text-[11px] font-mono text-txtMuted hover:text-txtPrimary">7d</button>
          <button data-range="30" class="range-btn px-2 py-1 rounded text-[11px] font-mono bg-elevated text-lime border border-lime/30">30d</button>
          <button data-range="90" class="range-btn px-2 py-1 rounded text-[11px] font-mono text-txtMuted hover:text-txtPrimary">90d</button>
          <button data-range="365" class="range-btn px-2 py-1 rounded text-[11px] font-mono text-txtMuted hover:text-txtPrimary">All</button>
        </div>

        <div id="viewportToggle" class="hidden sm:flex items-center gap-0.5 p-0.5 rounded-md bg-canvas border border-hairline">
          <button id="viewBtnDesktop" onclick="setViewportMode('desktop')" title="Desktop View" class="px-2 py-1 rounded text-[11px] font-mono bg-lime/15 text-lime border border-lime/40 flex items-center gap-1">
            <i data-lucide="monitor" class="w-3.5 h-3.5"></i><span class="hidden xl:inline">Desktop</span>
          </button>
          <button id="viewBtnMobile" onclick="setViewportMode('mobile')" title="Mobile View" class="px-2 py-1 rounded text-[11px] font-mono text-txtMuted hover:text-txtPrimary flex items-center gap-1">
            <i data-lucide="smartphone" class="w-3.5 h-3.5"></i><span class="hidden xl:inline">Mobile</span>
          </button>
        </div>

        <button onclick="openGuide()" class="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md bg-surface border border-hairline text-xs font-mono text-txtSecondary hover:border-lime/40 hover:text-lime transition">
          <i data-lucide="help-circle" class="w-3.5 h-3.5"></i>Guide
        </button>

        <button onclick="switchTab('log')" class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-lime text-canvas text-xs font-semibold hover:brightness-110 transition shadow-[0_0_12px_rgba(200,255,0,0.22)]">
          <i data-lucide="plus" class="w-3.5 h-3.5 stroke-[2.5]"></i><span>Log</span>
        </button>
      </div>
    </header>

    <main class="flex-1 p-4 md:p-6 space-y-4 w-full max-w-[1440px] mx-auto">

      <!-- ==================== TAB 1: OVERVIEW ==================== -->
      <section id="tab-overview" class="tab-view space-y-4">
        <div id="mobHudStrip" class="lg:hidden card p-3 flex items-center justify-between gap-3">
          <div class="flex-1 min-w-0">
            <div class="flex items-center gap-2 font-mono text-[10px] leading-none">
              <span class="w-1.5 h-1.5 rounded-full bg-lime hud-pulse"></span>
              <span id="mobHudLevel" class="text-lime font-semibold tracking-wider">LVL 1</span>
              <span class="text-txtMuted">·</span>
              <span id="mobHudXpText" class="text-txtMuted tabular-nums truncate">0 / 500 XP</span>
            </div>
            <div class="w-full h-1.5 rounded-sm bg-elevated overflow-hidden border border-hairline mt-1.5">
              <div id="mobHudXpBar" class="h-full bg-lime xp-glow transition-all duration-300" style="width: 0%"></div>
            </div>
          </div>
          <span id="mobHudStreak" class="font-mono text-[9px] uppercase tracking-wider px-2 py-1 rounded-sm border border-lime/40 bg-lime/10 text-lime tabular-nums shrink-0">0D STREAK</span>
        </div>

        <div id="lowReadinessBanner" class="hidden card p-3.5 border-danger/40 bg-danger/[0.06] flex flex-wrap items-center justify-between gap-3">
          <div class="flex items-center gap-2.5 text-xs">
            <i data-lucide="alert-triangle" class="w-4 h-4 text-danger shrink-0"></i>
            <span><strong class="text-danger font-mono uppercase">Low Readiness Active:</strong> Target loads reduced ~8% — prioritize recovery today.</span>
          </div>
          <button onclick="switchTab('readiness')" class="font-mono text-[11px] text-lime hover:underline">Log Stamina →</button>
        </div>

        <div class="kpi-grid grid grid-cols-2 lg:grid-cols-4 gap-3 md:gap-4">
          <div class="kpi-card p-4">
            <div class="flex items-center justify-between text-[10px] font-mono uppercase tracking-wider text-txtMuted">
              <span>7d Volume</span><i data-lucide="dumbbell" class="w-3.5 h-3.5 text-lime"></i>
            </div>
            <div id="kpiVolume" class="text-xl md:text-2xl font-bold font-mono tabular-nums mt-2">—</div>
            <div class="text-[11px] text-txtMuted mt-1 font-mono">Trailing 7-day load</div>
          </div>
          <div class="kpi-card p-4">
            <div class="flex items-center justify-between text-[10px] font-mono uppercase tracking-wider text-txtMuted">
              <span>7d Distance</span><i data-lucide="footprints" class="w-3.5 h-3.5 text-lime"></i>
            </div>
            <div id="kpiDistance" class="text-xl md:text-2xl font-bold font-mono tabular-nums mt-2">—</div>
            <div class="text-[11px] text-txtMuted mt-1 font-mono">Aerobic endurance</div>
          </div>
          <div class="kpi-card p-4">
            <div class="flex items-center justify-between text-[10px] font-mono uppercase tracking-wider text-txtMuted">
              <span>Sessions (7d)</span><i data-lucide="activity" class="w-3.5 h-3.5 text-lime"></i>
            </div>
            <div id="kpiSessions" class="text-xl md:text-2xl font-bold font-mono tabular-nums mt-2">—</div>
            <div id="kpiTotalActs" class="text-[11px] text-txtMuted mt-1 font-mono">All-time: —</div>
          </div>
          <div class="kpi-card p-4">
            <div class="flex items-center justify-between text-[10px] font-mono uppercase tracking-wider text-txtMuted">
              <span>Total PRs</span><i data-lucide="trophy" class="w-3.5 h-3.5 text-lime"></i>
            </div>
            <div id="kpiPrs" class="text-xl md:text-2xl font-bold font-mono tabular-nums mt-2">—</div>
            <div class="text-[11px] text-txtMuted mt-1 font-mono">Lifetime milestones</div>
          </div>
        </div>

        <div class="w-full p-1 rounded-lg bg-surface border border-hairline flex items-center gap-1">
          <button data-subview="summary" onclick="switchOverviewSub('summary')" class="subview-btn flex-1 py-2 px-2 rounded-md font-mono text-[10px] sm:text-[11px] uppercase tracking-wider transition bg-elevated text-lime border border-lime/40">Summary &amp; Map</button>
          <button data-subview="analytics" onclick="switchOverviewSub('analytics')" class="subview-btn flex-1 py-2 px-2 rounded-md font-mono text-[10px] sm:text-[11px] uppercase tracking-wider transition text-txtMuted hover:text-txtPrimary border border-transparent">Analytics &amp; Charts</button>
          <button data-subview="quests" onclick="switchOverviewSub('quests')" class="subview-btn flex-1 py-2 px-2 rounded-md font-mono text-[10px] sm:text-[11px] uppercase tracking-wider transition text-txtMuted hover:text-txtPrimary border border-transparent">Quests &amp; Directives</button>
        </div>

        <!-- SUBVIEW 1: SUMMARY & MUSCLE MAP -->
        <div id="subview-summary" class="subview-pane space-y-4">
          <div class="grid grid-cols-1 lg:grid-cols-12 gap-4">
            <div class="lg:col-span-6 card p-4 flex flex-col justify-between gap-4">
              <div class="flex items-start justify-between gap-2">
                <div>
                  <h2 class="text-sm font-semibold">Muscle Exposure Map</h2>
                  <p class="text-xs text-txtMuted">Click any region or pill below to inspect volume &amp; filter workouts</p>
                </div>
                <span id="muscleRangeLabel" class="font-mono text-[10px] px-2 py-0.5 rounded bg-elevated border border-hairline text-txtSecondary">30d</span>
              </div>

              <div class="grid grid-cols-2 gap-4 items-center justify-items-center py-2">
                <div class="flex flex-col items-center">
                  <span class="font-mono text-[10px] tracking-[0.2em] text-txtMuted mb-2">FRONT</span>
                  <svg viewBox="0 0 140 240" class="w-32 sm:w-36 h-auto">
                    <circle cx="70" cy="22" r="13" fill="#1A1A1A" stroke="#333" stroke-width="1.2"/>
                    <rect x="64" y="35" width="12" height="10" rx="3" fill="#1A1A1A" stroke="#333"/>
                    <circle class="muscle-part" data-muscle="shoulders" cx="40" cy="56" r="11" fill="#2A2A2A" stroke="#3A3A3A"/>
                    <circle class="muscle-part" data-muscle="shoulders" cx="100" cy="56" r="11" fill="#2A2A2A" stroke="#3A3A3A"/>
                    <path class="muscle-part" data-muscle="chest" d="M48 48 L68 48 L68 78 L46 74 Z" fill="#2A2A2A" stroke="#3A3A3A"/>
                    <path class="muscle-part" data-muscle="chest" d="M72 48 L92 48 L94 74 L72 78 Z" fill="#2A2A2A" stroke="#3A3A3A"/>
                    <rect class="muscle-part" data-muscle="biceps" x="28" y="68" width="11" height="30" rx="4" fill="#2A2A2A" stroke="#3A3A3A"/>
                    <rect class="muscle-part" data-muscle="biceps" x="101" y="68" width="11" height="30" rx="4" fill="#2A2A2A" stroke="#3A3A3A"/>
                    <rect class="muscle-part" data-muscle="forearms" x="24" y="102" width="10" height="28" rx="4" fill="#1F1F1F" stroke="#333"/>
                    <rect class="muscle-part" data-muscle="forearms" x="106" y="102" width="10" height="28" rx="4" fill="#1F1F1F" stroke="#333"/>
                    <rect class="muscle-part" data-muscle="core" x="52" y="80" width="36" height="44" rx="5" fill="#2A2A2A" stroke="#3A3A3A"/>
                    <path class="muscle-part" data-muscle="quads" d="M49 128 L68 128 L66 184 L51 184 Z" fill="#2A2A2A" stroke="#3A3A3A"/>
                    <path class="muscle-part" data-muscle="quads" d="M72 128 L91 128 L89 184 L74 184 Z" fill="#2A2A2A" stroke="#3A3A3A"/>
                    <rect class="muscle-part" data-muscle="calves" x="51" y="190" width="12" height="34" rx="4" fill="#2A2A2A" stroke="#3A3A3A"/>
                    <rect class="muscle-part" data-muscle="calves" x="77" y="190" width="12" height="34" rx="4" fill="#2A2A2A" stroke="#3A3A3A"/>
                  </svg>
                </div>

                <div class="flex flex-col items-center">
                  <span class="font-mono text-[10px] tracking-[0.2em] text-txtMuted mb-2">BACK</span>
                  <svg viewBox="0 0 140 240" class="w-32 sm:w-36 h-auto">
                    <circle cx="70" cy="22" r="13" fill="#1A1A1A" stroke="#333" stroke-width="1.2"/>
                    <rect x="64" y="35" width="12" height="10" rx="3" fill="#1A1A1A" stroke="#333"/>
                    <circle class="muscle-part" data-muscle="shoulders" cx="40" cy="56" r="11" fill="#2A2A2A" stroke="#3A3A3A"/>
                    <circle class="muscle-part" data-muscle="shoulders" cx="100" cy="56" r="11" fill="#2A2A2A" stroke="#3A3A3A"/>
                    <path class="muscle-part" data-muscle="back" d="M48 48 L92 48 L94 78 L70 96 L46 78 Z" fill="#2A2A2A" stroke="#3A3A3A"/>
                    <path class="muscle-part" data-muscle="back" d="M48 80 L68 98 L68 122 L51 114 Z" fill="#2A2A2A" stroke="#3A3A3A"/>
                    <path class="muscle-part" data-muscle="back" d="M92 80 L72 98 L72 122 L89 114 Z" fill="#2A2A2A" stroke="#3A3A3A"/>
                    <rect class="muscle-part" data-muscle="triceps" x="28" y="68" width="11" height="30" rx="4" fill="#2A2A2A" stroke="#3A3A3A"/>
                    <rect class="muscle-part" data-muscle="triceps" x="101" y="68" width="11" height="30" rx="4" fill="#2A2A2A" stroke="#3A3A3A"/>
                    <path class="muscle-part" data-muscle="glutes" d="M50 122 L69 122 L69 144 L54 146 L48 136 Z" fill="#2A2A2A" stroke="#3A3A3A"/>
                    <path class="muscle-part" data-muscle="glutes" d="M71 122 L90 122 L92 136 L86 146 L71 144 Z" fill="#2A2A2A" stroke="#3A3A3A"/>
                    <rect class="muscle-part" data-muscle="hamstrings" x="51" y="150" width="16" height="34" rx="4" fill="#2A2A2A" stroke="#3A3A3A"/>
                    <rect class="muscle-part" data-muscle="hamstrings" x="73" y="150" width="16" height="34" rx="4" fill="#2A2A2A" stroke="#3A3A3A"/>
                    <rect class="muscle-part" data-muscle="calves" x="51" y="190" width="12" height="34" rx="4" fill="#2A2A2A" stroke="#3A3A3A"/>
                    <rect class="muscle-part" data-muscle="calves" x="77" y="190" width="12" height="34" rx="4" fill="#2A2A2A" stroke="#3A3A3A"/>
                  </svg>
                </div>
              </div>

              <div id="muscleTelemetry" class="p-3 rounded-md bg-canvas border border-hairline flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div class="text-xs font-semibold">Select a muscle group</div>
                  <div class="text-[11px] text-txtMuted">Live volume color-coding from PostgreSQL.</div>
                </div>
              </div>

              <div class="space-y-2">
                <div id="musclePills" class="flex flex-wrap gap-1.5"></div>
                <div class="flex items-center justify-between font-mono text-[10px] text-txtMuted pt-1">
                  <span>Color = relative volume</span>
                  <span class="flex items-center gap-1">
                    Low
                    <span class="w-2.5 h-2.5 rounded-sm bg-[#242424] border border-hairline inline-block"></span>
                    <span class="w-2.5 h-2.5 rounded-sm bg-[#4A5518] inline-block"></span>
                    <span class="w-2.5 h-2.5 rounded-sm bg-[#84A80C] inline-block"></span>
                    <span class="w-2.5 h-2.5 rounded-sm bg-[#C8FF00] inline-block"></span>
                    High
                  </span>
                </div>
              </div>
            </div>

            <div class="lg:col-span-6 card p-4 flex flex-col">
              <div class="flex items-center justify-between mb-3">
                <div>
                  <h2 class="text-sm font-semibold">Volume Trend</h2>
                  <p class="text-xs text-txtMuted">Session tonnage load (kg)</p>
                </div>
                <span class="font-mono text-[10px] uppercase tracking-wider px-2 py-0.5 rounded bg-elevated border border-hairline text-txtSecondary">Strength</span>
              </div>
              <div class="flex-1 min-h-[260px] relative">
                <canvas id="chartVolume"></canvas>
              </div>
            </div>
          </div>

          <div class="card p-4 space-y-3">
            <div class="flex items-center justify-between gap-2">
              <div>
                <h2 class="text-sm font-semibold">12-Week Consistency</h2>
                <p class="text-xs text-txtMuted">Daily lifting + running density · Click any day to inspect or log</p>
              </div>
              <div class="flex items-center gap-1.5 font-mono text-[10px] text-txtMuted shrink-0">
                <span>Less</span>
                <span class="w-2.5 h-2.5 rounded-sm bg-[#1A1A1A] border border-hairline"></span>
                <span class="w-2.5 h-2.5 rounded-sm bg-[#435210]"></span>
                <span class="w-2.5 h-2.5 rounded-sm bg-[#86AA0A]"></span>
                <span class="w-2.5 h-2.5 rounded-sm bg-[#C8FF00]"></span>
                <span>More</span>
              </div>
            </div>
            <div class="overflow-x-auto">
              <div id="heatmapGrid" class="grid grid-cols-12 gap-1.5 min-w-[420px] w-full"></div>
            </div>
          </div>
        </div>

        <!-- SUBVIEW 2: ANALYTICS & CHARTS -->
        <div id="subview-analytics" class="subview-pane hidden space-y-4">
          <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div class="card p-4 space-y-3">
              <div class="flex items-center justify-between gap-2">
                <div>
                  <h2 class="text-sm font-semibold">Estimated 1RM Trend</h2>
                  <p class="text-xs text-txtMuted">Pure-Python Epley progression</p>
                </div>
                <select id="e1rmSelect" onchange="loadE1rmChart()" class="bg-canvas border border-hairline rounded-md px-2.5 py-1.5 text-xs font-mono text-txtPrimary focus:outline-none focus:border-lime">
                  <option value="">No exercises yet</option>
                </select>
              </div>
              <div class="h-56 relative"><canvas id="chartE1rm"></canvas></div>
            </div>

            <div class="card p-4 space-y-3">
              <div>
                <h2 class="text-sm font-semibold">Muscle Volume Distribution</h2>
                <p class="text-xs text-txtMuted">Tonnage by group (selected window)</p>
              </div>
              <div class="h-56 relative"><canvas id="chartMuscles"></canvas></div>
            </div>
          </div>

          <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div class="card p-4 space-y-2">
              <div class="flex items-center justify-between gap-2">
                <h2 class="text-sm font-semibold">Push vs Pull</h2>
                <span id="ppBadge" class="font-mono text-[10px] px-2 py-0.5 rounded bg-elevated border border-hairline text-lime">—</span>
              </div>
              <p class="text-xs text-txtMuted">Structural balance ratio</p>
              <div class="h-44 relative"><canvas id="chartPushPull"></canvas></div>
            </div>
            <div class="card p-4 space-y-2">
              <h2 class="text-sm font-semibold">Rep-Range Mix</h2>
              <p class="text-xs text-txtMuted">Strength / Hypertrophy / Endurance</p>
              <div class="h-44 relative"><canvas id="chartRepMix"></canvas></div>
            </div>
            <div class="card p-4 space-y-2">
              <h2 class="text-sm font-semibold">Running Distance &amp; Pace</h2>
              <p class="text-xs text-txtMuted">km vs min/km dual-axis</p>
              <div class="h-44 relative"><canvas id="chartRunning"></canvas></div>
            </div>
          </div>
        </div>

        <!-- SUBVIEW 3: QUESTS & DIRECTIVES -->
        <div id="subview-quests" class="subview-pane hidden space-y-4">
          <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div class="card p-4 space-y-3">
              <div class="flex items-center justify-between">
                <div>
                  <h2 class="text-sm font-semibold">Boss Lifts &amp; Next Targets</h2>
                  <p class="text-xs text-txtMuted">Deterministic progressive overload weights</p>
                </div>
                <span class="font-mono text-[10px] uppercase px-2 py-0.5 rounded bg-lime/10 border border-lime/30 text-lime">Next Session</span>
              </div>
              <div id="stalledBox" class="space-y-2"></div>
              <div id="nextWeightsList" class="space-y-2"></div>
            </div>

            <div class="card p-4 space-y-3">
              <div class="flex items-center justify-between">
                <div>
                  <h2 class="text-sm font-semibold">Side Quests (&lt;2×/wk)</h2>
                  <p class="text-xs text-txtMuted">Under-trained muscle frequency gaps</p>
                </div>
                <span class="font-mono text-[10px] uppercase px-2 py-0.5 rounded bg-amberWarn/10 border border-amberWarn/30 text-amberWarn">7-Day Target</span>
              </div>
              <div id="freqGapsList" class="space-y-2"></div>
            </div>
          </div>

          <div class="card p-4 space-y-3">
            <div>
              <h2 class="text-sm font-semibold">Strength Attributes (× BW)</h2>
              <p class="text-xs text-txtMuted">Best estimated 1RM relative to bodyweight</p>
            </div>
            <div id="relStrengthList" class="space-y-3"></div>
          </div>
        </div>
      </section>

      <!-- ==================== TAB 2: WORKOUTS ==================== -->
      <section id="tab-workouts" class="tab-view hidden space-y-4">
        <div class="card p-4 flex flex-wrap items-center justify-between gap-3">
          <div class="flex items-center gap-2 flex-wrap">
            <h2 class="text-sm font-semibold">Activity Log</h2>
            <span id="muscleFilterChip" class="hidden inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-lime/15 border border-lime/40 text-lime font-mono text-[10px] uppercase">
              <span id="muscleFilterLabel"></span>
              <button onclick="clearMuscleFilter()" class="hover:text-white">×</button>
            </span>
          </div>
          <div class="flex items-center gap-2">
            <button onclick="exportFile('csv')" class="px-2.5 py-1.5 rounded-md bg-canvas border border-hairline font-mono text-[11px] hover:border-lime/40">Export CSV</button>
            <button onclick="exportFile('json')" class="px-2.5 py-1.5 rounded-md bg-canvas border border-hairline font-mono text-[11px] hover:border-lime/40">Export JSON</button>
          </div>
        </div>

        <div id="workoutsTableCard" class="hidden md:block card overflow-hidden">
          <div class="overflow-x-auto">
            <table class="w-full text-left border-collapse text-xs">
              <thead>
                <tr class="border-b border-hairline bg-elevated/60 font-mono text-[10px] uppercase text-txtMuted">
                  <th class="py-2.5 px-4">Date</th>
                  <th class="py-2.5 px-4">Sport</th>
                  <th class="py-2.5 px-4">Workout</th>
                  <th class="py-2.5 px-4 text-right">Load / Dist</th>
                  <th class="py-2.5 px-4 text-right">Duration</th>
                  <th class="py-2.5 px-4 text-right">PRs</th>
                </tr>
              </thead>
              <tbody id="workoutsTableBody" class="divide-y divide-hairline"></tbody>
            </table>
          </div>
        </div>

        <div id="workoutsMobileList" class="md:hidden space-y-2.5"></div>
      </section>

      <!-- ==================== TAB 3: PRs ==================== -->
      <section id="tab-prs" class="tab-view hidden space-y-4">
        <div class="card p-4">
          <h2 class="text-sm font-semibold">Trophy Room — Personal Records</h2>
          <p class="text-xs text-txtMuted">All-time strength &amp; running milestones verified in pure Python</p>
        </div>
        <div class="card overflow-hidden">
          <div class="overflow-x-auto">
            <table class="w-full text-left border-collapse text-xs">
              <thead>
                <tr class="border-b border-hairline bg-elevated/60 font-mono text-[10px] uppercase text-txtMuted">
                  <th class="py-2.5 px-4">Exercise</th>
                  <th class="py-2.5 px-4">Record Type</th>
                  <th class="py-2.5 px-4 text-right">Value</th>
                  <th class="py-2.5 px-4 text-right">Achieved</th>
                </tr>
              </thead>
              <tbody id="prsTableBody" class="divide-y divide-hairline"></tbody>
            </table>
          </div>
        </div>
      </section>

      <!-- ==================== TAB 4: LOG WORKOUT ==================== -->
      <section id="tab-log" class="tab-view hidden space-y-4">
        <div class="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div class="lg:col-span-7 card p-4 space-y-3">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 class="text-sm font-semibold">Mission Log — Paste or Upload</h2>
                <p class="text-xs text-txtMuted">Hevy text paste, 1-line run, or .gpx/.tcx GPS file</p>
              </div>
              <div class="flex items-center gap-1.5">
                <button onclick="fillSample('push')" class="px-2 py-1 rounded bg-elevated border border-hairline font-mono text-[10px] text-lime hover:border-lime/50">Try Push Day</button>
                <button onclick="fillSample('run')" class="px-2 py-1 rounded bg-elevated border border-hairline font-mono text-[10px] text-txtSecondary hover:border-lime/50">Try 5K Run</button>
              </div>
            </div>
            <textarea id="logText" rows="9" placeholder="Paste Hevy workout text or e.g. 'Run 5.2 km in 29 min avg hr 152'..." class="w-full rounded-md bg-canvas border border-hairline p-3 font-mono text-xs text-txtPrimary focus:outline-none focus:border-lime"></textarea>
            <div class="flex flex-wrap items-center justify-between gap-3">
              <label class="cursor-pointer inline-flex items-center gap-2 px-3 py-2 rounded-md bg-canvas border border-dashed border-hairline hover:border-lime/50 text-xs text-txtSecondary">
                <i data-lucide="upload" class="w-3.5 h-3.5 text-lime"></i>
                <span id="gpxLabel">Upload .gpx / .tcx (max 4.5 MB)</span>
                <input id="gpxFile" type="file" accept=".gpx,.tcx" class="hidden" onchange="handleGpxSelect(event)" />
              </label>
              <button id="submitWorkoutBtn" onclick="submitWorkout()" class="px-4 py-2 rounded-md bg-lime text-canvas font-semibold text-xs hover:brightness-110 transition">Analyze &amp; Save</button>
            </div>
          </div>

          <div class="lg:col-span-5 card p-4 space-y-3">
            <h2 class="text-sm font-semibold">AI Coaching Report</h2>
            <div id="ingestReport" class="p-3 rounded-md bg-canvas border border-hairline text-xs text-txtSecondary leading-relaxed min-h-[200px]">
              Log a workout on the left to compute pure-Python metrics and generate a Gemini coaching breakdown saved to PostgreSQL.
            </div>
          </div>
        </div>
      </section>

      <!-- ==================== TAB 5: AI COACH CHAT ==================== -->
      <section id="tab-chat" class="tab-view hidden space-y-4">
        <div class="card flex flex-col h-[calc(100vh-12rem)] min-h-[420px]">
          <div class="p-3.5 border-b border-hairline flex items-center justify-between gap-2">
            <div class="flex items-center gap-2 min-w-0">
              <span class="w-2 h-2 rounded-full bg-lime hud-pulse shrink-0"></span>
              <span class="text-sm font-semibold truncate">VayuFit AI Coach</span>
              <span id="chatFocusChip" class="font-mono text-[10px] px-2 py-0.5 rounded bg-elevated border border-hairline text-txtMuted truncate">Synced w/ __BOT_HANDLE__</span>
            </div>
            <button onclick="forgetChat()" class="font-mono text-[10px] text-txtMuted hover:text-danger shrink-0">Clear 30m Session</button>
          </div>
          <div id="chatMessages" class="flex-1 overflow-y-auto p-4 space-y-3"></div>
          <div class="p-3 border-t border-hairline space-y-2">
            <div class="flex flex-wrap gap-1.5">
              <button onclick="quickChat('How is this week looking?')" class="px-2 py-1 rounded bg-elevated border border-hairline font-mono text-[10px] text-txtSecondary hover:border-lime/40">Weekly summary?</button>
              <button onclick="quickChat('What is my bench press PR?')" class="px-2 py-1 rounded bg-elevated border border-hairline font-mono text-[10px] text-txtSecondary hover:border-lime/40">Bench press PR?</button>
            </div>
            <form onsubmit="sendChat(event)" class="flex gap-2">
              <input id="chatInput" type="text" placeholder="Ask about your training, PRs, recovery..." class="flex-1 rounded-md bg-canvas border border-hairline px-3 py-2 text-xs text-txtPrimary focus:outline-none focus:border-lime" />
              <button id="chatSendBtn" type="submit" class="px-4 py-2 rounded-md bg-lime text-canvas font-semibold text-xs">Send</button>
            </form>
          </div>
        </div>
      </section>

      <!-- ==================== TAB 6: READINESS ==================== -->
      <section id="tab-readiness" class="tab-view hidden space-y-4">
        <div class="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <form onsubmit="saveReadiness(event)" class="lg:col-span-5 card p-4 space-y-3">
            <h2 class="text-sm font-semibold">Daily Stamina Check-In</h2>
            <div class="grid grid-cols-2 gap-3 text-xs">
              <label class="space-y-1"><span class="text-txtMuted font-mono text-[10px]">DATE</span><input id="rdDate" type="date" class="w-full rounded bg-canvas border border-hairline px-2.5 py-1.5 font-mono" /></label>
              <label class="space-y-1"><span class="text-txtMuted font-mono text-[10px]">BODYWEIGHT (kg)</span><input id="rdBw" type="number" step="0.1" placeholder="74.5" class="w-full rounded bg-canvas border border-hairline px-2.5 py-1.5 font-mono" /></label>
              <label class="space-y-1"><span class="text-txtMuted font-mono text-[10px]">SLEEP (hrs)</span><input id="rdSleep" type="number" step="0.5" placeholder="7.5" class="w-full rounded bg-canvas border border-hairline px-2.5 py-1.5 font-mono" /></label>
              <label class="space-y-1"><span class="text-txtMuted font-mono text-[10px]">SORENESS (1–10)</span><input id="rdSore" type="number" min="1" max="10" placeholder="4" class="w-full rounded bg-canvas border border-hairline px-2.5 py-1.5 font-mono" /></label>
              <label class="space-y-1"><span class="text-txtMuted font-mono text-[10px]">ENERGY (1–10)</span><input id="rdEnergy" type="number" min="1" max="10" placeholder="8" class="w-full rounded bg-canvas border border-hairline px-2.5 py-1.5 font-mono" /></label>
              <label class="space-y-1"><span class="text-txtMuted font-mono text-[10px]">NOTES</span><input id="rdNotes" type="text" placeholder="Feeling sharp" class="w-full rounded bg-canvas border border-hairline px-2.5 py-1.5" /></label>
            </div>
            <button type="submit" class="w-full py-2 rounded-md bg-lime text-canvas font-semibold text-xs">Save Check-In</button>
          </form>

          <div class="lg:col-span-7 card p-4 space-y-3">
            <h2 class="text-sm font-semibold">Bodyweight &amp; Sleep Trend</h2>
            <div class="h-52 relative"><canvas id="chartReadiness"></canvas></div>
          </div>
        </div>

        <div class="card p-4 overflow-x-auto">
          <h2 class="text-sm font-semibold mb-3">Recent Stamina Logs</h2>
          <table class="w-full text-left border-collapse text-xs">
            <thead>
              <tr class="border-b border-hairline font-mono text-[10px] uppercase text-txtMuted">
                <th class="py-2 pr-3">Date</th>
                <th class="py-2 pr-3">BW</th>
                <th class="py-2 pr-3">Sleep</th>
                <th class="py-2 pr-3">Sore</th>
                <th class="py-2 pr-3">Energy</th>
                <th class="py-2 pr-3">Notes</th>
                <th class="py-2 text-right">Action</th>
              </tr>
            </thead>
            <tbody id="readinessTableBody" class="divide-y divide-hairline"></tbody>
          </table>
        </div>
      </section>

      <!-- ==================== TAB 7: MUSCLES ==================== -->
      <section id="tab-muscles" class="tab-view hidden space-y-4">
        <div class="card p-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 class="text-sm font-semibold">Muscle Loadout — Exercise Mappings</h2>
            <p class="text-xs text-txtMuted">Manual overrides (<code class="font-mono text-lime">source='manual'</code>) are protected from automatic LLM overwrites</p>
          </div>
          <button onclick="openNewMuscleModal()" class="px-3 py-1.5 rounded-md bg-lime text-canvas font-semibold text-xs">+ Add Override</button>
        </div>
        <div class="card overflow-x-auto">
          <table class="w-full text-left border-collapse text-xs">
            <thead>
              <tr class="border-b border-hairline bg-elevated/60 font-mono text-[10px] uppercase text-txtMuted">
                <th class="py-2.5 px-4">Exercise</th>
                <th class="py-2.5 px-4">Primary</th>
                <th class="py-2.5 px-4">Secondary</th>
                <th class="py-2.5 px-4">Source</th>
                <th class="py-2.5 px-4 text-right">Action</th>
              </tr>
            </thead>
            <tbody id="musclesTableBody" class="divide-y divide-hairline"></tbody>
          </table>
        </div>
      </section>

      <!-- ==================== TAB 8: PROFILE ==================== -->
      <section id="tab-profile" class="tab-view hidden space-y-4">
        <form onsubmit="saveProfile(event)" class="card p-4 max-w-2xl space-y-4">
          <h2 class="text-sm font-semibold">Athlete Sheet — Profile &amp; Thresholds</h2>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            <label class="sm:col-span-2 space-y-1"><span class="text-txtMuted font-mono text-[10px]">TRAINING GOAL</span>
              <input id="profGoal" type="text" class="w-full rounded bg-canvas border border-hairline px-2.5 py-2 font-mono" />
            </label>
            <label class="space-y-1"><span class="text-txtMuted font-mono text-[10px]">BODYWEIGHT (kg)</span><input id="profBw" type="number" step="0.1" class="w-full rounded bg-canvas border border-hairline px-2.5 py-2 font-mono" /></label>
            <label class="space-y-1"><span class="text-txtMuted font-mono text-[10px]">MAX HR (bpm)</span><input id="profMaxHr" type="number" class="w-full rounded bg-canvas border border-hairline px-2.5 py-2 font-mono" /></label>
            <label class="space-y-1"><span class="text-txtMuted font-mono text-[10px]">RESTING HR (bpm)</span><input id="profRestHr" type="number" class="w-full rounded bg-canvas border border-hairline px-2.5 py-2 font-mono" /></label>
            <label class="space-y-1"><span class="text-txtMuted font-mono text-[10px]">LTHR (bpm)</span><input id="profLthr" type="number" class="w-full rounded bg-canvas border border-hairline px-2.5 py-2 font-mono" /></label>
            <label class="space-y-1"><span class="text-txtMuted font-mono text-[10px]">WEIGHT UNIT</span>
              <select id="profWeightUnit" class="w-full rounded bg-canvas border border-hairline px-2.5 py-2 font-mono">
                <option value="kg">kg</option><option value="lbs">lbs</option>
              </select>
            </label>
            <label class="space-y-1"><span class="text-txtMuted font-mono text-[10px]">DISTANCE UNIT</span>
              <select id="profDistUnit" class="w-full rounded bg-canvas border border-hairline px-2.5 py-2 font-mono">
                <option value="km">km</option><option value="mi">mi</option>
              </select>
            </label>
          </div>
          <button type="submit" class="px-4 py-2 rounded-md bg-lime text-canvas font-semibold text-xs">Save Athlete Sheet</button>
        </form>
      </section>
    </main>
  </div>

  <!-- ==================== MOBILE BOTTOM NAV ==================== -->
  <nav id="mobileBottomNav" class="md:hidden fixed bottom-0 inset-x-0 z-40 min-h-14 pb-safe bg-surface/95 backdrop-blur border-t border-hairline flex items-center justify-around px-1">
    <button data-tab="overview" class="mob-item flex flex-col items-center gap-0.5 py-2 px-3 text-[10px] font-mono text-lime"><i data-lucide="layout-grid" class="w-4 h-4"></i>HUD</button>
    <button data-tab="workouts" class="mob-item flex flex-col items-center gap-0.5 py-2 px-3 text-[10px] font-mono text-txtMuted"><i data-lucide="dumbbell" class="w-4 h-4"></i>Log</button>
    <button data-tab="log" class="mob-item flex flex-col items-center gap-0.5 py-1.5 px-3 text-[10px] font-mono text-lime"><span class="w-8 h-8 rounded-full bg-lime text-canvas flex items-center justify-center shadow-[0_0_12px_rgba(200,255,0,0.3)]"><i data-lucide="plus" class="w-4 h-4 stroke-[2.5]"></i></span></button>
    <button data-tab="chat" class="mob-item flex flex-col items-center gap-0.5 py-2 px-3 text-[10px] font-mono text-txtMuted"><i data-lucide="terminal" class="w-4 h-4"></i>Coach</button>
    <button onclick="openMobileMenu()" class="flex flex-col items-center gap-0.5 py-2 px-3 text-[10px] font-mono text-txtMuted hover:text-txtPrimary"><i data-lucide="menu" class="w-4 h-4"></i>More</button>
  </nav>

  <!-- ==================== MODALS ==================== -->
  <div id="authModal" class="hidden fixed inset-0 z-[60] bg-black/85 flex items-center justify-center p-4">
    <div class="card w-full max-w-sm p-5 space-y-3">
      <h2 class="text-sm font-semibold text-white">VayuFit Access</h2>
      <p class="text-xs text-txtMuted">Enter your dashboard password to unlock your live training telemetry.</p>
      <input id="authInput" type="password" placeholder="Dashboard password" class="w-full rounded bg-canvas border border-hairline px-3 py-2 text-xs font-mono focus:outline-none focus:border-lime" />
      <button onclick="submitAuth()" class="w-full py-2 rounded-md bg-lime text-canvas font-semibold text-xs">Unlock HUD</button>
      <p id="authErr" class="hidden text-xs text-danger">Invalid password.</p>
    </div>
  </div>

  <div id="mobileMenuModal" class="hidden modal-sheet fixed inset-0 z-50 bg-black/80 flex items-end justify-center">
    <div class="card w-full p-4 pb-safe space-y-3 bg-surface">
      <div class="flex items-center justify-between pb-2 border-b border-hairline">
        <span class="font-mono text-xs uppercase tracking-wider text-txtSecondary">Quick Navigation</span>
        <button onclick="closeModal('mobileMenuModal')" class="p-1 text-txtMuted hover:text-txtPrimary"><i data-lucide="x" class="w-4 h-4"></i></button>
      </div>
      <div class="grid grid-cols-2 gap-2">
        <button onclick="switchTab('prs');closeModal('mobileMenuModal')" class="flex items-center gap-2.5 p-3 rounded-md bg-elevated border border-hairline text-xs font-medium text-txtPrimary hover:border-lime/40"><i data-lucide="trophy" class="w-4 h-4 text-lime"></i>PRs &amp; Trophies</button>
        <button onclick="switchTab('readiness');closeModal('mobileMenuModal')" class="flex items-center gap-2.5 p-3 rounded-md bg-elevated border border-hairline text-xs font-medium text-txtPrimary hover:border-lime/40"><i data-lucide="heart-pulse" class="w-4 h-4 text-lime"></i>Readiness</button>
        <button onclick="switchTab('muscles');closeModal('mobileMenuModal')" class="flex items-center gap-2.5 p-3 rounded-md bg-elevated border border-hairline text-xs font-medium text-txtPrimary hover:border-lime/40"><i data-lucide="layers" class="w-4 h-4 text-lime"></i>Muscles Map</button>
        <button onclick="switchTab('profile');closeModal('mobileMenuModal')" class="flex items-center gap-2.5 p-3 rounded-md bg-elevated border border-hairline text-xs font-medium text-txtPrimary hover:border-lime/40"><i data-lucide="sliders-horizontal" class="w-4 h-4 text-lime"></i>Profile &amp; Units</button>
      </div>
      <button onclick="closeModal('mobileMenuModal');openGuide()" class="w-full py-2.5 rounded-md bg-canvas border border-hairline font-mono text-xs text-lime hover:border-lime/40 transition">Open Quick-Start Guide</button>
    </div>
  </div>

  <div id="activityModal" class="hidden modal-sheet fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4" onclick="if(event.target===this) closeModal('activityModal')">
    <div class="card w-full max-w-2xl p-5 space-y-4 max-h-[85vh] overflow-y-auto">
      <div class="flex items-start justify-between gap-2 pb-2 border-b border-hairline">
        <div>
          <h3 id="actModalTitle" class="text-sm font-semibold">Workout</h3>
          <p id="actModalMeta" class="font-mono text-[11px] text-txtMuted"></p>
        </div>
        <button onclick="closeModal('activityModal')" class="p-1 text-txtMuted hover:text-txtPrimary"><i data-lucide="x" class="w-4 h-4"></i></button>
      </div>
      <div id="actModalBody" class="space-y-3 text-xs"></div>
    </div>
  </div>

  <div id="muscleModal" class="hidden modal-sheet fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4" onclick="if(event.target===this) closeModal('muscleModal')">
    <div class="card w-full max-w-md p-5 space-y-3">
      <div class="flex items-center justify-between pb-2 border-b border-hairline">
        <h3 id="muscleModalTitle" class="text-sm font-semibold">Override Muscle Mapping</h3>
        <button onclick="closeModal('muscleModal')" class="p-1 text-txtMuted hover:text-txtPrimary"><i data-lucide="x" class="w-4 h-4"></i></button>
      </div>
      <label class="block text-xs space-y-1">
        <span class="font-mono text-[10px] text-txtMuted">EXERCISE NAME</span>
        <input id="muscleNameInput" type="text" placeholder="e.g. Cable Crossover" class="w-full rounded bg-canvas border border-hairline px-3 py-2 font-mono text-xs" />
      </label>
      <label class="block text-xs space-y-1">
        <span class="font-mono text-[10px] text-txtMuted">PRIMARY GROUPS (comma-separated)</span>
        <input id="musclePrimaryInput" type="text" placeholder="e.g. chest" class="w-full rounded bg-canvas border border-hairline px-3 py-2 font-mono text-xs" />
      </label>
      <label class="block text-xs space-y-1">
        <span class="font-mono text-[10px] text-txtMuted">SECONDARY GROUPS (optional)</span>
        <input id="muscleSecondaryInput" type="text" placeholder="e.g. shoulders, triceps" class="w-full rounded bg-canvas border border-hairline px-3 py-2 font-mono text-xs" />
      </label>
      <p id="allowedGroupsHint" class="font-mono text-[10px] text-txtMuted"></p>
      <button onclick="saveMuscleOverride()" class="w-full py-2 rounded-md bg-lime text-canvas font-semibold text-xs">Save Manual Override</button>
    </div>
  </div>

  <div id="guideModal" class="hidden modal-sheet fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4" onclick="if(event.target===this) dismissGuide()">
    <div class="card w-full max-w-lg p-5 space-y-4">
      <div class="flex items-center justify-between pb-2 border-b border-hairline">
        <div class="flex items-center gap-2"><span class="w-2 h-2 rounded-full bg-lime"></span><h3 class="text-sm font-semibold">VayuFit Quick-Start Guide</h3></div>
        <button onclick="dismissGuide()" class="p-1 text-txtMuted hover:text-txtPrimary"><i data-lucide="x" class="w-4 h-4"></i></button>
      </div>
      <div class="space-y-2.5 text-xs">
        <div class="p-3 rounded-md bg-canvas border border-hairline"><div class="font-semibold text-lime font-mono">01 · Interactive Muscle Map</div><p class="text-txtSecondary mt-0.5">Click any Front/Back muscle region or day on the 12-week heatmap to inspect volume and cross-filter your log.</p></div>
        <div class="p-3 rounded-md bg-canvas border border-hairline"><div class="font-semibold text-lime font-mono">02 · Live AI Coaching</div><p class="text-txtSecondary mt-0.5">Paste a Hevy workout, type a 1-line run, or drop a <code>.gpx/.tcx</code> file to compute pure-Python metrics + Gemini analysis.</p></div>
        <div class="p-3 rounded-md bg-canvas border border-hairline"><div class="font-semibold text-lime font-mono">03 · Synced w/ Telegram</div><p class="text-txtSecondary mt-0.5">Everything shares PostgreSQL and the 30-min Redis chat session with <strong>__BOT_HANDLE__</strong>.</p></div>
        <div class="p-3 rounded-md bg-canvas border border-hairline"><div class="font-semibold text-lime font-mono">04 · Command Palette</div><p class="text-txtSecondary mt-0.5">Press <code>Ctrl+K</code> / <code>⌘K</code> anytime to jump between tabs, export CSV/JSON, or switch Desktop/Mobile preview.</p></div>
      </div>
      <button onclick="dismissGuide()" class="w-full py-2.5 rounded-md bg-lime text-canvas font-semibold text-xs">Got It — Enter HUD</button>
    </div>
  </div>

  <div id="cmdModal" class="hidden fixed inset-0 z-50 bg-black/80 flex items-start justify-center pt-20 p-4" onclick="if(event.target===this) closeModal('cmdModal')">
    <div class="card w-full max-w-md overflow-hidden">
      <div class="flex items-center gap-2 px-3 py-2.5 border-b border-hairline">
        <i data-lucide="search" class="w-4 h-4 text-txtMuted"></i>
        <input id="cmdInput" type="text" placeholder="Jump to tab or action..." oninput="filterCmds()" class="flex-1 bg-transparent text-xs focus:outline-none" />
        <button onclick="closeModal('cmdModal')" class="font-mono text-[10px] text-txtMuted">ESC</button>
      </div>
      <div id="cmdList" class="max-h-64 overflow-y-auto p-1.5 space-y-0.5"></div>
    </div>
  </div>

  <div id="toastContainer" class="fixed bottom-20 md:bottom-6 right-4 z-50 space-y-2 pointer-events-none"></div>

  <script>
    const state = {
      daysRange: 30,
      selectedMuscle: null,
      muscleVolumes: {},
      allowedGroups: [],
      activities: [],
      calendarDays: {},
      selectedGpxFile: null,
      charts: {},
      filteredCmds: [],
      authToken: localStorage.getItem('vayufit_dash_key') || '',
    };

    const TAB_TITLES = {
      overview: 'HUD Overview',
      workouts: 'Activity Log',
      prs: 'Trophy Room',
      log: '+ Mission Log',
      chat: 'AI Coach',
      readiness: 'Stamina & Sleep',
      muscles: 'Muscle Loadout',
      profile: 'Athlete Sheet',
    };

    function esc(s) {
      return String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    }

    function renderMd(raw) {
      return esc(raw || '')
        .replace(/\*\*(.*?)\*\*/g, '<strong class="text-white">$1</strong>')
        .replace(/`([^`]+)`/g, '<code class="font-mono text-lime">$1</code>')
        .replace(/\n/g, '<br/>');
    }

    function toast(msg, isLime = false) {
      const wrap = document.getElementById('toastContainer');
      const el = document.createElement('div');
      el.className = `xp-toast px-3 py-2 rounded-md border font-mono text-xs shadow-lg ${isLime ? 'bg-surface border-lime/60 text-lime' : 'bg-surface border-hairline text-txtPrimary'}`;
      el.textContent = msg;
      wrap.appendChild(el);
      setTimeout(() => el.remove(), 2600);
    }

    async function api(path, opts = {}) {
      const headers = Object.assign({ 'Content-Type': 'application/json' }, opts.headers || {});
      if (state.authToken) headers['X-Dashboard-Key'] = state.authToken;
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
      state.authToken = document.getElementById('authInput').value.trim();
      localStorage.setItem('vayufit_dash_key', state.authToken);
      document.getElementById('authErr').classList.add('hidden');
      try {
        await refreshAll();
        document.getElementById('authModal').classList.add('hidden');
      } catch {
        document.getElementById('authErr').classList.remove('hidden');
      }
    }

    function setConnStatus(ok) {
      const el = document.getElementById('connStatus');
      if (!el) return;
      el.innerHTML = ok
        ? '<span class="w-1.5 h-1.5 rounded-full bg-lime hud-pulse"></span>LIVE DB'
        : '<span class="w-1.5 h-1.5 rounded-full bg-danger"></span>OFFLINE';
    }

    function updateHUDFromStats(totalActs, totalPrs, calendarDays, goalText) {
      const xpTotal = totalActs * 120 + totalPrs * 40;
      const xpPerLevel = 500;
      const level = Math.floor(xpTotal / xpPerLevel) + 1;
      const xpInLevel = xpTotal % xpPerLevel;
      const pct = Math.round((xpInLevel / xpPerLevel) * 100);

      let streak = 0;
      const today = new Date();
      for (let i = 0; i < 60; i++) {
        const d = new Date(today);
        d.setUTCDate(today.getUTCDate() - i);
        const key = d.toISOString().slice(0, 10);
        if ((calendarDays || {})[key]) streak++;
        else if (i > 0) break;
      }

      ['hudLevel', 'mobHudLevel'].forEach(id => { const el = document.getElementById(id); if (el) el.textContent = `LVL ${level}`; });
      ['hudXpBar', 'mobHudXpBar'].forEach(id => { const el = document.getElementById(id); if (el) el.style.width = `${pct}%`; });
      ['hudXpText', 'mobHudXpText'].forEach(id => { const el = document.getElementById(id); if (el) el.textContent = `${xpInLevel} / ${xpPerLevel} XP`; });
      ['hudStreak', 'mobHudStreak'].forEach(id => { const el = document.getElementById(id); if (el) el.textContent = `${streak}D STREAK`; });
      const gt = document.getElementById('hudGoalTag');
      if (gt && goalText) gt.textContent = goalText.toUpperCase();
    }

    function switchTab(tab) {
      document.querySelectorAll('.tab-view').forEach(sec => sec.classList.add('hidden'));
      const target = document.getElementById(`tab-${tab}`);
      if (target) target.classList.remove('hidden');
      const title = document.getElementById('pageTitle');
      if (title) title.textContent = TAB_TITLES[tab] || 'VayuFit';
      document.querySelectorAll('.nav-item').forEach(btn => {
        const active = btn.dataset.tab === tab;
        btn.className = `nav-item w-full flex items-center gap-2.5 px-3 py-2.5 rounded-md text-xs font-medium transition ${active ? 'bg-elevated text-lime border border-lime/35' : 'text-txtSecondary hover:text-txtPrimary hover:bg-elevated/60 border border-transparent'}`;
      });
      document.querySelectorAll('.mob-item').forEach(btn => {
        if (btn.dataset.tab === 'log') return;
        btn.classList.toggle('text-lime', btn.dataset.tab === tab);
        btn.classList.toggle('text-txtMuted', btn.dataset.tab !== tab);
      });
      if (tab === 'chat') loadChatHistory();
      if (tab === 'readiness') loadReadiness();
      if (tab === 'muscles') loadMuscles();
      setTimeout(() => Object.values(state.charts).forEach(c => { try { c?.resize(); } catch {} }), 50);
    }

    function switchOverviewSub(view) {
      document.querySelectorAll('.subview-pane').forEach(p => p.classList.add('hidden'));
      document.getElementById(`subview-${view}`)?.classList.remove('hidden');
      document.querySelectorAll('.subview-btn').forEach(b => {
        const active = b.dataset.subview === view;
        b.className = active
          ? 'subview-btn flex-1 py-2 px-2 rounded-md font-mono text-[10px] sm:text-[11px] uppercase tracking-wider transition bg-elevated text-lime border border-lime/40'
          : 'subview-btn flex-1 py-2 px-2 rounded-md font-mono text-[10px] sm:text-[11px] uppercase tracking-wider transition text-txtMuted hover:text-txtPrimary border border-transparent';
      });
      setTimeout(() => Object.values(state.charts).forEach(c => { try { c?.resize(); } catch {} }), 40);
    }

    function setViewportMode(mode) {
      const isMobile = mode === 'mobile';
      document.body.classList.toggle('preview-mobile', isMobile);
      document.getElementById('viewBtnDesktop').className = isMobile
        ? 'px-2 py-1 rounded text-[11px] font-mono text-txtMuted hover:text-txtPrimary flex items-center gap-1'
        : 'px-2 py-1 rounded text-[11px] font-mono bg-lime/15 text-lime border border-lime/40 flex items-center gap-1';
      document.getElementById('viewBtnMobile').className = isMobile
        ? 'px-2 py-1 rounded text-[11px] font-mono bg-lime/15 text-lime border border-lime/40 flex items-center gap-1'
        : 'px-2 py-1 rounded text-[11px] font-mono text-txtMuted hover:text-txtPrimary flex items-center gap-1';
      setTimeout(() => Object.values(state.charts).forEach(c => { try { c?.resize(); } catch {} }), 60);
    }

    function openMobileMenu() { document.getElementById('mobileMenuModal').classList.remove('hidden'); lucide.createIcons(); }
    function closeModal(id) { document.getElementById(id)?.classList.add('hidden'); }
    function openGuide() { document.getElementById('guideModal').classList.remove('hidden'); lucide.createIcons(); }
    function dismissGuide() { localStorage.setItem('vayufit_guide_seen', '1'); closeModal('guideModal'); }

    const commonTooltip = {
      backgroundColor: '#181818', borderColor: '#333333', borderWidth: 1,
      titleColor: '#F5F5F5', bodyColor: '#C8FF00',
      titleFont: { family: 'JetBrains Mono', size: 11 }, bodyFont: { family: 'JetBrains Mono', size: 11 },
    };

    function colorForVolume(vol, maxVol) {
      if (!vol || maxVol <= 0) return '#242424';
      const r = vol / maxVol;
      if (r >= 0.75) return '#C8FF00';
      if (r >= 0.45) return '#84A80C';
      if (r >= 0.2) return '#4A5518';
      return '#2F3618';
    }

    async function loadOverview() {
      const d = await api('/api/dashboard/overview');
      document.getElementById('kpiVolume').textContent = `${Math.round(d.volume_7d_kg).toLocaleString()} kg`;
      document.getElementById('kpiDistance').textContent = `${d.distance_7d_km.toFixed(1)} km`;
      document.getElementById('kpiSessions').textContent = d.sessions_7d;
      document.getElementById('kpiTotalActs').textContent = `All-time: ${d.total_activities}`;
      document.getElementById('kpiPrs').textContent = d.total_prs;

      document.getElementById('profGoal').value = d.profile.training_goal || '';
      document.getElementById('profMaxHr').value = d.profile.max_hr ?? '';
      document.getElementById('profRestHr').value = d.profile.resting_hr ?? '';
      document.getElementById('profLthr').value = d.profile.lthr ?? '';
      document.getElementById('profBw').value = d.profile.bodyweight_kg ?? '';
      document.getElementById('profWeightUnit').value = d.profile.weight_unit || 'kg';
      document.getElementById('profDistUnit').value = d.profile.distance_unit || 'km';

      state._overview = d;
      updateHUDFromStats(d.total_activities, d.total_prs, state.calendarDays, d.profile.training_goal);
    }

    async function loadVolumeChart() {
      const d = await api('/api/dashboard/charts/volume');
      const pts = d.points || [];
      if (state.charts.volume) state.charts.volume.destroy();
      state.charts.volume = new Chart(document.getElementById('chartVolume'), {
        type: 'bar',
        data: {
          labels: pts.map(p => p.date),
          datasets: [{ label: 'Volume (kg)', data: pts.map(p => p.volume_kg), backgroundColor: 'rgba(200,255,0,0.78)', borderRadius: 4 }]
        },
        options: {
          responsive: true, maintainAspectRatio: false,
          plugins: { legend: { display: false }, tooltip: commonTooltip },
          scales: {
            x: { grid: { display: false }, ticks: { color: '#666', font: { family: 'JetBrains Mono', size: 10 } } },
            y: { grid: { color: '#1F1F1F' }, ticks: { color: '#666', font: { family: 'JetBrains Mono', size: 10 } } }
          }
        }
      });
    }

    async function loadMusclesChartAndMap() {
      const d = await api(`/api/dashboard/charts/muscles?days=${state.daysRange}`);
      document.getElementById('muscleRangeLabel').textContent = state.daysRange >= 365 ? 'All' : `${state.daysRange}d`;
      const map = {};
      (d.muscles || []).forEach(m => { map[m.muscle.toLowerCase()] = m.volume_kg; });
      state.muscleVolumes = map;
      renderMuscleMap();

      if (state.charts.muscles) state.charts.muscles.destroy();
      const sorted = (d.muscles || []);
      state.charts.muscles = new Chart(document.getElementById('chartMuscles'), {
        type: 'bar',
        data: {
          labels: sorted.map(m => m.muscle.toUpperCase()),
          datasets: [{ data: sorted.map(m => m.volume_kg), backgroundColor: '#C8FF00', borderRadius: 3 }]
        },
        options: {
          indexAxis: 'y', responsive: true, maintainAspectRatio: false,
          plugins: { legend: { display: false }, tooltip: commonTooltip },
          scales: {
            x: { grid: { color: '#1F1F1F' }, ticks: { color: '#666' } },
            y: { grid: { display: false }, ticks: { color: '#A3A3A3', font: { family: 'JetBrains Mono', size: 9 } } }
          }
        }
      });
    }

    function renderMuscleMap() {
      const keys = ['chest','back','quads','shoulders','glutes','hamstrings','triceps','biceps','calves','core','forearms'];
      const vals = Object.values(state.muscleVolumes);
      const maxVol = vals.length ? Math.max(...vals) : 0;

      document.querySelectorAll('.muscle-part').forEach(el => {
        const k = el.dataset.muscle;
        el.setAttribute('fill', colorForVolume(state.muscleVolumes[k] || 0, maxVol));
        el.classList.toggle('selected', state.selectedMuscle === k);
        el.onclick = () => selectMuscle(k);
      });

      document.getElementById('musclePills').innerHTML = keys.map(k => {
        const v = state.muscleVolumes[k] || 0;
        const isSel = state.selectedMuscle === k;
        const isZero = v === 0;
        return `<button onclick="selectMuscle('${k}')" class="px-2 py-1 rounded font-mono text-[10px] uppercase border transition ${isSel ? 'bg-lime text-canvas border-lime font-semibold' : isZero ? 'bg-canvas text-txtMuted border-hairline hover:border-amberWarn/50' : 'bg-canvas text-txtSecondary border-hairline hover:border-lime/50'}">${k}</button>`;
      }).join('');
    }

    function selectMuscle(key) {
      state.selectedMuscle = key;
      const vol = state.muscleVolumes[key] || 0;
      const total = Object.values(state.muscleVolumes).reduce((a, b) => a + b, 0);
      const pct = total > 0 ? Math.round((vol / total) * 100) : 0;
      const status = vol === 0 ? 'UNDER-TRAINED' : (pct >= 18 ? 'HIGH LOAD' : 'OPTIMAL');
      const badgeCls = status === 'UNDER-TRAINED'
        ? 'bg-amberWarn/15 text-amberWarn border-amberWarn/40'
        : status === 'HIGH LOAD'
          ? 'bg-lime/15 text-lime border-lime/40'
          : 'bg-elevated text-txtSecondary border-hairline';
      document.getElementById('muscleTelemetry').innerHTML = `
        <div class="space-y-0.5">
          <div class="flex items-center gap-2">
            <span class="font-mono text-xs font-semibold uppercase text-lime">${esc(key)}</span>
            <span class="font-mono text-[9px] px-1.5 py-0.5 rounded border ${badgeCls}">${status}</span>
          </div>
          <div class="text-[11px] text-txtMuted font-mono">${Math.round(vol).toLocaleString()} kg (${pct}% of tracked tonnage)</div>
        </div>
        <button onclick="switchTab('workouts')" class="px-2.5 py-1 rounded bg-lime text-canvas font-mono text-[10px] font-semibold">Open Log →</button>
      `;
      renderMuscleMap();
      renderWorkouts();
    }

    function clearMuscleFilter() {
      state.selectedMuscle = null;
      renderMuscleMap();
      renderWorkouts();
    }

    async function loadHeatmap() {
      const d = await api('/api/dashboard/charts/calendar?weeks=12');
      state.calendarDays = d.days || {};
      const grid = document.getElementById('heatmapGrid');
      const levels = ['#1A1A1A', '#435210', '#86AA0A', '#C8FF00'];
      const today = new Date();
      let html = '';
      for (let i = 83; i >= 0; i--) {
        const dt = new Date(today);
        dt.setUTCDate(today.getUTCDate() - i);
        const iso = dt.toISOString().slice(0, 10);
        const count = state.calendarDays[iso] || 0;
        const lvl = count === 0 ? 0 : count === 1 ? 1 : count === 2 ? 2 : 3;
        html += `<button onclick="clickHeatmapDay('${iso}')" title="${iso} · ${count} session(s)" style="background:${levels[lvl]}" class="h-5 w-full rounded-[3px] border border-white/5 hover:border-lime transition"></button>`;
      }
      grid.innerHTML = html;
      if (state._overview) updateHUDFromStats(state._overview.total_activities, state._overview.total_prs, state.calendarDays, state._overview.profile.training_goal);
    }

    function clickHeatmapDay(iso) {
      const act = state.activities.find(a => (a.start_date || '').slice(0, 10) === iso);
      if (act) openActivity(act.id);
      else { switchTab('log'); toast(`No workout on ${iso} — log one now!`); }
    }

    async function loadExercisesAndE1rm() {
      const d = await api('/api/dashboard/exercises');
      const picker = document.getElementById('e1rmSelect');
      if (!d.exercises.length) {
        picker.innerHTML = '<option value="">No exercises yet</option>';
        return;
      }
      const prev = picker.value;
      picker.innerHTML = d.exercises.map(e => `<option value="${esc(e.key)}">${esc(e.name)}</option>`).join('');
      if (prev && d.exercises.some(e => e.key === prev)) picker.value = prev;
      await loadE1rmChart();
    }

    async function loadE1rmChart() {
      const key = document.getElementById('e1rmSelect')?.value;
      if (!key) return;
      const d = await api(`/api/dashboard/charts/e1rm?exercise=${encodeURIComponent(key)}`);
      const pts = d.points || [];
      if (state.charts.e1rm) state.charts.e1rm.destroy();
      state.charts.e1rm = new Chart(document.getElementById('chartE1rm'), {
        type: 'line',
        data: {
          labels: pts.map(p => p.date),
          datasets: [{ label: 'e1RM (kg)', data: pts.map(p => p.e1rm_kg), borderColor: '#C8FF00', tension: 0.3, fill: true, backgroundColor: 'rgba(200,255,0,0.1)', pointRadius: 4 }]
        },
        options: {
          responsive: true, maintainAspectRatio: false,
          plugins: { legend: { display: false }, tooltip: commonTooltip },
          scales: { x: { grid: { display: false }, ticks: { color: '#666' } }, y: { grid: { color: '#1F1F1F' }, ticks: { color: '#666' } } }
        }
      });
    }

    async function loadAnalyticsCharts() {
      const d = await api(`/api/dashboard/charts/analytics?days=${state.daysRange}`);
      const pp = d.push_pull;
      document.getElementById('ppBadge').textContent = pp.ratio !== null ? `${pp.ratio.toFixed(2)} · ${pp.status}` : pp.status;
      if (state.charts.pushPull) state.charts.pushPull.destroy();
      state.charts.pushPull = new Chart(document.getElementById('chartPushPull'), {
        type: 'doughnut',
        data: { labels: ['Push (kg)', 'Pull (kg)'], datasets: [{ data: [pp.push_kg || 0, pp.pull_kg || 0], backgroundColor: ['#C8FF00', '#333333'], borderWidth: 0 }] },
        options: { responsive: true, maintainAspectRatio: false, cutout: '70%', plugins: { tooltip: commonTooltip, legend: { labels: { color: '#A3A3A3', font: { size: 10 } } } } }
      });

      const rm = d.rep_range_mix;
      if (state.charts.repMix) state.charts.repMix.destroy();
      state.charts.repMix = new Chart(document.getElementById('chartRepMix'), {
        type: 'doughnut',
        data: { labels: ['Strength (1–5)', 'Hypertrophy (6–12)', 'Endurance (13+)'], datasets: [{ data: [rm.counts.strength, rm.counts.hypertrophy, rm.counts.endurance], backgroundColor: ['#C8FF00', '#6B8216', '#2A2A2A'], borderWidth: 0 }] },
        options: { responsive: true, maintainAspectRatio: false, cutout: '70%', plugins: { tooltip: commonTooltip, legend: { labels: { color: '#A3A3A3', font: { size: 10 } } } } }
      });

      const rt = d.running_trend || [];
      if (state.charts.running) state.charts.running.destroy();
      state.charts.running = new Chart(document.getElementById('chartRunning'), {
        type: 'bar',
        data: {
          labels: rt.map(r => r.date),
          datasets: [
            { label: 'Distance (km)', data: rt.map(r => r.distance_km), backgroundColor: 'rgba(200,255,0,0.55)', yAxisID: 'y' },
            { type: 'line', label: 'Pace (min/km)', data: rt.map(r => r.pace_min_per_km), borderColor: '#F59E0B', backgroundColor: '#F59E0B', tension: 0.3, yAxisID: 'y1' }
          ]
        },
        options: {
          responsive: true, maintainAspectRatio: false,
          plugins: { tooltip: commonTooltip, legend: { labels: { color: '#A3A3A3', font: { size: 10 } } } },
          scales: {
            x: { grid: { display: false }, ticks: { color: '#666' } },
            y: { position: 'left', grid: { color: '#1F1F1F' }, ticks: { color: '#666' } },
            y1: { position: 'right', reverse: true, grid: { display: false }, ticks: { color: '#F59E0B' } }
          }
        }
      });
    }

    async function loadInsights() {
      const d = await api('/api/dashboard/insights');
      document.getElementById('lowReadinessBanner').classList.toggle('hidden', !d.low_readiness_active);

      const stalled = d.stalled_lifts || [];
      document.getElementById('stalledBox').innerHTML = stalled.map(s => `
        <div class="p-3 rounded-md bg-amberWarn/10 border border-amberWarn/40">
          <div class="font-mono text-xs font-semibold text-amberWarn">PLATEAU · ${esc(s.exercise_name)} (${s.change_pct}%)</div>
          <div class="text-[11px] text-txtSecondary mt-0.5">${esc(s.recommendation)}</div>
        </div>
      `).join('');

      const recs = d.next_session_weights || [];
      document.getElementById('nextWeightsList').innerHTML = recs.length
        ? recs.map(w => `
          <div class="p-3 rounded-md bg-canvas border border-hairline flex items-center justify-between gap-2" title="${esc(w.reason)}">
            <div>
              <div class="text-xs font-semibold">${esc(w.exercise_name)}</div>
              <div class="font-mono text-[10px] text-txtMuted">Last: ${w.last_weight_kg} kg × ${w.last_reps}</div>
            </div>
            <div class="text-right">
              <div class="font-mono text-xs font-semibold text-lime">${w.target_weight_kg} kg</div>
              <div class="font-mono text-[9px] uppercase ${w.status === 'deload' ? 'text-amberWarn' : w.status === 'recover' ? 'text-danger' : 'text-txtMuted'}">${esc(w.status)}</div>
            </div>
          </div>`).join('')
        : '<div class="text-xs text-txtMuted p-3">Log a strength workout to unlock progressive overload targets.</div>';

      const gaps = d.frequency_gaps || [];
      document.getElementById('freqGapsList').innerHTML = gaps.length
        ? gaps.map(g => `
          <div class="p-3 rounded-md bg-canvas border border-hairline flex items-center justify-between gap-3">
            <div>
              <div class="text-xs font-semibold">${esc(g.muscle)} (${g.sessions_7d}/${g.target_7d} this week)</div>
              <div class="flex gap-1 mt-1.5">
                <span class="w-8 h-1 rounded-sm ${g.sessions_7d >= 1 ? 'bg-lime' : 'bg-elevated'}"></span>
                <span class="w-8 h-1 rounded-sm ${g.sessions_7d >= 2 ? 'bg-lime' : 'bg-elevated'}"></span>
              </div>
            </div>
            <button onclick="switchTab('log')" class="px-2.5 py-1 rounded font-mono text-[10px] bg-lime/15 text-lime border border-lime/40 hover:bg-lime hover:text-canvas transition">Train →</button>
          </div>`).join('')
        : '<div class="text-xs text-lime p-3 rounded-md bg-lime/10 border border-lime/30">All core muscles trained 2×+ in the last 7 days!</div>';

      const rel = d.relative_strength || [];
      document.getElementById('relStrengthList').innerHTML = rel.length
        ? rel.map(r => {
          const pct = Math.min(100, Math.round((r.ratio_bw / 2.2) * 100));
          const tier = r.ratio_bw >= 1.7 ? 'ADVANCED' : r.ratio_bw >= 1.1 ? 'INTERMEDIATE' : 'BUILDING';
          return `<div class="space-y-1.5">
            <div class="flex items-center justify-between text-xs">
              <span class="font-medium">${esc(r.exercise_name)} <span class="ml-1.5 font-mono text-[9px] px-1.5 py-0.5 rounded border ${tier === 'ADVANCED' ? 'border-lime/40 text-lime' : 'border-hairline text-txtMuted'}">${tier}</span></span>
              <span class="font-mono text-txtSecondary tabular-nums">${r.ratio_bw.toFixed(2)}× BW (${r.best_e1rm_kg} kg)</span>
            </div>
            <div class="w-full h-1.5 rounded-sm bg-elevated overflow-hidden"><div class="h-full bg-lime" style="width:${pct}%"></div></div>
          </div>`;
        }).join('')
        : '<div class="text-xs text-txtMuted">Log your bodyweight in Stamina &amp; Sleep or Athlete Sheet to unlock e1RM / BW ratios.</div>';
    }

    async function loadActivities() {
      const d = await api('/api/dashboard/activities?limit=50');
      state.activities = d.activities || [];
      renderWorkouts();
    }

    function renderWorkouts() {
      const chip = document.getElementById('muscleFilterChip');
      if (state.selectedMuscle) {
        chip.classList.remove('hidden');
        document.getElementById('muscleFilterLabel').textContent = `Highlight: ${state.selectedMuscle}`;
      } else {
        chip.classList.add('hidden');
      }

      const list = state.activities;
      document.getElementById('workoutsTableBody').innerHTML = list.length
        ? list.map(a => {
          const isRun = a.sport_type !== 'WeightTraining';
          return `<tr onclick="openActivity(${a.id})" class="cursor-pointer hover:bg-elevated/50 transition">
            <td class="py-3 px-4 font-mono text-txtMuted whitespace-nowrap">${esc((a.start_date || '').slice(0,10))}</td>
            <td class="py-3 px-4"><span class="font-mono text-[10px] uppercase px-1.5 py-0.5 rounded border ${isRun ? 'border-amberWarn/40 text-amberWarn' : 'border-lime/40 text-lime'}">${esc(a.sport_type)}</span></td>
            <td class="py-3 px-4 font-medium">${esc(a.title)}</td>
            <td class="py-3 px-4 text-right font-mono tabular-nums">${isRun ? ((a.distance_km || 0).toFixed(2) + ' km') : (Math.round(a.total_volume_kg || 0).toLocaleString() + ' kg')}</td>
            <td class="py-3 px-4 text-right font-mono tabular-nums text-txtMuted">${Math.round((a.duration_s || 0) / 60)}m</td>
            <td class="py-3 px-4 text-right font-mono">${a.pr_count ? `<span class="text-lime">★ ${a.pr_count}</span>` : '—'}</td>
          </tr>`;
        }).join('')
        : '<tr><td colspan="6" class="py-8 text-center text-txtMuted text-xs">No workouts logged yet. Click + Log to start!</td></tr>';

      const mobList = document.getElementById('workoutsMobileList');
      if (mobList) {
        mobList.innerHTML = list.map(a => {
          const isRun = a.sport_type !== 'WeightTraining';
          return `<button onclick="openActivity(${a.id})" class="w-full text-left card p-3.5 space-y-2 hover:border-lime/40 transition">
            <div class="flex items-center justify-between gap-2">
              <span class="font-mono text-[10px] text-txtMuted">${esc((a.start_date || '').slice(0,10))}</span>
              <span class="font-mono text-[9px] uppercase px-1.5 py-0.5 rounded border ${isRun ? 'border-amberWarn/40 text-amberWarn' : 'border-lime/40 text-lime'}">${esc(a.sport_type)}</span>
            </div>
            <div class="text-xs font-semibold text-txtPrimary">${esc(a.title)}</div>
            <div class="flex items-center justify-between font-mono text-[11px] pt-1 border-t border-hairline">
              <span class="text-txtPrimary tabular-nums">${isRun ? ((a.distance_km || 0).toFixed(2) + ' km') : (Math.round(a.total_volume_kg || 0).toLocaleString() + ' kg')}</span>
              <span class="text-txtMuted tabular-nums">${Math.round((a.duration_s || 0) / 60)}m</span>
              <span>${a.pr_count ? `<span class="text-lime">★ ${a.pr_count} PR</span>` : '<span class="text-txtMuted">—</span>'}</span>
            </div>
          </button>`;
        }).join('');
      }
    }

    async function openActivity(id) {
      const a = await api(`/api/dashboard/activity?id=${id}`);
      document.getElementById('actModalTitle').textContent = a.title;
      document.getElementById('actModalMeta').textContent = `${(a.start_date || '').slice(0,16).replace('T',' ')} UTC · ${a.sport_type.toUpperCase()} · ${Math.round((a.duration_s || 0)/60)} min`;
      let html = '';
      if (a.sets && a.sets.length) {
        html += `<div class="overflow-x-auto"><table class="w-full text-xs"><thead class="text-txtMuted font-mono text-[10px] uppercase border-b border-hairline"><tr><th class="text-left py-1">Exercise</th><th class="text-left py-1">Type</th><th class="text-right py-1">Weight</th><th class="text-right py-1">Reps</th></tr></thead><tbody class="divide-y divide-hairline">${a.sets.map(s => `<tr><td class="py-1.5 text-txtPrimary">${esc(s.exercise_name)}</td><td class="py-1.5 text-txtMuted">${esc(s.set_type)}</td><td class="py-1.5 text-right font-mono">${s.weight_kg} kg</td><td class="py-1.5 text-right font-mono">${s.reps}</td></tr>`).join('')}</tbody></table></div>`;
      }
      const mkeys = Object.keys(a.metrics || {});
      if (mkeys.length) {
        html += `<div class="grid grid-cols-2 sm:grid-cols-3 gap-2">${mkeys.map(k => `<div class="rounded bg-canvas border border-hairline px-2.5 py-2"><div class="text-[9px] font-mono text-txtMuted truncate">${esc(k)}</div><div class="text-xs font-mono text-lime font-semibold">${Number(a.metrics[k]).toFixed(1)}</div></div>`).join('')}</div>`;
      }
      if (a.analysis_text) {
        html += `<div class="p-3 rounded bg-canvas border border-hairline leading-relaxed text-txtSecondary">${renderMd(a.analysis_text)}</div>`;
      }
      html += `<div class="pt-3 border-t border-hairline flex justify-end"><button onclick="deleteActivity(${a.id})" class="px-3.5 py-1.5 rounded-md border border-danger/50 bg-danger/10 text-danger font-mono text-xs hover:bg-danger/20 transition">Delete Workout</button></div>`;
      document.getElementById('actModalBody').innerHTML = html;
      document.getElementById('activityModal').classList.remove('hidden');
      lucide.createIcons();
    }

    async function deleteActivity(id) {
      if (!confirm('Delete this workout and all its sets, PRs, metrics, and AI briefing?')) return;
      await api(`/api/dashboard/activity?id=${id}`, { method: 'DELETE' });
      closeModal('activityModal');
      toast('Workout deleted');
      await refreshAll();
    }

    async function loadPRs() {
      const d = await api('/api/dashboard/prs?limit=50');
      const rows = d.prs || [];
      document.getElementById('prsTableBody').innerHTML = rows.length
        ? rows.map(p => `<tr class="hover:bg-elevated/40">
            <td class="py-3 px-4 font-medium">${esc(p.exercise_label)}</td>
            <td class="py-3 px-4 font-mono text-[10px] uppercase text-txtMuted">${esc(p.record_type)}</td>
            <td class="py-3 px-4 text-right font-mono text-lime font-semibold tabular-nums">${Number(p.value).toFixed(1)}</td>
            <td class="py-3 px-4 text-right font-mono text-txtMuted">${esc((p.achieved_at || '').slice(0,10))}</td>
          </tr>`).join('')
        : '<tr><td colspan="4" class="py-8 text-center text-txtMuted text-xs">No personal records yet.</td></tr>';
    }

    function fillSample(type) {
      state.selectedGpxFile = null;
      document.getElementById('gpxLabel').textContent = 'Upload .gpx / .tcx (max 4.5 MB)';
      document.getElementById('logText').value = type === 'push'
        ? 'Logged with hevyapp.com\n\nUpper Body Push\nBench Press (Barbell)\nSet 1: 40 kg x 10 (warm up)\nSet 2: 65 kg x 8\nSet 3: 75 kg x 6\n\nShoulder Press (Dumbbell)\nSet 1: 20 kg x 10\nSet 2: 22.5 kg x 8'
        : 'Run 5.2 km in 28 min avg hr 150';
    }

    function handleGpxSelect(e) {
      const f = e.target.files[0];
      if (!f) return;
      if (f.size > 4.5 * 1024 * 1024) {
        toast('File exceeds 4.5 MB Vercel body limit');
        e.target.value = '';
        return;
      }
      state.selectedGpxFile = f;
      document.getElementById('gpxLabel').textContent = `${f.name} (${(f.size / 1024).toFixed(0)} KB)`;
    }

    async function submitWorkout() {
      const btn = document.getElementById('submitWorkoutBtn');
      const reportEl = document.getElementById('ingestReport');
      btn.disabled = true; btn.textContent = 'Analyzing w/ AI…';
      try {
        let payload;
        if (state.selectedGpxFile) {
          const buf = await state.selectedGpxFile.arrayBuffer();
          const bytes = new Uint8Array(buf);
          let bin = '';
          for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
          payload = { filename: state.selectedGpxFile.name, content_base64: btoa(bin) };
        } else {
          const txt = document.getElementById('logText').value.trim();
          if (!txt) { toast('Paste a workout or upload a .gpx/.tcx file'); return; }
          payload = { text: txt };
        }
        const res = await api('/api/dashboard/ingest', { method: 'POST', body: JSON.stringify(payload) });
        reportEl.innerHTML = `<div class="space-y-2"><div class="font-mono text-lime font-semibold">✓ ${esc(res.title)} · ${esc(res.summary)}</div><div class="leading-relaxed">${renderMd(res.analysis_text)}</div></div>`;
        document.getElementById('logText').value = '';
        state.selectedGpxFile = null;
        document.getElementById('gpxLabel').textContent = 'Upload .gpx / .tcx (max 4.5 MB)';
        toast('Workout saved & AI briefing generated!', true);
        await refreshAll();
      } catch (e) {
        reportEl.innerHTML = `<div class="text-danger font-mono">${esc(e.message)}</div>`;
      } finally {
        btn.disabled = false; btn.textContent = 'Analyze & Save';
      }
    }

    function renderChatTurns(turns, focus) {
      document.getElementById('chatFocusChip').textContent = focus ? `Focus: ${focus}` : 'Synced w/ __BOT_HANDLE__';
      const box = document.getElementById('chatMessages');
      if (!turns || !turns.length) {
        box.innerHTML = '<div class="text-xs text-txtMuted text-center py-8">Ask VayuFit about your latest workout, PRs, or weekly load.</div>';
        return;
      }
      box.innerHTML = turns.map(m => `
        <div class="flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}">
          <div class="max-w-[85%] px-3 py-2 rounded-lg text-xs leading-relaxed ${m.role === 'user' ? 'bg-lime text-canvas font-medium' : 'bg-canvas border border-hairline text-txtSecondary'}">${m.role === 'user' ? esc(m.text) : renderMd(m.text)}</div>
        </div>`).join('');
      box.scrollTop = box.scrollHeight;
    }

    async function loadChatHistory() {
      const d = await api('/api/dashboard/chat/history');
      renderChatTurns(d.turns, d.focus);
    }

    async function sendChat(e) {
      e.preventDefault();
      const inp = document.getElementById('chatInput');
      const msg = inp.value.trim();
      if (!msg) return;
      const btn = document.getElementById('chatSendBtn');
      inp.value = ''; btn.disabled = true; btn.textContent = '…';
      try {
        const d = await api('/api/dashboard/chat', { method: 'POST', body: JSON.stringify({ message: msg }) });
        renderChatTurns(d.turns, d.focus);
      } catch (err) {
        toast(`Chat error: ${err.message}`);
      } finally {
        btn.disabled = false; btn.textContent = 'Send';
      }
    }

    function quickChat(text) {
      document.getElementById('chatInput').value = text;
      sendChat(new Event('submit'));
    }

    async function forgetChat() {
      await api('/api/dashboard/chat/forget', { method: 'POST', body: '{}' });
      renderChatTurns([], null);
      toast('30-min session cleared');
    }

    async function loadReadiness() {
      if (!document.getElementById('rdDate').value) document.getElementById('rdDate').value = new Date().toISOString().slice(0, 10);
      const d = await api('/api/dashboard/readiness?limit=30');
      const entries = d.entries || [];
      document.getElementById('readinessTableBody').innerHTML = entries.length
        ? [...entries].reverse().map(r => `<tr>
            <td class="py-2 pr-3 font-mono text-txtMuted">${esc(r.log_date)}</td>
            <td class="py-2 pr-3 font-mono text-lime">${r.bodyweight_kg ?? '—'}</td>
            <td class="py-2 pr-3 font-mono">${r.sleep_hours ?? '—'}</td>
            <td class="py-2 pr-3 font-mono">${r.soreness ?? '—'}</td>
            <td class="py-2 pr-3 font-mono">${r.energy ?? '—'}</td>
            <td class="py-2 pr-3 text-txtSecondary">${esc(r.notes)}</td>
            <td class="py-2 text-right"><button onclick="deleteReadiness('${esc(r.log_date)}')" class="font-mono text-[10px] text-danger hover:underline">Delete</button></td>
          </tr>`).join('')
        : '<tr><td colspan="7" class="py-6 text-center text-txtMuted">No readiness entries yet.</td></tr>';

      if (state.charts.readiness) state.charts.readiness.destroy();
      state.charts.readiness = new Chart(document.getElementById('chartReadiness'), {
        type: 'line',
        data: {
          labels: entries.map(e => e.log_date),
          datasets: [
            { label: 'Bodyweight (kg)', data: entries.map(e => e.bodyweight_kg), borderColor: '#C8FF00', spanGaps: true, yAxisID: 'y' },
            { label: 'Sleep (hrs)', data: entries.map(e => e.sleep_hours), borderColor: '#F59E0B', spanGaps: true, yAxisID: 'y1' }
          ]
        },
        options: {
          responsive: true, maintainAspectRatio: false,
          plugins: { tooltip: commonTooltip, legend: { labels: { color: '#A3A3A3', font: { size: 10 } } } },
          scales: {
            x: { grid: { display: false }, ticks: { color: '#666' } },
            y: { position: 'left', grid: { color: '#1F1F1F' }, ticks: { color: '#C8FF00' } },
            y1: { position: 'right', grid: { display: false }, ticks: { color: '#F59E0B' } }
          }
        }
      });
    }

    async function saveReadiness(e) {
      e.preventDefault();
      const numOrNull = id => { const v = document.getElementById(id).value; return v === '' ? null : Number(v); };
      await api('/api/dashboard/readiness', {
        method: 'POST',
        body: JSON.stringify({
          log_date: document.getElementById('rdDate').value,
          bodyweight_kg: numOrNull('rdBw'),
          sleep_hours: numOrNull('rdSleep'),
          soreness: numOrNull('rdSore'),
          energy: numOrNull('rdEnergy'),
          notes: document.getElementById('rdNotes').value.trim(),
        })
      });
      toast('Readiness saved & relative strength updated', true);
      await Promise.all([loadReadiness(), loadInsights(), loadOverview()]);
    }

    async function deleteReadiness(dt) {
      await api(`/api/dashboard/readiness?date=${encodeURIComponent(dt)}`, { method: 'DELETE' });
      toast('Readiness entry deleted');
      await Promise.all([loadReadiness(), loadInsights()]);
    }

    async function loadMuscles() {
      const d = await api('/api/dashboard/muscles');
      state.allowedGroups = d.allowed_groups || [];
      document.getElementById('allowedGroupsHint').textContent = `Allowed: ${state.allowedGroups.join(', ')}`;
      const rows = d.mappings || [];
      document.getElementById('musclesTableBody').innerHTML = rows.length
        ? rows.map(m => `<tr>
            <td class="py-3 px-4 font-medium">${esc(m.display_name)}</td>
            <td class="py-3 px-4 font-mono text-[11px] text-lime">${esc((m.primary_groups || []).join(', '))}</td>
            <td class="py-3 px-4 font-mono text-[11px] text-txtMuted">${esc((m.secondary_groups || []).join(', ') || '—')}</td>
            <td class="py-3 px-4"><span class="font-mono text-[10px] uppercase px-1.5 py-0.5 rounded border ${m.source === 'manual' ? 'border-lime/40 text-lime' : 'border-hairline text-txtMuted'}">${esc(m.source)}</span></td>
            <td class="py-3 px-4 text-right"><button onclick="openMuscleEdit(${esc(JSON.stringify(m.display_name))}, ${esc(JSON.stringify((m.primary_groups || []).join(', ')))}, ${esc(JSON.stringify((m.secondary_groups || []).join(', ')))})" class="font-mono text-[11px] text-txtSecondary hover:text-lime">Edit</button></td>
          </tr>`).join('')
        : '<tr><td colspan="5" class="py-8 text-center text-txtMuted text-xs">No learned mappings yet — click "+ Add Override" or log an uncommon exercise.</td></tr>';
    }

    function openNewMuscleModal() {
      document.getElementById('muscleModalTitle').textContent = 'Add Manual Muscle Override';
      document.getElementById('muscleNameInput').value = '';
      document.getElementById('musclePrimaryInput').value = '';
      document.getElementById('muscleSecondaryInput').value = '';
      document.getElementById('muscleModal').classList.remove('hidden');
    }

    function openMuscleEdit(name, prim, sec) {
      document.getElementById('muscleModalTitle').textContent = `Override: ${name}`;
      document.getElementById('muscleNameInput').value = name;
      document.getElementById('musclePrimaryInput').value = prim;
      document.getElementById('muscleSecondaryInput').value = sec;
      document.getElementById('muscleModal').classList.remove('hidden');
    }

    async function saveMuscleOverride() {
      const splitList = id => document.getElementById(id).value.split(',').map(s => s.trim().toLowerCase()).filter(Boolean);
      try {
        await api('/api/dashboard/muscles', {
          method: 'POST',
          body: JSON.stringify({
            display_name: document.getElementById('muscleNameInput').value.trim(),
            primary_groups: splitList('musclePrimaryInput'),
            secondary_groups: splitList('muscleSecondaryInput'),
          })
        });
        closeModal('muscleModal');
        toast('Manual override saved (protected)', true);
        await loadMuscles();
      } catch (e) {
        toast(`Error: ${e.message}`);
      }
    }

    async function saveProfile(e) {
      e.preventDefault();
      const numOrNull = id => { const v = document.getElementById(id).value; return v === '' ? null : Number(v); };
      await api('/api/dashboard/profile', {
        method: 'POST',
        body: JSON.stringify({
          training_goal: document.getElementById('profGoal').value.trim(),
          bodyweight_kg: numOrNull('profBw'),
          max_hr: numOrNull('profMaxHr'),
          resting_hr: numOrNull('profRestHr'),
          lthr: numOrNull('profLthr'),
          weight_unit: document.getElementById('profWeightUnit').value,
          distance_unit: document.getElementById('profDistUnit').value,
        })
      });
      toast('Athlete Sheet saved to PostgreSQL', true);
      await Promise.all([loadOverview(), loadInsights()]);
    }

    async function exportFile(fmt) {
      const headers = {};
      if (state.authToken) headers['X-Dashboard-Key'] = state.authToken;
      const res = await fetch(`/api/dashboard/export?format=${fmt}`, { headers });
      if (res.status === 401) { document.getElementById('authModal').classList.remove('hidden'); return; }
      if (!res.ok) return toast(`Export failed: HTTP ${res.status}`);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url; a.download = `vayufit-export.${fmt}`;
      document.body.appendChild(a); a.click(); a.remove();
      URL.revokeObjectURL(url);
      toast(`Downloaded ${fmt.toUpperCase()} export`, true);
    }

    const CMDS = [
      { label: 'Go to HUD Overview', run: () => switchTab('overview') },
      { label: 'Go to Activity Log', run: () => switchTab('workouts') },
      { label: 'Go to Trophy Room (PRs)', run: () => switchTab('prs') },
      { label: 'Log Workout (+Mission Log)', run: () => switchTab('log') },
      { label: 'Open AI Coach Chat', run: () => switchTab('chat') },
      { label: 'Open Stamina & Sleep', run: () => switchTab('readiness') },
      { label: 'Open Muscle Loadout', run: () => switchTab('muscles') },
      { label: 'Export CSV Backup', run: () => exportFile('csv') },
      { label: 'Export JSON Backup', run: () => exportFile('json') },
      { label: 'Toggle Mobile Preview', run: () => setViewportMode(document.body.classList.contains('preview-mobile') ? 'desktop' : 'mobile') },
      { label: 'Open Quick-Start Guide', run: () => openGuide() },
    ];

    function openCmdPalette() {
      document.getElementById('cmdModal').classList.remove('hidden');
      document.getElementById('cmdInput').value = '';
      filterCmds();
      setTimeout(() => document.getElementById('cmdInput').focus(), 20);
    }

    function filterCmds() {
      const q = document.getElementById('cmdInput').value.toLowerCase();
      state.filteredCmds = CMDS.filter(c => c.label.toLowerCase().includes(q));
      document.getElementById('cmdList').innerHTML = state.filteredCmds.map((c, idx) =>
        `<button onclick="runCmd(${idx})" class="w-full text-left px-3 py-2 rounded text-xs hover:bg-elevated hover:text-lime transition">${esc(c.label)}</button>`
      ).join('');
    }

    function runCmd(idx) {
      closeModal('cmdModal');
      state.filteredCmds[idx]?.run();
    }

    document.addEventListener('keydown', e => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); openCmdPalette(); }
      else if (e.key === 'Escape') { ['cmdModal','activityModal','muscleModal','guideModal','mobileMenuModal'].forEach(closeModal); }
    });

    async function refreshAll() {
      try {
        await Promise.all([
          loadOverview(),
          loadVolumeChart(),
          loadMusclesChartAndMap(),
          loadHeatmap(),
          loadExercisesAndE1rm(),
          loadAnalyticsCharts(),
          loadInsights(),
          loadActivities(),
          loadPRs(),
        ]);
        setConnStatus(true);
      } catch (e) {
        if (e.message !== 'unauthorized') setConnStatus(false);
      }
    }

    window.addEventListener('DOMContentLoaded', () => {
      document.getElementById('rdDate').value = new Date().toISOString().slice(0, 10);
      document.querySelectorAll('.nav-item, .mob-item').forEach(btn => {
        btn.addEventListener('click', () => { if (btn.dataset.tab) switchTab(btn.dataset.tab); });
      });
      document.querySelectorAll('.range-btn').forEach(btn => {
        btn.addEventListener('click', async () => {
          document.querySelectorAll('.range-btn').forEach(b => b.className = 'range-btn px-2 py-1 rounded text-[11px] font-mono text-txtMuted hover:text-txtPrimary');
          btn.className = 'range-btn px-2 py-1 rounded text-[11px] font-mono bg-elevated text-lime border border-lime/30';
          state.daysRange = Number(btn.dataset.range);
          await Promise.all([loadMusclesChartAndMap(), loadAnalyticsCharts()]);
          toast(`Range updated to ${btn.textContent}`, true);
        });
      });

      switchTab('overview');
      lucide.createIcons();
      refreshAll();
    });
  </script>
</body>
</html>
"""
