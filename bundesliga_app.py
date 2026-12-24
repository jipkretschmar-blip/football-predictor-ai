"""Professionele Streamlit-interface voor Bundesliga Football AI."""
from pathlib import Path
import base64
import html
import sqlite3
from datetime import date

import pandas as pd
import streamlit as st

from src.football_ai.config import DATABASE_PATH, LIVE_API_ENABLED
from src.football_ai.repositories.database import connect, initialize_database
from src.football_ai.repositories.analytics import (
    analytics_overview, club_detail, club_list, club_roster, dashboard_summary, data_center,
    match_detail, match_list, player_detail, player_list, seasons,
)
from src.football_ai.models.legacy_bundesliga import bouw_model, poisson_kans, voorspel
from src.football_ai.services.openligadb_import import import_openligadb_season

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title="Bundesliga Football AI", page_icon="⚽", layout="wide", initial_sidebar_state="collapsed")

_hero_asset = ROOT / "assets" / "stadium-hero.jpg"
_hero_data = base64.b64encode(_hero_asset.read_bytes()).decode("ascii") if _hero_asset.exists() else ""
st.markdown(f"""
<style>
  :root {{ --ink:#f4f7fb; --muted:#94a3b8; --panel:#0d1725; --line:#1d2b3d; --cyan:#5be3f4; --green:#77edb5; }}
  [data-testid="stAppViewContainer"] {{ background:radial-gradient(ellipse at 70% -10%,#102a3c 0,transparent 36%),#070d15; color:var(--ink); }}
  [data-testid="stMain"] {{ background:transparent; }}
  [data-testid="stSidebar"] {{ background:linear-gradient(180deg,#0b1420,#080e17); border-right:1px solid #172536; }}
  [data-testid="stHeader"] {{ background:rgba(7,13,21,.76); }}
  [data-testid="stRadio"] > div[role="radiogroup"] {{ display:flex; flex-wrap:wrap; gap:7px; }}
  [data-testid="stRadio"] label {{ border:1px solid #20354a; border-radius:10px; background:#0e1926; padding:5px 10px; margin:0; transition:all .16s ease; }}
  [data-testid="stRadio"] label:hover {{ border-color:var(--cyan); background:#122436; }}
  [data-testid="stRadio"] label:has(input:checked) {{ border-color:#26cfae; background:linear-gradient(100deg,#123b3a,#102a37); color:#f8ffff; }}
  h1,h2,h3,h4 {{ letter-spacing:-.035em; color:#f5f8fc; }} h1 {{ font-weight:780; }}
  [data-testid="stMetric"] {{ background:linear-gradient(145deg,#101d2c,#0c1521); border:1px solid #1b2b3e; padding:12px 14px; border-radius:14px; box-shadow:0 7px 18px #0002; }}
  [data-testid="stMetricLabel"] {{ color:#9cacc0; font-size:.78rem; }} [data-testid="stMetricValue"] {{ color:#f4f7fb; font-weight:750; }}
  [data-testid="stVerticalBlockBorderWrapper"] {{ border-color:#203147!important; border-radius:18px; background:linear-gradient(145deg,rgba(17,29,44,.94),rgba(10,18,29,.94)); }}
  div.stButton > button {{ min-height:42px; border-radius:12px; border:1px solid #294158; background:#111e2c; color:#e7eff8; font-weight:650; transition:all .18s ease; }}
  div.stButton > button:hover {{ border-color:var(--cyan); color:#fff; background:#172b3b; transform:translateY(-1px); }}
  div.stButton > button[kind="primary"] {{ background:linear-gradient(100deg,#04c89b,#11a9cc); color:#04111b; border:0; }}
  [data-testid="stDataFrame"] {{ border:1px solid #203147; border-radius:14px; overflow:hidden; }}
  .top-brand {{ display:flex; align-items:center; gap:10px; font-weight:820; letter-spacing:-.04em; font-size:1.08rem; padding:5px 0 9px; }}
  .brand-ball {{ width:34px;height:34px;display:grid;place-items:center;border-radius:11px;background:linear-gradient(140deg,#20dfb2,#3bc5e8);color:#06121b;font-size:1.1rem;box-shadow:0 0 22px #14d2b557; }}
  .top-meta {{ color:#8192a5;font-size:.73rem;letter-spacing:.13em;text-transform:uppercase; }}
  .hero-home {{ min-height:252px; position:relative; overflow:hidden; border:1px solid #264056; border-radius:20px; padding:22px 26px; margin:0 0 14px; background:linear-gradient(90deg,rgba(5,13,22,.95) 0%,rgba(5,13,22,.82) 48%,rgba(5,13,22,.20) 100%),linear-gradient(0deg,rgba(4,11,19,.58),transparent 55%),url('data:image/jpeg;base64,{_hero_data}') center 54%/cover; box-shadow:0 14px 40px #0004; }}
  .hero-content {{ max-width:790px; position:relative; z-index:1; }}
  .eyebrow {{ color:var(--green); text-transform:uppercase; font-size:.70rem; font-weight:800; letter-spacing:.16em; }}
  .hero-home h1 {{ margin:.45rem 0 .5rem; font-size:clamp(2rem,4vw,3.2rem); line-height:1.03; }}
  .hero-home p,.muted {{ color:#a3b0c1; margin:0; }}
  .hero-match {{ margin-top:17px; display:flex; align-items:center; gap:14px; flex-wrap:wrap; }}
  .hero-team {{ font-size:clamp(1.02rem,2vw,1.35rem); font-weight:760; color:white; }}
  .team-token {{ display:inline-grid; place-items:center; width:40px;height:40px;border-radius:50%;border:1px solid #5be3f488;background:#10293a;color:#74e9ef;font-size:.83rem;font-weight:800;margin-right:9px; }}
  .versus {{ color:#93a5b8;font-size:.74rem;letter-spacing:.15em;font-weight:700; }}
  .hero-prob {{ margin-top:12px; display:flex; gap:7px; flex-wrap:wrap; }}
  .prob-chip {{ padding:8px 12px;border:1px solid #81a1b733;border-radius:11px;background:#07121c99;color:#eaf5fa;font-size:.83rem; }}
  .prob-chip b {{ color:var(--green); }}
  .hero-empty {{ color:#b6c4d2; padding:14px 0; }}
  .section-kicker {{ color:var(--cyan);text-transform:uppercase;letter-spacing:.13em;font-size:.68rem;font-weight:800;margin:0 0 .3rem; }}
  .section-title {{ font-size:1.35rem;font-weight:760;letter-spacing:-.035em;margin:.1rem 0 .35rem; }}
  .section-subtitle {{ color:var(--muted);font-size:.84rem;margin:0 0 11px; }}
  .score-box {{ background:linear-gradient(145deg,#111f30,#0c1521);border:1px solid #22364b;border-radius:14px;padding:12px;text-align:center; }}
  .score {{ font-size:2rem;font-weight:800;color:#fff; }}
  .match-card {{ border:1px solid #203247;border-radius:14px;padding:12px 14px;background:linear-gradient(145deg,#101b29,#0a121d);margin:0 0 8px; }}
  .match-date {{ color:#91a1b3;font-size:.75rem;letter-spacing:.04em; }}
  .match-pair {{ display:flex;justify-content:space-between;align-items:center;gap:8px;margin:8px 0;font-weight:750; }}
  .match-score {{ font-size:1.08rem;color:var(--green);white-space:nowrap; }}
  .mini-probs {{ font-size:.76rem;color:#bac6d3;border-top:1px solid #1c2a3a;padding-top:10px; }}
  .timeline-item {{ border-left:2px solid #27cda6;padding:5px 0 8px 14px;margin:0 0 4px 8px;color:#dce7f1; }}
  .timeline-minute {{ color:var(--green);font-weight:700;margin-right:10px; }}
  .source-pill {{ display:inline-block;padding:4px 10px;border:1px solid #35516b;border-radius:99px;color:#c5d5e4;font-size:.74rem;background:#102031; }}
  .unknown-pill {{ display:inline-block;padding:4px 10px;border:1px solid #78643a;border-radius:99px;color:#e5cc8e;font-size:.74rem;background:#241d12; }}
  .profile-hero {{ display:flex;align-items:center;gap:14px;padding:15px;border-radius:15px;border:1px solid #20354a;background:linear-gradient(120deg,#122437,#0d1622);margin:7px 0 13px; }}
  .profile-avatar {{ width:52px;height:52px;flex:none;border-radius:15px;display:grid;place-items:center;background:linear-gradient(145deg,#173e50,#16342c);color:#86edcf;font-size:1.25rem;font-weight:850; }}
  .profile-title {{ font-size:1.4rem;font-weight:790;color:#f5f8fb; }}
  .profile-copy {{ color:#94a4b7;font-size:.85rem;margin-top:3px; }}
  .pitch-unknown {{ min-height:180px;border:1px dashed #29445a;border-radius:18px;background:repeating-linear-gradient(90deg,#0a1e1e,#0a1e1e 24px,#0b2220 24px,#0b2220 48px);display:grid;place-items:center;color:#adbec6;text-align:center;padding:20px; }}
  @media(max-width:760px) {{ .hero-home{{padding:18px;min-height:220px;border-radius:16px}} .hero-home h1{{font-size:1.9rem}} .match-pair{{font-size:.88rem}} .profile-hero{{padding:12px}} [data-testid="stMetric"]{{padding:10px}} }}
</style>
""", unsafe_allow_html=True)


