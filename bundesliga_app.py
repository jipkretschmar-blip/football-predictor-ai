"""Professionele Streamlit-interface voor Bundesliga Football AI."""
from pathlib import Path
import sqlite3
from datetime import date

import pandas as pd
import streamlit as st

from src.football_ai.config import DATABASE_PATH, LIVE_API_ENABLED
from src.football_ai.repositories.database import connect, initialize_database
from src.football_ai.repositories.analytics import (
    analytics_overview, club_detail, club_list, dashboard_summary, data_center,
    match_detail, match_list, player_detail, player_list, seasons,
)
from src.football_ai.models.legacy_bundesliga import bouw_model, poisson_kans, voorspel
from src.football_ai.services.openligadb_import import import_openligadb_season

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title="Bundesliga Football AI", page_icon="⚽", layout="wide", initial_sidebar_state="expanded")

st.markdown("""
<style>
  :root { --ink:#e7edf5; --muted:#9aa8b8; --panel:#111b2b; --panel2:#172438; --line:#26354b; --accent:#56d6a5; }
  [data-testid="stAppViewContainer"] { background: radial-gradient(ellipse at 82% 0%, #142840 0, #0b1320 47%, #080e17 100%); color:var(--ink); }
  [data-testid="stSidebar"] { background:#0b1421; border-right:1px solid var(--line); }
  [data-testid="stHeader"] { background:rgba(8,14,23,.82); }
  h1,h2,h3 { letter-spacing:-.025em; color:#f4f7fb; }
  h1 { font-weight:750; }
  [data-testid="stMetric"] { background:linear-gradient(145deg,#17263a,#101a29); border:1px solid var(--line); padding:16px 18px; border-radius:14px; }
  [data-testid="stMetricLabel"] { color:#aab8c8; }
  [data-testid="stMetricValue"] { color:#f3f7fb; }
  [data-testid="stVerticalBlockBorderWrapper"] { border-color:var(--line)!important; border-radius:14px; }
  div.stButton > button { border-radius:9px; border:1px solid #33506a; background:#172a3d; color:#e7edf5; transition:all .15s ease; }
  div.stButton > button:hover { border-color:var(--accent); color:#fff; }
  [data-testid="stDataFrame"] { border:1px solid var(--line); border-radius:12px; overflow:hidden; }
  .hero { padding:25px 28px; margin:4px 0 22px; background:linear-gradient(115deg,rgba(30,58,77,.9),rgba(17,27,43,.9)); border:1px solid #2b4359; border-radius:18px; }
  .eyebrow { color:#75e0b2; text-transform:uppercase; font-size:.72rem; font-weight:750; letter-spacing:.14em; }
  .hero h1 { margin:.3rem 0 .4rem; font-size:2rem; }
  .hero p,.muted { color:var(--muted); margin:0; }
  .section-kicker { color:#70ddb0; text-transform:uppercase; letter-spacing:.12em; font-size:.72rem; font-weight:750; margin:0 0 .25rem; }
  .score-box { background:linear-gradient(145deg,#182a3d,#111b2b); border:1px solid #2d435a; border-radius:14px; padding:16px; text-align:center; }
  .score { font-size:2rem; font-weight:750; color:#fff; }
  .timeline-item { border-left:2px solid #3c987b; padding:5px 0 8px 14px; margin:0 0 4px 8px; color:#dce7f1; }
  .timeline-minute { color:#74dfb4; font-weight:700; margin-right:10px; }
  .source-pill { display:inline-block; padding:3px 9px; border:1px solid #3a566f; border-radius:99px; color:#bcd0df; font-size:.76rem; }
  @media(max-width:700px){ .hero{padding:18px}.hero h1{font-size:1.55rem} }
</style>
""", unsafe_allow_html=True)


def _read(fn, *args, **kwargs):
    with connect(DATABASE_PATH) as con:
        return fn(con, *args, **kwargs)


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
    st.markdown(f'<div class="hero"><div class="eyebrow">{kicker}</div><h1>{title}</h1><p>{description}</p></div>', unsafe_allow_html=True)


def _selected_label(frame, id_col, name_col, prompt, key, selected_id=None):
    if frame.empty:
        return None
    rows = [(int(r[id_col]), str(r[name_col])) for _, r in frame.iterrows()]
    index=next((i for i,row in enumerate(rows) if row[0]==selected_id),0) if selected_id is not None else 0
    choice = st.selectbox(prompt, rows, index=index, format_func=lambda x: x[1], key=key)
    return choice[0]


def _open_search_target(target):
    st.session_state["search_target"] = target
    st.session_state["nav_page"] = {"Club":"Clubs","Speler":"Spelers","Wedstrijd":"Wedstrijden","Seizoen":"Wedstrijden"}[target[0]]


