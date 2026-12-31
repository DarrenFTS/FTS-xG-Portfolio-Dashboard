"""
FTS xG Betting Systems — CONFIRMED FINAL PORTFOLIO
Verified against FTS_Advanced_Results_xG_21-26.xlsx (35,412 rows)

PreMatch file column mapping (Sheet1, 2 header rows, data from row 3):
  Match xG (6G) : Col AI (idx 34)
  FH xGTot (6G) : Col AE (idx 30)
  U1.5 Lay Odds : Col CK (idx 88)
  O2.5 Back Odds: Col CG (idx 84)
  O3.5 Lay Odds : Col CR (idx 95)
  FHG Lay Odds  : Col DE (idx 108)

4 systems · 30 leagues · 3,080 bets · +628.10 pts · +20.39% ROI
All leagues: ROI>=10%, max 1 neg season, DD>=-30 pts, min 50 bets
"""
import pandas as pd
import numpy as np
from dataclasses import dataclass
from typing import List, Dict, Tuple


@dataclass
class BetSignal:
    date: str
    time: str
    league: str
    home: str
    away: str
    system: str
    system_key: str
    bet_type: str
    xg_col: str
    xg_value: float
    rule: str
    odds: float
    hist_roi: float


# ── PreMatch file column mapping (Sheet1, 2 header rows, data from row index 2) ─
# Confirmed against FTSAdvanced-PreMatch.xlsx — different layout to Results file
COL_MAP = {
    'date':         0,    # Col A
    'time':         1,    # Col B
    'league':       3,    # Col D — Competition
    'home':         4,    # Col E — Home Team
    'away':         5,    # Col F — Away Team
    'g6_fh_xg':    30,   # Col AE — 1st Half xGTot (6 Game Model)
    'g6_match_xg': 34,   # Col AI — Match xG (6 Game Model)
    'supremacy':   58,   # Col BG — Season Home xG Supremacy
    'draw_odds':   79,   # Col CB — Draw Back Odds
    'o25_back':    84,   # Col CG — O2.5 Back Odds
    'u15_lay':     88,   # Col CK — U1.5 Lay Odds
    'o35_lay':     95,   # Col CR — O3.5 Lay Odds
    'fhu05_lay':  108,   # Col DE — FHGU0.5 Lay Odds
}


# ── Historical ROI per (league, system_key) from real database ────────────────
HIST_ROI = {
    # Lay U1.5
    ("Swedish Allsvenskan",      "Lay_U15"): 50.58,
    ("Polish Ekstraklasa",       "Lay_U15"): 47.52,
    ("German Bundesliga 2",      "Lay_U15"): 39.06,
    ("Danish Superligaen",       "Lay_U15"): 34.92,
    ("Belgian Premier League",   "Lay_U15"): 21.98,
    ("Italian Serie A",          "Lay_U15"): 19.51,
    ("Scottish Premiership",     "Lay_U15"): 11.77,
    # Back O2.5
    ("Irish Premier League",     "Back_O25"): 36.88,
    ("English Championship",     "Back_O25"): 20.87,
    ("Polish Ekstraklasa",       "Back_O25"): 14.82,
    ("Portuguese Primeira Liga", "Back_O25"): 16.38,
    ("Italian Serie A",          "Back_O25"): 14.91,
    ("Spanish Primera Division", "Back_O25"): 12.40,
    ("Dutch Eredivisie",         "Back_O25"): 11.14,
    # Lay O3.5
    ("Spanish Segunda Division", "Lay_O35"): 48.04,
    ("German Bundesliga 2",      "Lay_O35"): 16.20,
    ("Spanish Primera Division", "Lay_O35"): 15.97,
    ("Belgian Premier League",   "Lay_O35"): 13.53,
    ("Dutch Eerste Divisie",     "Lay_O35"): 13.16,
    ("French Ligue 1",           "Lay_O35"): 10.90,
    ("English Championship",     "Lay_O35"): 10.45,
    # FHG Lay U0.5
    ("Danish Superligaen",       "Lay_FHU05"): 51.66,
    ("Polish Ekstraklasa",       "Lay_FHU05"): 30.75,
    ("Portuguese Primeira Liga", "Lay_FHU05"): 29.49,
    ("French Ligue 1",           "Lay_FHU05"): 23.00,
    ("Dutch Eredivisie",         "Lay_FHU05"): 21.92,
    ("German Bundesliga",        "Lay_FHU05"): 18.69,
    ("English Championship",     "Lay_FHU05"): 13.08,
}


