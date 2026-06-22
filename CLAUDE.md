# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project overview

A desktop Pomodoro Timer built with Python tkinter. Single-file application (`pomodoro.py`) with dark theme, circular progress ring, and config persistence.

## Run

```bash
python pomodoro.py
```

No dependencies beyond Python standard library. Requires tkinter (bundled with most Python distributions).

## Architecture

**Single file** — `pomodoro.py` contains the entire application (~780 lines). Four main sections:

1. **Constants & config** (lines 1–75) — Color scheme dict `C`, config load/save via JSON to `~/.pomodoro-timer/config.json`
2. **`CircularProgressRing`** (lines 92–154) — Renders the circular progress arc on a Canvas. Uses `create_arc` (not `create_oval`) with `style="arc"`, `start=90`, and negative `extent` for clockwise progress from 12 o'clock.
3. **`PomodoroTimer`** (lines 158–632) — Main app class. Manages state (`is_work`, `is_running`, `remaining_seconds`, `completed_sessions`), builds all UI via `_build_ui()`, and runs a 1-second ticker via `root.after()`. Phase switching between work → break → long break is handled by `_switch_phase()`.
4. **`SettingsWindow`** (lines 635–762) — Modal settings dialog (`Toplevel`) with spinner controls for work/break/long-break durations and session count before long break.

## Python 3.14 tkinter note

Python 3.14 removed `style`, `start`, and `extent` options from `create_oval`. Always use `create_arc` for arc drawing — `create_oval` only accepts `fill`, `outline`, `width`, `tags`.

## Window geometry

Window is fixed at `340x580`, non-resizable. The circular control button (play/pause) is 56×56 px. If adjusting layout, ensure all elements fit within the 580px height — the button was previously cut off at 500px.