def _read(fn, *args, **kwargs):
    with connect(DATABASE_PATH) as con:
        return fn(con, *args, **kwargs)


@st.cache_data(ttl=45, show_spinner=False)
def _cached_players(db_path, search=None, club_id=None, position=None, season_id=None):
    with connect(db_path) as con:
        return player_list(con, search, club_id, position, season_id)


def _shown(frame):
    """Return a presentation copy with unavailable values clearly labelled."""
    return frame.where(pd.notna(frame), "Niet beschikbaar")


def _age_label(birth_date):
    try:
        born = date.fromisoformat(str(birth_date)[:10])
        today = date.today()
        years = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
        return str(years)
    except (TypeError, ValueError):
        return "Niet beschikbaar"


def _season_choices(frame):
    return [(None, "Alle seizoenen")] + [(int(r.id), str(r.name)) for r in frame.itertuples()]


def _season_select(frame, key, label="Seizoen"):
    choices = _season_choices(frame)
    selected = st.selectbox(label, choices, format_func=lambda item: item[1], key=key)
    return selected[0]


def _empty(message):
    st.info(message)


def _table(frame, empty_message="Nog geen gegevens beschikbaar.", height=None):
    if frame is None or frame.empty:
        _empty(empty_message)
    else:
        if height is None:
            st.dataframe(frame, hide_index=True, width="stretch")
        else:
            st.dataframe(frame, hide_index=True, width="stretch", height=height)


def _headline(kicker, title, description):
    st.markdown(f'<div class="section-kicker">{html.escape(str(kicker))}</div><div class="section-title">{html.escape(str(title))}</div><div class="section-subtitle">{html.escape(str(description))}</div>', unsafe_allow_html=True)


def _set_page(page):
    st.session_state["nav_page"] = page


def _open_match(match_id):
    st.session_state["nav_page"] = "Home"
    st.session_state["match_to_open"] = int(match_id)