def load_fixture_file(filepath: str) -> pd.DataFrame:
    """Load and normalise an FTS Advanced PreMatch Excel file."""
    raw = pd.read_excel(filepath, sheet_name='Sheet1', header=None)
    df  = raw.iloc[2:].copy().reset_index(drop=True)
    df  = df.rename(columns={v: k for k, v in COL_MAP.items()})
    for c in ['g6_fh_xg', 'g6_match_xg', 'u15_lay', 'o25_back', 'o35_lay', 'fhu05_lay',
                  'supremacy', 'draw_odds']:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors='coerce')
    df['date'] = pd.to_datetime(df['date'], errors='coerce')
    return df


# ── Paused leagues (Daily Selector skips these) ───────────────────────────────
# (system_key, league). Keep in step with PAUSED in systems/portfolio_builder.py.
# To restart a league, delete its line here and there.
PAUSED = {
    ("Lay_U15",  "Scottish Premiership"),      # paused 31 Dec 2026
    ("Back_O25", "Spanish Primera Division"),  # paused 31 Dec 2026
    ("Back_O25", "Dutch Eredivisie"),          # paused 31 Dec 2026
    ("Lay_O35",  "French Ligue 1"),            # paused 31 Dec 2026
}


class BaseSystem:
    system_key:   str   = ''
    system_label: str   = ''
    bet_type:     str   = 'LAY'
    xg_col:       str   = 'g6_match_xg'
    odds_col:     str   = ''
    odds_min:     float = 1.0
    odds_max:     float = 6.0
    # leagues: {name: (op, threshold)}  op = '>=' or '<='
    leagues: Dict = {}

    def check_odds(self, odds) -> bool:
        try:
            o = float(odds)
        except (TypeError, ValueError):
            return False
        return not np.isnan(o) and self.odds_min < o <= self.odds_max

    def check_xg(self, xg, league: str) -> Tuple[bool, str]:
        rule = self.leagues.get(league)
        if rule is None:
            return False, ''
        op, thresh = rule
        try:
            xg_f = float(xg)
        except (TypeError, ValueError):
            return False, ''
        if np.isnan(xg_f):
            return False, ''
        if op == '>=' and xg_f >= thresh:
            return True, f">= {thresh:.2f}"
        if op == '<=' and xg_f <= thresh:
            return True, f"<= {thresh:.2f}"
        return False, ''

    def scan(self, fixtures: pd.DataFrame) -> List[BetSignal]:
        signals = []
        for _, row in fixtures.iterrows():
            league = str(row.get('league', '') or '')
            if league not in self.leagues:
                continue
            if (self.system_key, league) in PAUSED:
                continue
            xg   = row.get(self.xg_col, np.nan)
            odds = row.get(self.odds_col, np.nan)
            xg_ok, rule_str = self.check_xg(xg, league)
            if not xg_ok or not self.check_odds(odds):
                continue
            signals.append(BetSignal(
                date=str(row.get('date', ''))[:10],
                time=str(row.get('time', '')),
                league=league,
                home=str(row.get('home', '')),
                away=str(row.get('away', '')),
                system=self.system_label,
                system_key=self.system_key,
                bet_type=self.bet_type,
                xg_col=self.xg_col,
                xg_value=round(float(xg), 2),
                rule=rule_str,
                odds=round(float(odds), 2),
                hist_roi=HIST_ROI.get((league, self.system_key), 0.0),
            ))
        return signals