def _open_player(player_id):
    st.session_state["player_id"] = player_id
    st.session_state["nav_page"] = "Spelers"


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
        if lineups.empty: _empty("Voor deze wedstrijd zijn geen opstellingen beschikbaar.")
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
    _headline("Bundesliga · Data & analyse", "Voetbaldata, helder in beeld", "Een overzicht van de gegevens die lokaal zijn geïmporteerd. Ontbrekende dekking blijft zichtbaar als ontbrekend.")
    cols=st.columns(5)
    for col,label,value in zip(cols,["Seizoenen","Clubs","Spelers","Wedstrijden","Wedstrijdstatistieken"],
                               [summary["seasons"],summary["clubs"],summary["players"],summary["matches"],summary["match_stats"]]):
        col.metric(label, f"{value:,}")
    st.caption("Speleraantallen zijn records die in brondata zijn waargenomen; ze betekenen geen volledige historische selecties.")
    left,right=st.columns([1.25,1])
    with left:
        st.markdown("### Seizoensoverzicht")
        _table(season_frame[["competition","name","status","matches","finished_matches"]].rename(columns={"name":"Seizoen","competition":"Competitie","status":"Status","matches":"Wedstrijden","finished_matches":"Afgerond"}) if not season_frame.empty else season_frame)
        if not season_frame.empty:
            st.bar_chart(season_frame.set_index("name")[["matches","finished_matches"]], height=230)
    with right:
        st.markdown("### Datavolledigheid")
        st.metric("Spelersstatistiekrecords", f'{summary["player_match_stats"]:,}')
        checked=summary["last_checked"] or "Nog geen controle"
        imported=summary["last_import"] or "Nog geen import geregistreerd"
        st.markdown(f'<div class="score-box"><div class="section-kicker">Laatste veldcontrole</div><b>{checked}</b><hr><div class="section-kicker">Laatste geregistreerde import</div><b>{imported}</b></div>',unsafe_allow_html=True)
        st.caption("Databronstatus: lokale SQLite-database · TheStatsAPI-verkeer " + ("ingeschakeld maar niet automatisch aangeroepen." if LIVE_API_ENABLED else "uitgeschakeld; geen externe verzoeken."))
    st.markdown("### Recente wedstrijden")
    _table(matches.head(8)[["kickoff_utc","home_name","away_name","home_score","away_score","status"]] if not matches.empty else matches, "Er zijn nog geen wedstrijden geïmporteerd.")