def _model_context(matches):
    frame = matches[(matches.status == "finished") & matches.home_score.notna() & matches.away_score.notna()].rename(
        columns={"kickoff_utc":"Date","home_name":"HomeTeam","away_name":"AwayTeam","home_score":"FTHG","away_score":"FTAG"})
    if frame.empty:
        return frame, None
    try:
        return frame, bouw_model(frame)
    except (ValueError, ZeroDivisionError, KeyError):
        return frame, None


def _prediction(context, home, away):
    if context is None or home == away:
        return None
    avg_home, avg_away, team_stats = context
    if home not in team_stats or away not in team_stats:
        return None
    try:
        return voorspel(home, away, avg_home, avg_away, team_stats)
    except (KeyError, ValueError, ZeroDivisionError, OverflowError):
        return None


def _match_card(row, context, key):
    home, away = str(row.home_name), str(row.away_name)
    kickoff = html.escape(str(row.kickoff_utc or "Datum onbekend")[:16].replace("T", " · "))
    p = _prediction(context, home, away) if row.status != "finished" else None
    if row.status == "finished" and pd.notna(row.home_score) and pd.notna(row.away_score):
        result = f"{int(row.home_score)} — {int(row.away_score)}"
        prediction_line = "Afgeronde wedstrijd · uitslag uit database"
    elif p is not None:
        result = "VS"
        prediction_line = f"Thuis <b>{p[2]:.0%}</b> · Gelijk <b>{p[3]:.0%}</b> · Uit <b>{p[4]:.0%}</b>"
    else:
        result = "VS"
        prediction_line = "Voorspelling niet beschikbaar voor deze combinatie"
    safe_home, safe_away = html.escape(home), html.escape(away)
    st.markdown(f'''<div class="match-card"><div class="match-date">{kickoff} UTC · {html.escape(str(row.status).upper())}</div>
      <div class="match-pair"><span>{safe_home}</span><span class="match-score">{result}</span><span>{safe_away}</span></div>
      <div class="mini-probs">{prediction_line}</div></div>''', unsafe_allow_html=True)
    st.button("Open analyse", key=f"{key}_{int(row.id)}", on_click=_open_match, args=(int(row.id),), use_container_width=True)


def _selected_label(frame, id_col, name_col, prompt, key, selected_id=None):
    if frame.empty:
        return None
    rows = [(int(r[id_col]), str(r[name_col])) for _, r in frame.iterrows()]
    index=next((i for i,row in enumerate(rows) if row[0]==selected_id),0) if selected_id is not None else 0
    choice = st.selectbox(prompt, rows, index=index, format_func=lambda x: x[1], key=key)
    return choice[0]


def _open_search_target(target):
    st.session_state["search_target"] = target
    st.session_state["nav_page"] = "Clubs & Spelers" if target[0] in {"Club","Speler"} else "Home"
    if target[0] == "Speler": st.session_state["directory_mode"] = "Spelers"
    elif target[0] == "Club": st.session_state["directory_mode"] = "Clubs"


def _open_player(player_id):
    st.session_state["player_id"] = player_id
    st.session_state["nav_page"] = "Clubs & Spelers"
    st.session_state["directory_mode"] = "Spelers"


def _render_match(mid):
    detail = _read(match_detail, mid)
    match, lineups, player_stats, stats, goals, timeline, changes, coverage = detail
    if match.empty:
        st.error("Deze wedstrijd staat niet in de database."); return
    row = match.iloc[0]
    st.markdown(f'<div class="section-kicker">{row["competition"]} · {row["season"]}</div>', unsafe_allow_html=True)
    left, center, right = st.columns([4,2,4])
    with left: st.markdown(f'<div class="score-box"><b>{row["home_name"]}</b></div>', unsafe_allow_html=True)
    with center:
        score = f'{int(row["home_score"])} – {int(row["away_score"])}' if pd.notna(row["home_score"]) and pd.notna(row["away_score"]) else "vs"
        st.markdown(f'<div class="score-box"><div class="score">{score}</div><span class="muted">{row["status"]}</span></div>', unsafe_allow_html=True)
    with right: st.markdown(f'<div class="score-box"><b>{row["away_name"]}</b></div>', unsafe_allow_html=True)
    st.caption(f'Datum en tijd (UTC): {row["kickoff_utc"] or "niet beschikbaar"}')
    tabs = st.tabs(["Overzicht", "Opstellingen", "Tijdlijn", "Statistieken", "Datastatus"])
    with tabs[0]:
        g1,g2=st.columns(2)
        with g1:
            st.markdown("#### Goals en assists")
            _table(goals, "Geen doelpunt-events beschikbaar. Assists worden alleen getoond wanneer ze expliciet zijn gekoppeld.")
        with g2:
            st.markdown("#### Wissels")
            _table(changes, "Geen gekoppelde wisselrecords beschikbaar.")
            if not timeline.empty and timeline.event_type.astype(str).str.lower().eq("substitution").any():
                st.caption("De timeline noemt één speler bij een wissel-event. In- en uitgaande speler worden niet afgeleid.")
        st.markdown("#### Spelersstatistieken")
        _table(player_stats, "Geen spelersstatistieken beschikbaar.")
    with tabs[1]:
        if lineups.empty:
            st.markdown('<div class="pitch-unknown"><div><div style="font-size:1.4rem;font-weight:750;color:#e3f1ef">Opstellingen onbekend</div><div style="margin-top:7px">Er zijn geen bevestigde of verwachte spelers opgeslagen voor deze wedstrijd.</div></div></div>',unsafe_allow_html=True)
        else:
            a,b=st.columns(2)
            for col, club in ((a, row["home_name"]),(b,row["away_name"])):
                with col:
                    st.markdown(f"#### {club}")
                    subset=lineups[lineups.club==club]
                    st.markdown("**Basisspelers**"); _table(subset[subset.role=="starter"])
                    st.markdown("**Bankspelers**"); _table(subset[subset.role=="substitute"])
    with tabs[2]:
        if timeline.empty: _empty("Geen timeline beschikbaar of geïmporteerd.")
        else:
            for event in timeline.itertuples():
                minute = "?" if pd.isna(event.minute) else f"{int(event.minute)}′" + (f"+{int(event.extra_minute)}" if pd.notna(event.extra_minute) else "")
                subject=" · ".join(str(v) for v in (event.club,event.player) if pd.notna(v))
                st.markdown(f'<div class="timeline-item"><span class="timeline-minute">{minute}</span><b>{event.event_type}</b> {subject or ""} <span class="muted">{event.period or ""}</span></div>', unsafe_allow_html=True)
    with tabs[3]:
        _table(stats, "Geen wedstrijdstatistieken beschikbaar.")
        st.markdown("#### Spelersstatistieken per wedstrijd"); _table(player_stats)
    with tabs[4]: _table(coverage, "Er zijn nog geen veldcontroles voor deze wedstrijd opgeslagen.")