# ── System 1: Lay U1.5 ────────────────────────────────────────────────────────
class LayU15System(BaseSystem):
    """
    Lay Under 1.5 Goals
    7 leagues · 858 bets · +215.53 pts · +25.12% ROI
    Filter: Match xG (Col N) >= threshold · Lay odds (Col BS) 1.00–6.00
    """
    system_key   = 'Lay_U15'
    system_label = 'Lay U1.5'
    bet_type     = 'LAY'
    xg_col       = 'g6_match_xg'
    odds_col     = 'u15_lay'
    odds_min, odds_max = 1.0, 6.0
    leagues = {
        "Swedish Allsvenskan":    ('>=', 4.00),  # +50.58% ROI  3/4 seasons
        "Polish Ekstraklasa":     ('>=', 4.25),  # +47.52% ROI  4/5 seasons
        "German Bundesliga 2":    ('>=', 4.25),  # +39.06% ROI  4/5 seasons
        "Danish Superligaen":     ('>=', 3.75),  # +34.92% ROI  4/5 seasons
        "Belgian Premier League": ('>=', 3.75),  # +21.98% ROI  4/5 seasons
        "Italian Serie A":        ('>=', 4.50),  # +19.51% ROI  4/5 seasons
        "Scottish Premiership":   ('>=', 2.75),  # +11.77% ROI  4/5 seasons
    }


# ── System 2: Back O2.5 ───────────────────────────────────────────────────────
class BackO25System(BaseSystem):
    """
    Back Over 2.5 Goals
    7 leagues · 519 bets · +87.11 pts · +16.78% ROI
    Filter: Match xG (Col N) >= threshold
    Qualifying odds: 1.50–2.50 | Buffer for daily shortlist: 1.40–2.80
    """
    system_key   = 'Back_O25'
    system_label = 'Back O2.5'
    bet_type     = 'BACK'
    xg_col       = 'g6_match_xg'
    odds_col     = 'o25_back'
    odds_min, odds_max = 1.40, 2.80  # Buffer range for shortlist
    ODDS_QUALIFY_MIN   = 1.50        # Hard qualifying bounds
    ODDS_QUALIFY_MAX   = 2.50
    leagues = {
        "Irish Premier League":    ('>=', 3.75),  # +36.88% ROI  3/4 seasons
        "English Championship":    ('>=', 4.75),  # +20.87% ROI  4/5 seasons
        "Polish Ekstraklasa":      ('>=', 4.25),  # +14.82% ROI  4/5 seasons
        "Portuguese Primeira Liga":('>=', 4.50),  # +16.38% ROI  4/5 seasons
        "Italian Serie A":         ('>=', 4.50),  # +14.91% ROI  4/5 seasons
        "Spanish Primera Division":('>=', 3.75),  # +12.40% ROI  4/5 seasons
        "Dutch Eredivisie":        ('>=', 4.50),  # +11.14% ROI  4/5 seasons
    }


# ── System 3: Lay O3.5 ────────────────────────────────────────────────────────
class LayO35System(BaseSystem):
    """
    Lay Over 3.5 Goals
    7 leagues · 889 bets · +137.98 pts · +15.52% ROI
    Filter: Match xG (Col N) >= or <= threshold · Lay odds (Col CB) 1.00–6.00
    LOW xG (<=): lay when few goals expected
    HIGH xG (>=): lay when both teams attack freely
    No Poisson value filter.
    """
    system_key   = 'Lay_O35'
    system_label = 'Lay O3.5'
    bet_type     = 'LAY'
    xg_col       = 'g6_match_xg'
    odds_col     = 'o35_lay'
    odds_min, odds_max = 1.0, 6.0
    leagues = {
        # HIGH xG
        "Spanish Segunda Division": ('>=', 4.25),  # +48.04% ROI  5/5 seasons
        "Dutch Eerste Divisie":     ('>=', 4.75),  # +13.16% ROI  4/5 seasons
        "French Ligue 1":           ('>=', 4.75),  # +10.90% ROI  4/5 seasons
        # LOW xG
        "German Bundesliga 2":      ('<=', 1.75),  # +16.20% ROI  4/5 seasons
        "Spanish Primera Division": ('<=', 1.25),  # +15.97% ROI  4/5 seasons
        "Belgian Premier League":   ('<=', 2.00),  # +13.53% ROI  5/5 seasons
        "English Championship":     ('<=', 1.25),  # +10.45% ROI  4/5 seasons
    }


