import io
import sqlite3
from datetime import datetime, timedelta
from urllib.parse import quote

import pandas as pd
import streamlit as st

# ==============================================================================
# 1. 기본 설정 및 상수 정의
# ==============================================================================
st.set_page_config(
    page_title="F&T홀딩스 DS개발팀 그룹웨어",
    page_icon="fnt_logo.jpg",
    layout="wide",
    initial_sidebar_state="expanded",
)

ACCESS_PIN = "0000"
DB_PATH = "equipment_management.db"
LOGO_PATH = "fnt_logo.jpg"

FNT_SERIAL_GUIDE = "[인치/0/생산년도/월/순번]"
SERIAL_RULE_TEXT = (
    "일련번호 구분 안내 | TL 시작: 모니터 제조사 고유 시리얼 | "
    f"FNT 시작: 조달청 나라장터 납품 제품 재부여 시리얼 {FNT_SERIAL_GUIDE}"
)

SHEETS_CONFIG = {
    "설치현황": {
        "sheet_id": "12-GkUyvORMFkPenI5OdGQnUbVZKHGDsp4g6zgKqapEg",
        "tabs": [
            "오피스보드설치현황",
            "구축설치현황",
            "조달설치",
            "ARI설치현황",
            "칩방식설치현황",
            "타래커피설치현황",
            "전통시장설치현황",
            "식자재설치현황",
            "프로그램교체일정",
        ],
    },
    "AS일지·자재상태": {
        "sheet_id": "1KTOuJoxxBIVM6rCL3PrQgkt7jwd4vK-kI7v4O-9aK0E",
        "tabs": [
            "자재상태",
            "26년",
            "25년",
            "24년",
            "22,23년",
            "20,21년",
        ],
    },
    "조달납품현황": {
        "sheet_id": "1HaSkhrMVXaxtRe7q7o__qq0dd1ggRwWGfL4iwLslcP4",
        "tabs": [
            "25인치",
            "32인치",
            "55인치",
            "셋톱박스",
        ],
    },
}

UNNECESSARY_COLS = {"순번", "no", "no.", "번호", "index", "unnamed: 0"}
WEEKDAY_KO = ["월", "화", "수", "목", "금", "토", "일"]
SUN_TO_SAT_KO = ["일", "월", "화", "수", "목", "금", "토"]