def _dashboard(summary, season_frame, matches):
    model_rows, context = _model_context(matches)
    upcoming = matches[matches.status.astype(str).str.lower().ne("finished") & matches.kickoff_utc.notna()].copy()
    if not upcoming.empty:
        upcoming = upcoming.sort_values(["kickoff_utc", "id"], ascending=True)
        featured = upcoming.iloc[0]
        p = _prediction(context, str(featured.home_name), str(featured.away_name))
        if p:
            probabilities = f'<div class="hero-prob"><span class="prob-chip">Thuis <b>{p[2]:.1%}</b></span><span class="prob-chip">Gelijk <b>{p[3]:.1%}</b></span><span class="prob-chip">Uit <b>{p[4]:.1%}</b></span><span class="prob-chip">Verwachte goals <b>{p[0]:.2f} – {p[1]:.2f}</b></span></div>'
            prediction_note = "Bestaand Poisson-model · historische scoredata als invoer"
        else:
            probabilities = '<div class="hero-empty">Deze teams hebben onvoldoende overeenkomstige historische modeldata. Er worden geen percentages getoond.</div>'
            prediction_note = "Modeluitkomst niet beschikbaar voor deze combinatie"
        home, away = html.escape(str(featured.home_name)), html.escape(str(featured.away_name))
        when = html.escape(str(featured.kickoff_utc or "Aftraptijd onbekend")[:16].replace("T", " · "))
        st.markdown(f'''<div class="hero-home"><div class="hero-content"><div class="eyebrow">Bundesliga · volgende wedstrijd</div>
          <h1>De wedstrijd.<br>De cijfers erachter.</h1><p>{when} UTC · {html.escape(str(featured.season))}</p>
          <div class="hero-match"><span class="hero-team"><span class="team-token">{home[:1]}</span>{home}</span><span class="versus">TEGEN</span><span class="hero-team"><span class="team-token">{away[:1]}</span>{away}</span></div>
          {probabilities}<p style="margin-top:11px;font-size:.75rem">{html.escape(prediction_note)}</p></div></div>''', unsafe_allow_html=True)
        st.button("Bekijk wedstrijdanalyse", type="primary", key="home_featured_analysis", on_click=_open_match, args=(int(featured.id),))
    else:
        st.markdown('''<div class="hero-home"><div class="hero-content"><div class="eyebrow">Bundesliga · Football AI</div><h1>Wedstrijden.<br>Data. Analyse.</h1><p>Lokale wedstrijddata en transparante modeluitkomsten.</p><div class="hero-empty">Er is geen aankomende fixture in de database. Bekijk de geïmporteerde wedstrijdhistorie.</div></div></div>''', unsafe_allow_html=True)

    cols=st.columns(4)
    for col,label,value in zip(cols,["Wedstrijden","Clubs","Waargenomen spelers","Spelerstats beschikbaar"],
                               [summary["matches"],summary["clubs"],summary["players"],summary["player_match_stats"]]):
        col.metric(label, f"{value:,}")
    st.caption("Spelers zijn alleen bekende bronwaarnemingen (hier: doelpuntenmakers), geen volledige selecties. Foto’s, actuele clubstatus, blessures en opstellingen zijn onbekend.")

    left,right=st.columns([1.55,1], gap="large")
    with left:
        st.markdown('<div class="section-kicker">Match centre</div><div class="section-title">Wedstrijden in beeld</div><div class="section-subtitle">Uitslagen en voorspellingen uit de lokale database.</div>',unsafe_allow_html=True)
        if not upcoming.empty:
            for row in upcoming.head(4).itertuples(): _match_card(row,context,"home_upcoming")
        else:
            recent=matches[matches.status.astype(str).str.lower().eq("finished")].head(4)
            if recent.empty: _empty("Er zijn nog geen wedstrijden geïmporteerd.")
            for row in recent.itertuples(): _match_card(row,context,"home_recent")
    with right:
        st.markdown('<div class="section-kicker">Datastatus</div><div class="section-title">Wat is bevestigd?</div><div class="section-subtitle">Ontbrekende velden blijven onbekend.</div>',unsafe_allow_html=True)
        st.markdown('<div class="score-box" style="text-align:left"><p><span class="source-pill">Wedstrijden</span> OpenLigaDB lokaal</p><p><span class="source-pill">Doelpunten</span> beschikbare events</p><p><span class="unknown-pill">Blessures</span> onbekend</p><p><span class="unknown-pill">Opstellingen</span> onbekend</p><p><span class="unknown-pill">Minuten / assists</span> onbekend</p></div>',unsafe_allow_html=True)
        st.markdown("### Seizoensdekking")
        _table(season_frame[["name","matches","finished_matches"]].rename(columns={"name":"Seizoen","matches":"Wedstrijden","finished_matches":"Afgerond"}) if not season_frame.empty else season_frame)
        st.caption("Lokale SQLite-database · geen automatische API-aanroepen bij het openen.")