# ── System 4: FHG Lay U0.5 ───────────────────────────────────────────────────
class LayFHU05System(BaseSystem):
    """
    First Half Goals — Lay Under 0.5
    7 leagues · 694 bets · +174.33 pts · +25.12% ROI
    Filter: FH xGTot (Col J) >= threshold · Lay odds (Col CG) 1.00–6.00
    """
    system_key   = 'Lay_FHU05'
    system_label = 'FHG Lay U0.5'
    bet_type     = 'LAY'
    xg_col       = 'g6_fh_xg'
    odds_col     = 'fhu05_lay'
    odds_min, odds_max = 1.0, 6.0
    leagues = {
        "Danish Superligaen":      ('>=', 2.50),  # +51.66% ROI  4/5 seasons
        "Polish Ekstraklasa":      ('>=', 2.25),  # +30.75% ROI  4/5 seasons
        "Portuguese Primeira Liga":('>=', 2.25),  # +29.49% ROI  5/5 seasons
        "French Ligue 1":          ('>=', 2.50),  # +23.00% ROI  4/5 seasons
        "Dutch Eredivisie":        ('>=', 2.00),  # +21.92% ROI  4/5 seasons
        "German Bundesliga":       ('>=', 2.50),  # +18.69% ROI  5/5 seasons
        "English Championship":    ('>=', 2.50),  # +13.08% ROI  4/5 seasons
    }


# ── Registry ──────────────────────────────────────────────────────────────────
# ALL_SYSTEMS defined at end of file after BackDrawSystem


def scan_all_systems(fixtures: pd.DataFrame) -> List[BetSignal]:
    """Run all 5 systems against a fixture DataFrame. Returns sorted signal list."""
    signals = []
    for system in ALL_SYSTEMS:
        signals.extend(system.scan(fixtures))
    signals.sort(key=lambda s: (s.date, s.time, s.league, s.home, s.system))
    return signals


def signals_to_dataframe(signals: List[BetSignal]) -> pd.DataFrame:
    """Convert BetSignal list to a display DataFrame."""
    if not signals:
        return pd.DataFrame()
    return pd.DataFrame([{
        'Date':          s.date,
        'Time':          s.time,
        'League':        s.league,
        'Home':          s.home,
        'Away':          s.away,
        'Market':        s.system,
        '6G xG':         s.xg_value,
        'Rule':          s.rule,
        'Odds':          s.odds,
        'Hist ROI':      f"+{s.hist_roi:.2f}%",
        'Bet Type':      s.bet_type,
        '_system_key':   s.system_key,
        '_hist_roi_raw': s.hist_roi,
    } for s in signals])


# ══════════════════════════════════════════════════════════════════════════════
# SYSTEM STATUS — live betting vs paper/test tracking
# Updated: June 2026
SYSTEM_STATUS = {
    "Lay U1.5":      "LIVE",   # Active live betting
    "Back O2.5":     "LIVE",   # Active live betting
    "Lay O3.5":      "LIVE",   # Active live betting
    "FHG Lay U0.5":  "LIVE",   # Active live betting
    "Back the Draw": "TEST",   # Paper/test mode — 2026-27 season gate in effect
}

# BACK THE DRAW SYSTEM
# ══════════════════════════════════════════════════════════════════════════════

# Historical ROI per league (all qualifying seasons combined)
HIST_ROI_BTD = {
    "Belgian Premier League":    19.12,
    "Dutch Eerste Divisie":      23.10,
    "Dutch Eredivisie":          79.86,
    "English Premier League":     3.37,
    "French Ligue 1":           -27.31,
    "German Bundesliga":         26.89,
    "German Bundesliga 2":       28.15,
    "Italian Serie A":           91.59,
    "Polish Ekstraklasa":         4.90,
    "Scottish Premiership":     125.31,
    "Spanish Primera Division": -67.27,
    "Swiss Super League":        44.63,
}