# ==============================================================================
# 2. 스타일(CSS) - 사이드바 상단 여백 최소화 & 모바일 반응형 카드 리스트
# ==============================================================================
def inject_custom_css() -> None:
    st.markdown(
        """
        <style>
        /* 사이드바 최상단 여백 최소화 */
        section[data-testid="stSidebar"] > div:first-child {
            padding-top: 0.35rem !important;
        }
        section[data-testid="stSidebar"] .block-container {
            padding-top: 0.25rem !important;
            padding-bottom: 1rem !important;
        }
        [data-testid="stSidebarHeader"] {
            padding-top: 0.2rem !important;
            padding-bottom: 0.2rem !important;
            min-height: 2.2rem !important;
        }

        /* 모바일 세로 AS 카드 스타일 */
        .mobile-as-card {
            border: 1px solid rgba(128, 128, 128, 0.28);
            border-radius: 12px;
            padding: 12px 14px;
            margin-bottom: 8px;
            background-color: var(--secondary-background-color, #f8f9fa);
        }
        .mobile-as-card-has-issue {
            border-left: 5px solid #d9534f;
        }
        .mobile-as-card-empty {
            opacity: 0.72;
            border-left: 5px solid #adb5bd;
        }
        .mobile-as-top {
            display: flex;
            justify-content: space-between;
            align-items: center;
            font-weight: 700;
            font-size: 0.98rem;
            margin-bottom: 4px;
        }
        .mobile-as-sub {
            font-size: 0.86rem;
            line-height: 1.4;
            word-break: keep-all;
        }
        .serial-badge-guide {
            font-size: 0.82rem;
            padding: 6px 10px;
            border-radius: 8px;
            border: 1px dashed rgba(128, 128, 128, 0.45);
            margin-bottom: 8px;
        }

        @media (max-width: 768px) {
            .block-container {
                padding-left: 0.8rem !important;
                padding-right: 0.8rem !important;
                padding-top: 2.6rem !important;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


# ==============================================================================
# 3. SQLite 초기화 및 CRUD 함수 (직접 기입 기반 AS일지 / 자재상태)
# ==============================================================================
def init_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS local_as_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            as_date TEXT NOT NULL,
            site_name TEXT NOT NULL,
            serial_no TEXT DEFAULT '',
            symptom TEXT DEFAULT '',
            action_taken TEXT DEFAULT '',
            note TEXT DEFAULT '',
            created_at TEXT NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS local_materials (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            material_name TEXT NOT NULL,
            serial_no TEXT DEFAULT '',
            qty INTEGER DEFAULT 0,
            status TEXT DEFAULT '보유',
            note TEXT DEFAULT '',
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def insert_local_as_log(
    conn: sqlite3.Connection,
    as_date: str,
    site_name: str,
    serial_no: str,
    symptom: str,
    action_taken: str,
    note: str,
) -> None:
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO local_as_logs (as_date, site_name, serial_no, symptom, action_taken, note, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            as_date,
            site_name.strip(),
            serial_no.strip(),
            symptom.strip(),
            action_taken.strip(),
            note.strip(),
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        ),
    )
    conn.commit()


def fetch_local_as_logs(conn: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query(
        "SELECT id, as_date AS 일자, site_name AS 지점명, serial_no AS 일련번호, "
        "symptom AS 증상, action_taken AS 조치내역, note AS 비고, created_at AS 등록일시 "
        "FROM local_as_logs ORDER BY as_date DESC, id DESC",
        conn,
    )


def insert_local_material(
    conn: sqlite3.Connection,
    material_name: str,
    serial_no: str,
    qty: int,
    status: str,
    note: str,
) -> None:
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO local_materials (material_name, serial_no, qty, status, note, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            material_name.strip(),
            serial_no.strip(),
            int(qty),
            status.strip(),
            note.strip(),
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        ),
    )
    conn.commit()


def fetch_local_materials(conn: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query(
        "SELECT id, material_name AS 자재명, serial_no AS 일련번호, qty AS 수량, "
        "status AS 상태, note AS 비고, updated_at AS 수정일시 "
        "FROM local_materials ORDER BY id DESC",
        conn,
    )


# ==============================================================================
# 4. 구글 시트 CSV 실시간 로딩 및 데이터 정제
# ==============================================================================
@st.cache_data(ttl=120, show_spinner=False)
def load_sheet_csv(sheet_id: str, tab_name: str) -> tuple[pd.DataFrame, str | None]:
    encoded_tab = quote(tab_name)
    url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv&sheet={encoded_tab}"
    try:
        resp = pd.read_csv(url, dtype=str, keep_default_na=False)
        return resp, None
    except Exception as exc:
        return pd.DataFrame(), f"{tab_name} 시트 로드 오류: {exc}"


def clean_table_df(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()

    cleaned = df.copy()
    cleaned.columns = [str(c).strip() for c in cleaned.columns]

    # 불필요한 순번/인덱스 열 제거
    drop_cols = [
        col for col in cleaned.columns if col.strip().lower() in UNNECESSARY_COLS
    ]
    if drop_cols:
        cleaned = cleaned.drop(columns=drop_cols)

    # 완전히 빈 행 제거
    cleaned = cleaned.replace("", pd.NA).dropna(how="all").fillna("")

    # 1부터 시작하는 인덱스 부여
    cleaned.index = range(1, len(cleaned) + 1)
    return cleaned


def build_column_config(df: pd.DataFrame) -> dict:
    """비고 열 너비 자동 조절 및 F&T 일련번호 가이드 반영"""
    col_cfg: dict = {}
    for col in df.columns:
        col_l = col.lower()
        if "비고" in col:
            max_len = max(
                [len(str(col))] + [len(str(v)) for v in df[col].tolist()],
                default=10,
            )
            col_cfg[col] = st.column_config.TextColumn(
                col,
                width="large" if max_len >= 18 else "medium",
            )
        elif "일련번호" in col or "시리얼" in col or "serial" in col_l:
            col_cfg[col] = st.column_config.TextColumn(
                col,
                help=f"TL: 제조사 고유 시리얼 / FNT: 나라장터 시리얼 {FNT_SERIAL_GUIDE}",
            )
    return col_cfg


def render_clean_dataframe(df: pd.DataFrame, height: int = 380) -> None:
    if df is None or df.empty:
        st.info("표시할 데이터가 없습니다.")
        return
    st.markdown(
        f'<div class="serial-badge-guide" title="{FNT_SERIAL_GUIDE}">{SERIAL_RULE_TEXT}</div>',
        unsafe_allow_html=True,
    )
    prepared = clean_table_df(df)
    st.dataframe(
        prepared,
        use_container_width=True,
        height=height,
        column_config=build_column_config(prepared),
    )


# ==============================================================================
# 5. AS 일지 통합 및 최근 30일 데이터 구성(CSV + SQLite)
# ==============================================================================
def parse_date_flexible(val: str) -> str | None:
    s = str(val).strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%y-%m-%d", "%y/%m/%d", "%y.%m.%d"):
        try:
            dt = datetime.strptime(s[:10], fmt)
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def collect_recent_30d_as_map(conn: sqlite3.Connection) -> dict[str, list[dict]]:
    """최근 30일(오늘 포함 과거 29일~오늘) 기준 일자별 AS 내역 딕셔너리 반환"""
    today = datetime.now().date()
    start_date = today - timedelta(days=29)
    date_map: dict[str, list[dict]] = {}

    for offset in range(30):
        d_str = (start_date + timedelta(days=offset)).strftime("%Y-%m-%d")
        date_map[d_str] = []

    # 1) 구글 시트 AS일지 탭(26년, 25년 등) 수집
    as_sheet_id = SHEETS_CONFIG["AS일지·자재상태"]["sheet_id"]
    for tab in ["26년", "25년"]:
        raw_df, _ = load_sheet_csv(as_sheet_id, tab)
        if raw_df.empty:
            continue
        df = clean_table_df(raw_df)
        cols = list(df.columns)
        date_col = next((c for c in cols if "일" in c or "날짜" in c or "date" in c.lower()), cols[0] if cols else None)
        site_col = next((c for c in cols if "지점" in c or "현장" in c or "건물" in c or "기관" in c or "업체" in c), None)
        serial_col = next((c for c in cols if "일련" in c or "시리얼" in c or "serial" in c.lower()), None)
        symptom_col = next((c for c in cols if "증상" in c or "내용" in c or "사유" in c or "고장" in c), None)
        action_col = next((c for c in cols if "조치" in c or "처리" in c or "비고" in c), None)

        if not date_col:
            continue
        for _, row in df.iterrows():
            norm_d = parse_date_flexible(str(row.get(date_col, "")))
            if norm_d and norm_d in date_map:
                date_map[norm_d].append(
                    {
                        "출처": f"구글시트({tab})",
                        "일자": norm_d,
                        "지점명": str(row.get(site_col, "미기재")).strip() if site_col else "미기재",
                        "일련번호": str(row.get(serial_col, "")).strip() if serial_col else "",
                        "증상": str(row.get(symptom_col, "")).strip() if symptom_col else "",
                        "조치내역": str(row.get(action_col, "")).strip() if action_col else "",
                    }
                )

    # 2) SQLite 직접 기입 AS일지 수집
    local_df = fetch_local_as_logs(conn)
    for _, row in local_df.iterrows():
        norm_d = parse_date_flexible(str(row.get("일자", "")))
        if norm_d and norm_d in date_map:
            date_map[norm_d].append(
                {
                    "출처": "직접기입(DB)",
                    "일자": norm_d,
                    "지점명": str(row.get("지점명", "미기재")).strip() or "미기재",
                    "일련번호": str(row.get("일련번호", "")).strip(),
                    "증상": str(row.get("증상", "")).strip(),
                    "조치내역": str(row.get("조치내역", "")).strip(),
                }
            )

    return date_map


@st.dialog("최근 30일 AS 일지 상세")
def open_as_day_dialog(target_date: str, records: list[dict]) -> None:
    dt = datetime.strptime(target_date, "%Y-%m-%d").date()
    weekday_str = WEEKDAY_KO[dt.weekday()]
    st.subheader(f"{target_date} ({weekday_str}) — 총 {len(records)}건")
    st.caption(SERIAL_RULE_TEXT)

    if not records:
        st.info("해당 일자에 등록된 AS 내역이 없습니다.")
        return

    for idx, item in enumerate(records, start=1):
        with st.container(border=True):
            st.markdown(f"**#{idx} | {item.get('지점명', '미기재')}** (`{item.get('출처', '')}`)")
            if item.get("일련번호"):
                st.write(f"- **일련번호:** `{item['일련번호']}`")
            if item.get("증상"):
                st.write(f"- **증상:** {item['증상']}")
            if item.get("조치내역"):
                st.write(f"- **조치내역:** {item['조치내역']}")


# ==============================================================================
# 6. 대시보드: 모바일 세로 카드 리스트 + 데스크톱 일~토 캘린더
# ==============================================================================
def render_recent_30d_as_section(conn: sqlite3.Connection) -> None:
    st.markdown("### 최근 30일 AS 일지")

    ctrl_col1, ctrl_col2, ctrl_col3 = st.columns([1.4, 1.3, 1.3])
    with ctrl_col1:
        view_mode = st.radio(
            "보기 방식",
            options=["모바일 카드 리스트", "일~토 캘린더 그리드"],
            index=0,
            horizontal=True,
            key="as_30d_view_mode",
        )
    with ctrl_col2:
        only_issues = st.checkbox(
            "AS 발생일만 보기",
            value=False,
            key="as_30d_only_issues",
        )
    with ctrl_col3:
        sort_desc = st.checkbox(
            "최신순 정렬",
            value=True,
            key="as_30d_sort_desc",
        )

    date_map = collect_recent_30d_as_map(conn)
    sorted_dates = sorted(date_map.keys(), reverse=sort_desc)

    if view_mode == "모바일 카드 리스트":
        shown_count = 0
        for d_str in sorted_dates:
            recs = date_map[d_str]
            if only_issues and len(recs) == 0:
                continue

            dt = datetime.strptime(d_str, "%Y-%m-%d").date()
            wd = WEEKDAY_KO[dt.weekday()]
            cnt = len(recs)
            sites_preview = ", ".join(
                dict.fromkeys([r.get("지점명", "미기재") for r in recs[:3]])
            )
            if len(recs) > 3:
                sites_preview += f" 외 {len(recs) - 3}곳"

            card_cls = "mobile-as-card mobile-as-card-has-issue" if cnt > 0 else "mobile-as-card mobile-as-card-empty"
            summary_txt = f"{sites_preview}" if cnt > 0 else "등록된 AS 건수 없음"
            badge_txt = f"총 {cnt}건" if cnt > 0 else "0건"

            st.markdown(
                f"""
                <div class="{card_cls}">
                    <div class="mobile-as-top">
                        <span>{d_str[5:]} ({wd})</span>
                        <span>{badge_txt}</span>
                    </div>
                    <div class="mobile-as-sub">{summary_txt}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button(
                f"{d_str[5:]} ({wd}) 상세 보기 ({cnt}건)",
                key=f"btn_mobile_as_{d_str}",
                use_container_width=True,
            ):
                open_as_day_dialog(d_str, recs)
            shown_count += 1

        if shown_count == 0:
            st.info("최근 30일 내 AS 발생일이 없습니다.")

    else:
        # 일~토 7열 캘린더 그리드(오름차순 날짜 기준 주 단위 배치)
        asc_dates = sorted(date_map.keys(), reverse=False)
        first_dt = datetime.strptime(asc_dates[0], "%Y-%m-%d").date()
        # 일요일 시작 기준 오프셋 (Python weekday: Mon=0 .. Sun=6 -> Sun=0 .. Sat=6)
        start_sun_idx = (first_dt.weekday() + 1) % 7

        header_cols = st.columns(7)
        for idx, day_name in enumerate(SUN_TO_SAT_KO):
            with header_cols[idx]:
                st.markdown(f"**{day_name}**", help="일~토 캘린더")

        cells: list[str | None] = [None] * start_sun_idx + asc_dates
        while len(cells) % 7 != 0:
            cells.append(None)

        for week_start in range(0, len(cells), 7):
            week_cells = cells[week_start : week_start + 7]
            row_cols = st.columns(7)
            for col_idx, cell_date in enumerate(week_cells):
                with row_cols[col_idx]:
                    if cell_date is None:
                        st.empty()
                        continue
                    recs = date_map[cell_date]
                    if only_issues and len(recs) == 0:
                        st.caption(f"{cell_date[5:]} (-)")
                        continue
                    cnt = len(recs)
                    first_site = recs[0]["지점명"] if cnt > 0 else "내역 없음"
                    label = f"{cell_date[5:]} ({cnt}건)\n{first_site}"
                    if st.button(
                        label,
                        key=f"btn_cal_as_{cell_date}",
                        use_container_width=True,
                    ):
                        open_as_day_dialog(cell_date, recs)


# ==============================================================================
# 7. 페이지별 화면 렌더링
# ==============================================================================
def render_dashboard_page(conn: sqlite3.Connection) -> None:
    st.title("통합 현황 대시보드")
    st.caption(SERIAL_RULE_TEXT)

    # 주요 요약 지표 (구글 시트 + DB)
    install_sheet_id = SHEETS_CONFIG["설치현황"]["sheet_id"]
    proc_sheet_id = SHEETS_CONFIG["조달납품현황"]["sheet_id"]

    install_total = 0
    for tab in SHEETS_CONFIG["설치현황"]["tabs"]:
        df_t, _ = load_sheet_csv(install_sheet_id, tab)
        if not df_t.empty:
            install_total += len(clean_table_df(df_t))

    proc_total = 0
    for tab in SHEETS_CONFIG["조달납품현황"]["tabs"]:
        df_p, _ = load_sheet_csv(proc_sheet_id, tab)
        if not df_p.empty:
            proc_total += len(clean_table_df(df_p))

    local_as_df = fetch_local_as_logs(conn)
    local_mat_df = fetch_local_materials(conn)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("설치현황 누적 행", f"{install_total:,}건")
    m2.metric("조달납품 누적 행", f"{proc_total:,}건")
    m3.metric("직접 기입 AS일지", f"{len(local_as_df):,}건")
    m4.metric("직접 기입 자재내역", f"{len(local_mat_df):,}건")

    st.divider()
    render_recent_30d_as_section(conn)


def render_site_ledger_page() -> None:
    """설치지점관리: ledger_select_mode 상태 관리로 설치분류 드롭다운과 건물명 검색 충돌 방지"""
    st.title("설치지점관리")
    st.caption(SERIAL_RULE_TEXT)

    if "ledger_select_mode" not in st.session_state:
        st.session_state.ledger_select_mode = "category"  # "category" | "search"

    mode_col1, mode_col2 = st.columns([1.4, 2.6])
    with mode_col1:
        selected_mode_label = st.radio(
            "조회 기준 선택 (ledger_select_mode)",
            options=["설치분류 드롭다운", "전체 건물명 부분 일치 검색"],
            index=0 if st.session_state.ledger_select_mode == "category" else 1,
            horizontal=True,
        )
        new_mode = "category" if selected_mode_label == "설치분류 드롭다운" else "search"
        if new_mode != st.session_state.ledger_select_mode:
            st.session_state.ledger_select_mode = new_mode
            st.rerun()

    sheet_id = SHEETS_CONFIG["설치현황"]["sheet_id"]
    tabs = SHEETS_CONFIG["설치현황"]["tabs"]

    if st.session_state.ledger_select_mode == "category":
        selected_tab = st.selectbox("설치분류 선택", options=tabs, key="ledger_category_tab")
        raw_df, err = load_sheet_csv(sheet_id, selected_tab)
        if err:
            st.error(err)
            return
        st.subheader(f"{selected_tab} ({len(clean_table_df(raw_df)):,}건)")
        render_clean_dataframe(raw_df, height=460)
    else:
        keyword = st.text_input(
            "전체 건물명 부분 일치 검색",
            value="",
            placeholder="건물명 또는 지점명 일부를 입력하세요",
            key="ledger_building_keyword",
        ).strip()
        if not keyword:
            st.info("검색어를 입력하면 설치현황 전체 시트에서 건물명/지점명 부분 일치 결과를 조회합니다.")
            return

        matched_frames: list[pd.DataFrame] = []
        for tab in tabs:
            raw_df, _ = load_sheet_csv(sheet_id, tab)
            if raw_df.empty:
                continue
            df = clean_table_df(raw_df)
            target_cols = [
                c for c in df.columns if any(k in c for k in ["건물", "지점", "현장", "상호", "기관", "명"])
            ] or list(df.columns)
            mask = pd.Series(False, index=df.index)
            for c in target_cols:
                mask = mask | df[c].astype(str).str.contains(keyword, case=False, na=False)
            sub = df[mask].copy()
            if not sub.empty:
                sub.insert(0, "설치분류", tab)
                matched_frames.append(sub)

        if not matched_frames:
            st.warning(f"'{keyword}'와 일치하는 건물/지점 내역이 없습니다.")
            return

        combined = pd.concat(matched_frames, ignore_index=True)
        combined.index = range(1, len(combined) + 1)
        st.subheader(f"검색 결과: '{keyword}' ({len(combined):,}건)")
        render_clean_dataframe(combined, height=460)


def render_as_material_page(conn: sqlite3.Connection) -> None:
    """AS일지·자재상태: 구글 시트 조회 + SQLite 직접 기입"""
    st.title("AS일지 · 자재상태 관리")
    st.caption(SERIAL_RULE_TEXT)

    sheet_id = SHEETS_CONFIG["AS일지·자재상태"]["sheet_id"]
    tabs = SHEETS_CONFIG["AS일지·자재상태"]["tabs"]

    tab_view_sheet, tab_direct_as, tab_direct_mat = st.tabs(
        ["구글 시트 조회", "AS일지 직접 기입", "자재상태 직접 기입"]
    )

    with tab_view_sheet:
        selected_tab = st.selectbox("시트 선택", options=tabs, key="as_mat_sheet_tab")
        raw_df, err = load_sheet_csv(sheet_id, selected_tab)
        if err:
            st.error(err)
        else:
            render_clean_dataframe(raw_df, height=400)

    with tab_direct_as:
        st.subheader("AS일지 직접 입력")
        with st.form("form_direct_as", clear_on_submit=True):
            c1, c2 = st.columns(2)
            as_date_val = c1.date_input("AS 일자", value=datetime.now().date())
            site_name_val = c2.text_input("지점/건물명 *", placeholder="예: H비지니스파크")
            c3, c4 = st.columns(2)
            serial_val = c3.text_input(
                "일련번호 (TL / FNT)",
                placeholder="예: FNT32026120001 또는 TL...",
                help=f"TL: 모니터 제조사 고유 시리얼 / FNT: 나라장터 시리얼 {FNT_SERIAL_GUIDE}",
            )
            symptom_val = c4.text_input("증상", placeholder="예: 화면 출력 불량")
            action_val = st.text_input("조치내역", placeholder="예: 케이블 점검 및 재부팅")
            note_val = st.text_input("비고", placeholder="특이사항 직접 기입")
            submitted_as = st.form_submit_button("AS일지 저장", use_container_width=True)

            if submitted_as:
                if not site_name_val.strip():
                    st.error("지점/건물명을 입력해 주세요.")
                else:
                    insert_local_as_log(
                        conn=conn,
                        as_date=as_date_val.strftime("%Y-%m-%d"),
                        site_name=site_name_val,
                        serial_no=serial_val,
                        symptom=symptom_val,
                        action_taken=action_val,
                        note=note_val,
                    )
                    st.success("AS일지가 SQLite(equipment_management.db)에 저장되었습니다.")
                    st.rerun()

        st.markdown("#### 직접 기입 AS일지 목록")
        render_clean_dataframe(fetch_local_as_logs(conn), height=320)

    with tab_direct_mat:
        st.subheader("자재상태 직접 입력")
        with st.form("form_direct_mat", clear_on_submit=True):
            m1, m2, m3 = st.columns([2, 2, 1])
            mat_name_val = m1.text_input("자재명 *", placeholder="예: 32인치 패널 / 셋톱박스")
            mat_serial_val = m2.text_input(
                "일련번호 (TL / FNT)",
                placeholder="선택 입력",
                help=f"TL: 모니터 제조사 고유 시리얼 / FNT: 나라장터 시리얼 {FNT_SERIAL_GUIDE}",
            )
            mat_qty_val = m3.number_input("수량", min_value=0, step=1, value=1)
            m4, m5 = st.columns([1, 2])
            mat_status_val = m4.selectbox("상태", options=["보유", "출고예정", "불량/점검", "소진"])
            mat_note_val = m5.text_input("비고", placeholder="자재 상태 메모")
            submitted_mat = st.form_submit_button("자재상태 저장", use_container_width=True)

            if submitted_mat:
                if not mat_name_val.strip():
                    st.error("자재명을 입력해 주세요.")
                else:
                    insert_local_material(
                        conn=conn,
                        material_name=mat_name_val,
                        serial_no=mat_serial_val,
                        qty=int(mat_qty_val),
                        status=mat_status_val,
                        note=mat_note_val,
                    )
                    st.success("자재상태가 SQLite(equipment_management.db)에 저장되었습니다.")
                    st.rerun()

        st.markdown("#### 직접 기입 자재상태 목록")
        render_clean_dataframe(fetch_local_materials(conn), height=320)


def render_procurement_page() -> None:
    """조달납품현황: 25인치, 32인치, 55인치, 셋톱박스"""
    st.title("조달납품현황")
    st.caption(
        f"조달청 나라장터 납품 제품 관리 | FNT 일련번호 체계 {FNT_SERIAL_GUIDE} (제조사 고유 TL 번호와 구분)"
    )

    sheet_id = SHEETS_CONFIG["조달납품현황"]["sheet_id"]
    tabs = SHEETS_CONFIG["조달납품현황"]["tabs"]
    selected_tab = st.selectbox("품목 선택", options=tabs, key="procurement_tab")

    raw_df, err = load_sheet_csv(sheet_id, selected_tab)
    if err:
        st.error(err)
        return

    search_serial = st.text_input(
        "일련번호 / 품목 내 검색",
        value="",
        placeholder="FNT 또는 TL 일련번호, 납품처 검색",
        key="procurement_search",
    ).strip()

    df = clean_table_df(raw_df)
    if search_serial and not df.empty:
        mask = pd.Series(False, index=df.index)
        for col in df.columns:
            mask = mask | df[col].astype(str).str.contains(search_serial, case=False, na=False)
        df = df[mask]

    render_clean_dataframe(df, height=450)


# ==============================================================================
# 8. 접속 암호(0000) 게이트 및 메인 진입점
# ==============================================================================
def check_access() -> bool:
    if st.session_state.get("authenticated") is True:
        return True

    st.markdown("### F&T홀딩스 DS개발팀 그룹웨어 접속")
    with st.form("pin_login_form"):
        pin_input = st.text_input("접속 암호를 입력하세요", type="password", max_chars=20)
        submitted = st.form_submit_button("접속하기", use_container_width=True)
        if submitted:
            if pin_input == ACCESS_PIN:
                st.session_state.authenticated = True
                st.rerun()
            else:
                st.error("암호가 올바르지 않습니다.")
    return False


def main() -> None:
    inject_custom_css()
    conn = init_db()

    if not check_access():
        return

    with st.sidebar:
        try:
            st.image(LOGO_PATH, use_container_width=True)
        except Exception:
            st.markdown("**F&T홀딩스 DS개발팀**")

        menu_choice = st.radio(
            "메뉴 이동",
            options=[
                "통합 현황 대시보드",
                "설치지점관리",
                "AS일지 · 자재상태",
                "조달납품현황",
            ],
            key="main_nav_menu",
        )

        st.divider()
        if st.button("실시간 시트 새로고침", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

        if st.button("잠금 (로그아웃)", use_container_width=True):
            st.session_state.authenticated = False
            st.rerun()

    if menu_choice == "통합 현황 대시보드":
        render_dashboard_page(conn)
    elif menu_choice == "설치지점관리":
        render_site_ledger_page()
    elif menu_choice == "AS일지 · 자재상태":
        render_as_material_page(conn)
    elif menu_choice == "조달납품현황":
        render_procurement_page()


if __name__ == "__main__":
    main()