def _home_page(summary, season_frame, all_matches, clubs, target):
    _headline("Bundesliga", "Home", "Kies clubs en seizoen voor historische wedstrijden. De aankomende wedstrijden staan eronder.")
    requested=st.session_state.pop("match_to_open",None)
    if requested is None and target and target[0]=="Wedstrijd": requested=target[1]
    if requested is not None:
        selected_match=all_matches.loc[all_matches.id==requested]
        if not selected_match.empty:
            requested_row=selected_match.iloc[0]
            season_option=next((choice for choice in _season_choices(season_frame) if choice[1]==requested_row.season),None)
            if season_option is not None: st.session_state["home_season"]=season_option
            st.session_state["home_club"]=str(requested_row.home_name)
            st.session_state["away_club"]=str(requested_row.away_name)
    a,b,c=st.columns([1.2,1,1])
    sid=a.selectbox("Seizoen",_season_choices(season_frame),format_func=lambda x:x[1],key="home_season")[0]
    team_names=sorted(set(all_matches.home_name.dropna().astype(str))|set(all_matches.away_name.dropna().astype(str)))
    if not team_names:
        _empty("Er zijn nog geen clubs in de wedstrijdendatabase.")
        _dashboard(summary,season_frame,all_matches)
        return
    home=b.selectbox("Thuisclub",team_names,key="home_club")
    away=c.selectbox("Uitclub",team_names,index=1 if len(team_names)>1 else 0,key="away_club")
    if home==away:
        st.warning("Kies twee verschillende clubs.")
    else:
        model_rows,context=_model_context(all_matches)
        p=_prediction(context,home,away)
        if p:
            m=st.columns(3)
            m[0].metric(f"Winst {home}",f"{p[2]:.1%}")
            m[1].metric("Gelijkspel",f"{p[3]:.1%}")
            m[2].metric(f"Winst {away}",f"{p[4]:.1%}")
            st.caption("Bestaand Poisson-model · bestaande berekeningen en percentagestructuur behouden.")
        else:
            st.info("Voor deze clubcombinatie is geen modeluitkomst beschikbaar.")
        history=_read(match_list,sid,status="finished")
        history=history[((history.home_name==home)&(history.away_name==away))|((history.home_name==away)&(history.away_name==home))]
        st.markdown("### Historische onderlinge wedstrijden")
        if history.empty:
            _empty("Geen afgeronde onderlinge wedstrijden in dit seizoen.")
        else:
            view=history[["id","kickoff_utc","home_name","away_name","home_score","away_score"]].rename(columns={
                "id":"ID","kickoff_utc":"Datum (UTC)","home_name":"Thuis","away_name":"Uit","home_score":"Goals thuis","away_score":"Goals uit"})
            _table(view,"Geen wedstrijdhistorie.",height=260)
            match_id=_selected_label(history,"id","home_name","Open historische wedstrijddetails","home_history_match",requested)
            if match_id is not None: _render_match(match_id)
    st.markdown("### Aankomende Bundesliga-wedstrijden")
    _dashboard(summary,season_frame,all_matches)


def _clubs_browser(clubs,season_frame,target):
    _headline("Bundesliga-directory","Clubs","Zoek clubs die voorkomen in het gekozen seizoen van de lokale wedstrijdhistorie.")
    season_options=_season_choices(season_frame)
    season_pick=st.selectbox("Seizoen",season_options,index=1 if len(season_options)>1 else 0,
                             format_func=lambda x:x[1],key="club_season")
    sid=season_pick[0]
    q=st.text_input("Zoek club",key="club_search")
    visible=_read(club_list,q or None,sid)
    _table(visible,"Geen clubs gevonden.")
    initial=target[1] if target and target[0]=="Club" else st.session_state.pop("club_id",None)
    club_id=_selected_label(visible,"id","name","Clubprofiel","club_select",initial)
    if club_id is None: return
    history,observed=_read(club_detail,club_id,sid)
    verified=_read(club_roster,club_id,sid) if sid is not None else pd.DataFrame()
    club_name=str(visible.loc[visible.id==club_id,"name"].iloc[0])
    st.markdown(f'<div class="profile-hero"><div class="profile-avatar">{html.escape(club_name[:1].upper())}</div><div><div class="profile-title">{html.escape(club_name)}</div><div class="profile-copy">Bundesliga · lokale wedstrijdhistorie</div></div></div>',unsafe_allow_html=True)
    st.markdown("### Wedstrijdhistorie")
    _table(history,"Geen wedstrijdhistorie voor dit seizoen.")
    st.markdown(f"### Spelersselectie · {html.escape(str(season_pick[1]))}")
    if verified.empty:
        st.info("Er zijn voor dit seizoen geen selectiegegevens geïmporteerd. Hieronder staan alleen historische bronwaarnemingen.")
    else:
        _table(_shown(verified.drop(columns=["id"],errors="ignore")),"Geen selectiespelers beschikbaar.")
        st.caption("Bronselectieregels; de volledigheid van de selectie is niet onafhankelijk bevestigd.")
        selected=_selected_label(verified,"id","name","Open spelersprofiel","verified_player_select")
        if selected is not None:
            st.button("Open geselecteerd profiel",on_click=_open_player,args=(selected,),key="open_verified_player")
    with st.expander("Historisch waargenomen spelersnamen · geen selectie"):
        _table(_shown(observed),"Geen spelersnamen waargenomen.")
        st.caption("Deze records komen uit wedstrijdgebeurtenissen of opstellingen en bewijzen niet dat de speler tot een volledige of actuele clubselectie behoort.")
        if not observed.empty:
            observed_id=_selected_label(observed,"id","name","Open waargenomen spelersrecord","observed_player_select")
            if observed_id is not None:
                st.button("Open waargenomen spelersrecord",on_click=_open_player,args=(observed_id,),key="open_observed_player")