def main():
    try:
        initialize_database(DATABASE_PATH)
        summary=_read(dashboard_summary)
        season_frame=_read(seasons)
        all_matches=_read(match_list)
        clubs=_read(club_list)
        players=_read(player_list)
    except (sqlite3.Error,OSError,ValueError) as exc:
        st.error(f"De lokale database kon niet worden gelezen: {type(exc).__name__}: {exc}")
        st.info("Controleer het databasepad en de lokale bestandstoegang.")
        st.stop()

    with st.sidebar:
        st.markdown("# ⚽ Football AI")
        st.caption("BUNDESLIGA · ANALYTICS")
        page=st.radio("Navigatie",["Dashboard","Wedstrijden","Clubs","Spelers","Statistieken","Datacentrum","Voorspelling"],label_visibility="collapsed",key="nav_page")
        st.divider()
        st.markdown("#### Zoeken")
        search=st.text_input("Club, speler, seizoen of wedstrijd",placeholder="Bijv. Dortmund",label_visibility="collapsed",key="global_search")
        if search.strip():
            hits=[]
            for r in clubs[clubs.name.str.contains(search,case=False,na=False)].head(4).itertuples(): hits.append(("Club",int(r.id),r.name))
            for r in players[players.name.str.contains(search,case=False,na=False)].head(4).itertuples(): hits.append(("Speler",int(r.id),r.name))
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
    if page=="Dashboard":
        _dashboard(summary,season_frame,all_matches)
    elif page=="Wedstrijden":
        _headline("Verkenner","Wedstrijden","Doorzoek de geïmporteerde historie en open beschikbare details.")
        c1,c2,c3=st.columns(3)
        season_options=_season_choices(season_frame)
        season_index=next((i for i,opt in enumerate(season_options) if target and target[0]=="Seizoen" and opt[0]==target[1]),0)
        sid=c1.selectbox("Seizoen",season_options,index=season_index,format_func=lambda x:x[1],key="match_season")[0]
        cid=c2.selectbox("Club",[(None,"Alle clubs")]+[(int(r.id),r.name) for r in clubs.itertuples()],format_func=lambda x:x[1],key="match_club")[0]
        statuses=["Alle statussen"]+sorted(all_matches.status.dropna().unique().tolist())
        status=c3.selectbox("Status",statuses,key="match_status")
        query=st.text_input("Zoek club of seizoen",key="match_search")
        dates=all_matches.kickoff_utc.dropna().astype(str).str[:10]
        d1,d2=st.columns(2)
        start=d1.date_input("Vanaf",value=None,key="date_from")
        end=d2.date_input("Tot",value=None,key="date_to")
        rows=_read(match_list,sid,cid,None if status=="Alle statussen" else status,query or None,start.isoformat() if start else None,end.isoformat() if end else None)
        _table(rows,"Geen wedstrijden voldoen aan deze filters.",height=420)
        if not rows.empty:
            selected=_selected_label(rows,"id","home_name","Open wedstrijd (selecteer op volgnummer)","match_open",target[1] if target and target[0]=="Wedstrijd" else None)
            if selected is not None:
                st.markdown("### Wedstrijddetails")
                _render_match(selected)
    elif page=="Clubs":
        _headline("Clubprofielen","Clubs","Wedstrijdhistorie, waargenomen selecties en resultaten uit beschikbare gegevens.")
        q=st.text_input("Zoek club",key="club_search")
        visible=_read(club_list,q or None)
        _table(visible,"Geen clubs gevonden.")
        club_id=_selected_label(visible,"id","name","Clubdetails","club_select",target[1] if target and target[0]=="Club" else None)
        if club_id is not None:
            s1,s2=st.columns([2,1]); sid=s1.selectbox("Seizoen voor geschiedenis",_season_choices(season_frame),format_func=lambda x:x[1],key="club_season")[0]
            history,squad=_read(club_detail,club_id,sid)
            st.markdown("### Wedstrijdgeschiedenis"); _table(history,"Geen wedstrijdgeschiedenis voor deze selectie.")
            if not history.empty:
                finished=history[(history.status=="finished")&history.home_score.notna()&history.away_score.notna()]
                gf=ga=0
                for r in finished.itertuples():
                    if r.home_name==visible.loc[visible.id==club_id,"name"].iloc[0]: gf+=int(r.home_score);ga+=int(r.away_score)
                    else: gf+=int(r.away_score);ga+=int(r.home_score)
                goal_metrics=st.columns(2); goal_metrics[0].metric("Gescoorde goals in selectie",gf); goal_metrics[1].metric("Tegengoals in selectie",ga)
            st.markdown("### Spelers (beschikbare gegevens)"); _table(squad,"Geen actuele of geobserveerde spelers gekoppeld.")
            st.caption("Seizoenswaarnemingen zijn geen garantie voor een volledige historische selectie.")
            if not squad.empty:
                pchoice=_selected_label(squad,"id","name","Open spelersprofiel","club_player_open")
                st.button("Open geselecteerde speler",key="club_player_button",on_click=_open_player,args=(pchoice,))
    elif page=="Spelers":
        _headline("Spelersprofielen","Spelers","Spelers die in beschikbare brondata zijn waargenomen; de lijst is geen volledige Bundesliga-selectie.")
        c1,c2=st.columns([2,1]); q=c1.text_input("Zoek speler",key="player_search")
        sid=c2.selectbox("Seizoen",_season_choices(season_frame),format_func=lambda x:x[1],key="player_season_filter")[0]
        visible=_read(player_list,q or None)
        initial=st.session_state.pop("player_id",None)
        if target and target[0]=="Speler": initial=target[1]
        if initial is not None and not visible.empty: visible=visible.sort_values(by="id",key=lambda s:s.map(lambda v:0 if v==initial else 1))
        _table(visible,"Geen spelers gevonden.")
        pid=_selected_label(visible,"id","name","Spelersprofiel","player_select",initial)
        if pid is not None:
            profile,matches,season_stats=_read(player_detail,pid,sid)
            if not profile.empty:
                p=profile.iloc[0]; st.markdown(f"### {p['name']}")
                st.caption(" · ".join(str(v) for v in [p["club"],p["position"],p["nationality"]] if pd.notna(v)) or "Profielgegevens beperkt")
            st.markdown("#### Seizoensstatistieken"); _table(season_stats,"Geen seizoensstatistieken beschikbaar.")
            if not season_stats.empty:
                values=season_stats.iloc[0]
                met=st.columns(4)
                for col,label,key in zip(met,["Wedstrijden","Minuten","Goals","Assists"],["appearances","minutes_played","goals","assists"]): col.metric(label,"—" if pd.isna(values[key]) else str(int(values[key])))
            st.markdown("#### Wedstrijdhistorie en speelminuten"); _table(matches,"Geen wedstrijdstatistieken beschikbaar.")
            if not matches.empty and matches.minutes_played.notna().any(): st.line_chart(matches.dropna(subset=["minutes_played"]).sort_values("kickoff_utc").set_index("kickoff_utc")[["minutes_played"]],height=220)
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