# Rule 3 gate: prior season (2024-25) 0-0 rate < 6.0%
# Update each season from btd_00_rates.csv
BTD_SEASON_GATE = {
    # 2026-27 season gate — based on completed 2025-26 0-0 rates (threshold: < 6.0%)
    # 6 qualifying | 6 excluded | Updated June 2026
    "Belgian Premier League":    False,  # 7.50% EXCLUDED
    "Dutch Eerste Divisie":      True,   # 3.64% QUALIFIES ← NEW
    "Dutch Eredivisie":          True,   # 1.98% QUALIFIES
    "English Premier League":    False,  # 7.77% EXCLUDED  ← LEAVING
    "French Ligue 1":            False,  # 7.44% EXCLUDED  ← LEAVING
    "German Bundesliga":         True,   # 4.53% QUALIFIES ← NEW
    "German Bundesliga 2":       True,   # 5.76% QUALIFIES ← NEW
    "Italian Serie A":           False,  # 9.00% EXCLUDED
    "Polish Ekstraklasa":        False,  # 7.69% EXCLUDED  ← LEAVING
    "Scottish Premiership":      False,  # 8.06% EXCLUDED  ← LEAVING
    "Spanish Primera Division":  True,   # 4.14% QUALIFIES
    "Swiss Super League":        True,   # 4.84% QUALIFIES
}

BTD_ALL_LEAGUES = list(BTD_SEASON_GATE.keys())


class BackDrawSystem(BaseSystem):
    """
    Back the Draw System
    12 cross-season European leagues | 595 bets | +178.77 pts | +30.05% ROI
    Rules:
      1. League eligibility — 12 specified cross-season European leagues
      2. Season Home Supremacy xG (col BG PreMatch, col AH Results): >= 0.25 and <= 0.55
      3. Prior season 0-0 rate < 6.0% — from BTD_SEASON_GATE (updated each season)
      4. Draw back odds (col CB PreMatch, col BE Results) >= 3.60
         Daily shortlist buffer: >= 3.30
    """
    system_label    = 'Back the Draw'
    system_key      = 'Back_Draw'
    bet_type        = 'back'
    SUP_MIN         = 0.25
    SUP_MAX         = 0.55
    ODDS_QUALIFY    = 3.60   # Hard qualifying threshold
    ODDS_BUFFER     = 3.30   # Buffer for daily shortlist

    def scan(self, fixtures: pd.DataFrame) -> list:
        signals = []
        for league in BTD_ALL_LEAGUES:
            # Rule 3: season gate
            if not BTD_SEASON_GATE.get(league, False):
                continue
            ldf = fixtures[fixtures['league'] == league].copy()
            if len(ldf) == 0:
                continue
            # Rule 2: supremacy window
            ldf = ldf.dropna(subset=['supremacy','draw_odds'])
            ldf = ldf[(ldf['supremacy'] >= self.SUP_MIN) &
                      (ldf['supremacy'] <= self.SUP_MAX)]
            # Rule 4: draw odds buffer (>= 3.30 for shortlist)
            ldf = ldf[ldf['draw_odds'] >= self.ODDS_BUFFER]
            if len(ldf) == 0:
                continue
            hist_roi = HIST_ROI_BTD.get(league, 0.0)
            for _, row in ldf.iterrows():
                is_buffer = float(row['draw_odds']) < self.ODDS_QUALIFY
                signals.append(BetSignal(
                    date=str(row.get('date', '')),
                    time=str(row.get('time', '')),
                    league=league,
                    home=str(row.get('home', '')),
                    away=str(row.get('away', '')),
                    system=self.system_label,
                    system_key=self.system_key,
                    bet_type=self.bet_type,
                    xg_col='Season Supremacy xG',
                    xg_value=round(float(row['supremacy']), 3),
                    rule=f"Sup {self.SUP_MIN}\u2013{self.SUP_MAX} | {'BUFFER' if is_buffer else 'QUALIFIES'}",
                    odds=round(float(row['draw_odds']), 3),
                    hist_roi=hist_roi,
                ))
        return signals


ALL_SYSTEMS = [
    LayU15System(),
    BackO25System(),
    LayO35System(),
    LayFHU05System(),
    BackDrawSystem(),
]