def _players_browser(season_frame,target):
    _headline("Spelersdatabase","Spelers","Profielen tonen uitsluitend gegevens die daadwerkelijk in de lokale database zijn opgeslagen.")
    c1,c2=st.columns([2,1]); q=c1.text_input("Zoek speler",key="player_search")
    sid=c2.selectbox("Seizoen",_season_choices(season_frame),format_func=lambda x:x[1],key="player_season_filter")[0]
    observed=_cached_players(str(DATABASE_PATH),season_id=sid)
    club_filter,position_filter=st.columns(2)
    club_options=[(None,"Alle clubs")]+[(int(cid),str(name)) for cid,name in observed[["club_id","club"]].dropna().drop_duplicates().sort_values("club").itertuples(index=False,name=None)]
    club_id=club_filter.selectbox("Club",club_options,format_func=lambda x:x[1],key="player_club_filter")[0]
    positions=sorted(observed.position.dropna().astype(str).unique().tolist())
    position=position_filter.selectbox("Positie",[(None,"Alle posities")]+[(p,p) for p in positions],format_func=lambda x:x[1],key="player_position_filter")[0]
    visible=_cached_players(str(DATABASE_PATH),q or None,club_id,position,sid)
    initial=st.session_state.pop("player_id",None)
    if target and target[0]=="Speler": initial=target[1]
    if initial is not None and not visible.empty: visible=visible.sort_values(by="id",key=lambda s:s.map(lambda v:0 if v==initial else 1))
    display=visible.drop(columns=["id","club_id"],errors="ignore").rename(columns={
        "name":"Naam","position":"Positie","date_of_birth":"Geboortedatum","nationality":"Nationaliteit",
        "height_cm":"Lengte (cm)","club":"Club","club_source":"Clubstatus","shirt_number":"Rugnummer",
        "appearances":"Wedstrijden","minutes":"Minuten","goals":"Goals","assists":"Assists","starts":"Basisplaatsen",
        "bench_selections":"Bankvermeldingen","substitute_appearances":"Invalbeurten","yellow_cards":"Geel","red_cards":"Rood"})
    _table(_shown(display),"Geen spelers gevonden.")
    if not visible.empty:
        st.caption("Waargenomen bij doelpunt betekent uitsluitend dat de naam in zo’n wedstrijdgebeurtenis voorkomt. Alleen ‘Seizoensselectie’ duidt op een geïmporteerde selectieregel.")
        options=[(int(r.id),str(r.name)) for r in visible.itertuples()]
        compared=st.multiselect("Vergelijk spelers (max. 3)",options,format_func=lambda x:x[1],max_selections=3,key="player_compare")
        if compared:
            comparison=visible[visible.id.isin([x[0] for x in compared])].set_index("name")[
                ["position","appearances","minutes","goals","assists","starts","bench_selections","substitute_appearances","yellow_cards","red_cards"]].T
            st.markdown("#### Vergelijking"); _table(_shown(comparison.reset_index().rename(columns={"index":"Statistiek"})))
    pid=_selected_label(visible,"id","name","Spelersprofiel", "player_select",initial)
    if pid is None: return
    profile,matches,season_stats=_read(player_detail,pid,sid)
    if profile.empty: return
    p=profile.iloc[0]; row=visible.loc[visible.id==pid].iloc[0]
    player_name=str(p["name"])
    metadata=" · ".join(str(v) if pd.notna(v) else "Niet beschikbaar" for v in [row["club"],p["position"],p["nationality"]])
    st.markdown(f'<div class="profile-hero"><div class="profile-avatar">{html.escape(player_name[:1].upper())}</div><div><div class="profile-title">{html.escape(player_name)}</div><div class="profile-copy">{html.escape(metadata)}</div><div class="profile-copy">Geen foto toegevoegd; actuele status volgt alleen uit een selectiebron.</div></div></div>',unsafe_allow_html=True)
    details=[("Geboortedatum",p["date_of_birth"]), ("Leeftijd",_age_label(p["date_of_birth"]) if pd.notna(p["date_of_birth"]) else None),
             ("Lengte (cm)",p["height_cm"]),("Rugnummer",row["shirt_number"])]
    for offset in range(0,len(details),4):
        cols=st.columns(4)
        for col,(label,value) in zip(cols,details[offset:offset+4]):
            col.metric(label,"Niet beschikbaar" if pd.isna(value) else str(value))
    st.markdown("#### Seizoensstatistieken")
    _table(_shown(season_stats),"Geen seizoensstatistieken geïmporteerd.")
    stats=[("Wedstrijden",row["appearances"]),("Basisplaatsen",row["starts"]),("Bankvermeldingen",row["bench_selections"]),
           ("Invalbeurten",row["substitute_appearances"]),("Minuten",row["minutes"]),("Goals",row["goals"]),
           ("Assists",row["assists"]),("Gele kaarten",row["yellow_cards"]),("Rode kaarten",row["red_cards"])]
    for offset in range(0,len(stats),4):
        cols=st.columns(4)
        for col,(label,value) in zip(cols,stats[offset:offset+4]):
            col.metric(label,"Niet beschikbaar" if pd.isna(value) else str(int(value)))
    st.markdown("#### Wedstrijdhistorie")
    _table(_shown(matches),"Geen wedstrijdstatistieken geïmporteerd.")
    if not matches.empty and matches.minutes_played.notna().any():
        st.line_chart(matches.dropna(subset=["minutes_played"]).sort_values("kickoff_utc").set_index("kickoff_utc")[["minutes_played"]],height=200)


def _clubs_players_page(season_frame,target):
    mode=st.radio("Club of speler",["Clubs","Spelers"],horizontal=True,key="directory_mode")
    if mode=="Clubs": _clubs_browser(None,season_frame,target)
    else: _players_browser(season_frame,target)


def main():
    try:
        initialize_database(DATABASE_PATH)
        summary=_read(dashboard_summary)
        season_frame=_read(seasons)
        all_matches=_read(match_list)
        clubs=_read(club_list)
    except (sqlite3.Error,OSError,ValueError) as exc:
        st.error(f"De lokale database kon niet worden gelezen: {type(exc).__name__}: {exc}")
        st.info("Controleer het databasepad en de lokale bestandstoegang.")
        st.stop()

    with st.sidebar:
        st.markdown("# ⚽ Football AI")
        st.caption("BUNDESLIGA · ANALYTICS")
        st.divider()
        st.markdown("#### Zoeken")
        search=st.text_input("Club, speler, seizoen of wedstrijd",placeholder="Bijv. Dortmund",label_visibility="collapsed",key="global_search")
        if search.strip():
            hits=[]
            for r in clubs[clubs.name.str.contains(search,case=False,na=False)].head(4).itertuples(): hits.append(("Club",int(r.id),r.name))
            player_hits=_cached_players(str(DATABASE_PATH),search=search)
            for r in player_hits.head(4).itertuples(): hits.append(("Speler",int(r.id),r.name))
            for r in season_frame[season_frame.name.str.contains(search,case=False,na=False)].head(3).itertuples(): hits.append(("Seizoen",int(r.id),r.name))
            match_hits=all_matches[(all_matches.home_name.str.contains(search,case=False,na=False))|(all_matches.away_name.str.contains(search,case=False,na=False))].head(4)
            for r in match_hits.itertuples(): hits.append(("Wedstrijd",int(r.id),f"{r.home_name} – {r.away_name}"))
            if hits:
                target=st.selectbox("Resultaten",hits,format_func=lambda x:f"{x[0]} · {x[2]}",key="search_result")
                st.button("Open resultaat",use_container_width=True,on_click=_open_search_target,args=(target,))
            else: st.caption("Geen resultaten in de lokale database.")
        st.divider()
        st.markdown('<span class="source-pill">Lokale gegevens</span>',unsafe_allow_html=True)
        st.caption("Geen API-downloads bij het openen van de app.")
        st.caption("Football AI · Jip Kretschmar")

    target=st.session_state.pop("search_target",None)
    st.markdown('<div class="top-brand"><span class="brand-ball">⚽</span><span>FOOTBALL AI</span><span class="top-meta">BUNDESLIGA</span></div>',unsafe_allow_html=True)
    # Alleen Home en Clubs & Spelers zijn bezoekerspagina's. De rapportage- en
    # beheerpagina's blijven bereikbaar via ?admin=1; dit is geen login.
    admin_mode = str(st.query_params.get("admin", "")) == "1"
    page_options=["Home","Clubs & Spelers"]
    if admin_mode:
        page_options.extend(["Statistieken","Voorspelling","Datacentrum"])
    if st.session_state.get("nav_page") not in page_options:
        st.session_state["nav_page"]="Home"
    page=st.radio("Navigatie",page_options,horizontal=True,label_visibility="collapsed",key="nav_page")
    st.markdown("<div style='height:9px'></div>",unsafe_allow_html=True)
    if page=="Home":
        _home_page(summary,season_frame,all_matches,clubs,target)
    elif page=="Clubs & Spelers":
        _clubs_players_page(season_frame,target)
    elif page=="Statistieken":
        _headline("Data-analyse","Statistieken","Grafieken gebruiken uitsluitend niet-nullwaarden uit de lokale database.")
        c1,c2=st.columns(2)
        sid=c1.selectbox("Seizoen",_season_choices(season_frame),format_func=lambda x:x[1],key="analytics_season")[0]
        cid=c2.selectbox("Club",[(None,"Alle clubs")]+[(int(r.id),r.name) for r in clubs.itertuples()],format_func=lambda x:x[1],key="analytics_club")[0]
        goals,byseason,outcomes,scorers=_read(analytics_overview,sid,cid)
        if not goals.empty:
            st.markdown("### Goals per club"); st.caption(f"Gebaseerd op {len(goals)} clubs met wedstrijdgegevens."); st.bar_chart(goals.set_index("club").head(20),height=300)
        else: _empty("Geen volledige uitslagen beschikbaar voor deze selectie.")
        a,b=st.columns(2)
        with a:
            st.markdown("### Wedstrijden en goals per seizoen"); _table(byseason,"Geen seizoensgegevens.")
            if not byseason.empty: st.line_chart(byseason.set_index("season")[["matches","goals"]],height=260)
        with b:
            st.markdown("### Thuis- en uitresultaten")
            if not outcomes.empty and outcomes.notna().any(axis=None): st.bar_chart(outcomes.T.rename(columns={0:"Wedstrijden"}),height=260)
            else: _empty("Geen uitslagen beschikbaar.")
        st.markdown("### Doelpuntenmakers"); _table(scorers.sort_values("goals",ascending=False).head(20) if not scorers.empty else scorers,"Geen doelpunt-events beschikbaar.")
        st.caption("Bron: OpenLigaDB goal events. Assists en speelminuten zijn niet beschikbaar in deze bron en blijven leeg.")
        st.markdown("### Assists"); _empty("OpenLigaDB levert geen assists; er worden daarom geen aantallen getoond.")
    elif page=="Datacentrum":
        _headline("Datakwaliteit","Datacentrum","Bekijk wat echt in de lokale database staat en importeer een Bundesliga-seizoen op verzoek.")
        current_season_year = date.today().year if date.today().month >= 7 else date.today().year - 1
        season_year = st.number_input("Seizoen-startjaar", min_value=1963, max_value=date.today().year,
                                      value=current_season_year, step=1, key="openligadb_season_year")
        season_year = int(season_year)
        st.markdown(f"### Gratis OpenLigaDB-import · seizoen {season_year}/{str(season_year + 1)[-2:]}")
        force_refresh = st.checkbox("Ververs ook als dit seizoen in de afgelopen zes uur al is opgehaald",key="openligadb_force_refresh")
        st.caption("Eén expliciete download van fixtures, eindstanden en beschikbare doelpunt-events. Geen account, sleutel of betaalde API. Herhalen werkt als update en maakt geen dubbele wedstrijden; recente imports worden zes uur hergebruikt.")
        if st.button(f"Importeer Bundesliga {season_year}/{str(season_year + 1)[-2:]}",type="primary",key="import_openligadb"):
            try:
                result = _read(import_openligadb_season, season_year, force=force_refresh)
                if result.get("skipped"):
                    st.info(f"De recente import van {result['last_import']} wordt hergebruikt. Schakel verversen in als je bewust opnieuw wilt ophalen.")
                else:
                    st.success(f"Import voltooid: {result['fetched']} wedstrijden opgehaald; {result['inserted']} nieuw, {result['updated']} bijgewerkt; {result['goal_events']} doelpunt-events.")
                st.cache_data.clear()
                st.rerun()
            except Exception as exc:
                st.error(f"Import mislukt ({type(exc).__name__}): {exc}")
        if st.button("Lokale database opnieuw controleren",key="refresh_local"):
            st.cache_data.clear(); initialize_database(DATABASE_PATH); st.success("Lokale database opnieuw geopend; er zijn geen API-downloads gestart."); st.rerun()
        season_rows,coverage,runs,invalid=_read(data_center)
        st.markdown("### Seizoensdekking"); _table(season_rows,"Nog geen seizoenen geïmporteerd.")
        if not season_rows.empty:
            st.caption("Aantallen zijn records die lokaal aanwezig zijn; ze bewijzen geen volledige providerdekking.")
        a,b=st.columns(2)
        with a: st.markdown("### Controle per dataveld"); _table(coverage,"Nog geen veldcontroles geregistreerd.")
        with b: st.markdown("### Laatste imports"); _table(runs,"Geen importruns geregistreerd.")
        st.markdown("### Afgekeurde records en fouten"); _table(invalid,"Geen ongeldige records geregistreerd.")
        st.markdown("### Onderdelen zonder geverifieerde live dekking")
        st.info("OpenLigaDB dekt hier wedstrijdschema's, eindstanden en beschikbare doelpunt-events. De communitybron garandeert geen volledigheid. Volledige selecties, basisspelers, invallers, minuten, assists en uitgebreide team-/spelersstatistieken ontbreken.")
        st.markdown("Bronvermelding: [Data from OpenLigaDB](https://www.openligadb.de), licensed under ODbL 1.0. Clublogo's en andere merkrechten vallen niet onder deze datalicentie.")
    else:
        _headline("Voorspelling","Wedstrijdanalyse","De bestaande Poisson-berekeningen zijn behouden. Uitkomsten zijn statistische schattingen.")
        model_matches=all_matches[(all_matches.status=="finished")&all_matches.home_score.notna()&all_matches.away_score.notna()].rename(columns={"kickoff_utc":"Date","home_name":"HomeTeam","away_name":"AwayTeam","home_score":"FTHG","away_score":"FTAG"})
        if model_matches.empty: _empty("Voorspellingen verschijnen zodra afgeronde wedstrijden met uitslag beschikbaar zijn.")
        else:
            teams=sorted(set(model_matches.HomeTeam)|set(model_matches.AwayTeam)); a,b=st.columns(2)
            home=a.selectbox("Thuisclub",teams,key="prediction_home"); away=b.selectbox("Uitclub",teams,index=1 if len(teams)>1 else 0,key="prediction_away")
            if home==away: st.warning("Kies twee verschillende clubs.")
            if st.button("Voorspel wedstrijd",type="primary",disabled=home==away):
                avg_home,avg_away,team_stats=bouw_model(model_matches)
                lh,la,ph,pd_,pa,best=voorspel(home,away,avg_home,avg_away,team_stats)
                x,y,z=st.columns(3); x.metric(f"Winst {home}",f"{ph:.1%}"); y.metric("Gelijkspel",f"{pd_:.1%}"); z.metric(f"Winst {away}",f"{pa:.1%}")
                st.write(f"Verwachte goals: {lh:.2f} – {la:.2f}; meest waarschijnlijke score {best[0]}–{best[1]}.")
                h2h=model_matches[((model_matches.HomeTeam==home)&(model_matches.AwayTeam==away))|((model_matches.HomeTeam==away)&(model_matches.AwayTeam==home))].tail(5)
                st.markdown("#### Onderlinge wedstrijden"); _table(h2h[["Date","HomeTeam","AwayTeam","FTHG","FTAG"]],"Geen onderlinge wedstrijdhistorie.")
            st.caption("Geen gokadvies. Geen extra modeloptimalisatie of aangepaste percentages.")


main()
