from datetime import datetime
import re
import sqlite3
import urllib.parse
import pandas as pd
import streamlit as st

# --- 1. 페이지 설정 (반드시 최상단 위치) ---
st.set_page_config(
    page_title="디지털 사이니지 통합 관리 시스템", page_icon="🖥️", layout="wide"
)

# --- 2. 공유문서 연동 설정 ---
INSTALL_SHEET_ID = "12-GkUyvORMFkPenI5OdGQnUbVZKHGDsp4g6zgKqapEg"


def clean_cell(val) -> str:
  if val is None:
    return ""
  s = str(val)
  if s.strip().lower() == "nan":
    return ""
  return re.sub(r"[ \t]+", " ", s).strip()


def set_index_from_one(df: pd.DataFrame) -> pd.DataFrame:
  if df is None or df.empty:
    return df
  out = df.copy().reset_index(drop=True)
  out.index = range(1, len(out) + 1)
  return out


def normalize_table(df: pd.DataFrame) -> pd.DataFrame:
  """'설치일' / '설치일자' 열 제목을 '설치일자'로 통일하고, 값은 그대로 유지합니다."""
  if df is None or df.empty:
    return set_index_from_one(df)

  out = df.copy()
  new_cols = []
  seen = {}

  for col in out.columns:
    c = clean_cell(col)
    c_nospace = c.replace(" ", "")
    if c_nospace in ["설치일", "설치일자"]:
      target_name = "설치일자"
    else:
      target_name = c if c else "비고"

    if target_name in seen:
      seen[target_name] += 1
      final_name = f"{target_name}_{seen[target_name]}"
    else:
      seen[target_name] = 0
      final_name = target_name
    new_cols.append(final_name)

  out.columns = new_cols

  # '설치일자_1' 등 중복으로 나뉜 설치일자 열이 있으면 비어 있는 값만 채워 병합
  date_cols = [
      c for c in out.columns if c == "설치일자" or c.startswith("설치일자_")
  ]
  if len(date_cols) > 1:
    base = out[date_cols[0]].astype(str).map(clean_cell)
    for extra in date_cols[1:]:
      extra_vals = out[extra].astype(str).map(clean_cell)
      base = base.where(base != "", extra_vals)
    out = out.drop(columns=date_cols)
    out["설치일자"] = base

  # 불필요한 No. 열 및 숫자로만 된 헤더 열 제거 (설치대수, 설치일자는 보존)
  drop_cols = []
  for col in out.columns:
    if col in ["설치대수", "설치일자"]:
      continue
    if col == "No." or re.fullmatch(r"\d+", col):
      drop_cols.append(col)

  if drop_cols:
    out = out.drop(columns=drop_cols)

  for col in out.columns:
    out[col] = out[col].astype(str).map(clean_cell)

  return set_index_from_one(out)


@st.cache_data(ttl=15)
def load_google_sheet_by_name(sheet_name: str) -> pd.DataFrame:
  """공유문서에서 지정된 시트의 표 머리글과 본문 데이터를 그대로 읽어옵니다."""
  encoded_name = urllib.parse.quote(sheet_name)
  url = f"https://docs.google.com/spreadsheets/d/{INSTALL_SHEET_ID}/gviz/tq?tqx=out:csv&sheet={encoded_name}"

  try:
    raw_df = pd.read_csv(url, header=None, dtype=str, keep_default_na=False)
  except Exception as e:
    st.error(f"시트 데이터를 불러오는 중 오류가 발생했습니다 ({sheet_name}): {e}")
    return set_index_from_one(pd.DataFrame())

  if raw_df.empty:
    return set_index_from_one(pd.DataFrame())

  # '건물명'과 함께 '설치대수' 또는 '설치일/설치일자' 또는 '지역1'이 있는 실제 표 머리글 행 선택
  header_idx = None
  for idx, row in raw_df.iterrows():
    vals = [clean_cell(v) for v in row.values]
    has_building = "건물명" in vals
    has_expected = any(
        v.replace(" ", "") in ["설치대수", "설치일", "설치일자", "지역1", "No."]
        for v in vals
    )
    if has_building and has_expected:
      header_idx = idx
      break

  if header_idx is None:
    for idx, row in raw_df.iterrows():
      vals = [clean_cell(v) for v in row.values]
      if "건물명" in vals:
        header_idx = idx
        break

  if header_idx is None:
    return set_index_from_one(pd.DataFrame())

  headers = [clean_cell(c) for c in raw_df.iloc[header_idx]]
  body = raw_df.iloc[header_idx + 1 :].copy()

  # 마지막 빈 열(예: K열)을 제외하고 유효한 헤더 열만 유지
  last_valid_idx = -1
  for i, h in enumerate(headers):
    has_val = (
        any(clean_cell(v) != "" for v in body.iloc[:, i])
        if not body.empty
        else False
    )
    if h != "" or has_val:
      last_valid_idx = i

  if last_valid_idx < 0:
    return set_index_from_one(pd.DataFrame())

  df = body.iloc[:, : last_valid_idx + 1].copy()
  col_names = []
  seen = {}
  for i in range(last_valid_idx + 1):
    h = headers[i] if i < len(headers) else ""
    name = h if h != "" else f"비고_{i + 1}"
    if name in seen:
      seen[name] += 1
      name = f"{name}_{seen[name]}"
    else:
      seen[name] = 0
    col_names.append(name)

  df.columns = col_names

  for col in df.columns:
    df[col] = df[col].astype(str).map(clean_cell)

  if "건물명" in df.columns:
    df = df[df["건물명"] != ""]
    df = df[~df["건물명"].isin(["합계", "총계", "소계", "계"])]
    df = df[~df["건물명"].str.fullmatch(r"\d+")]

  return normalize_table(df)


# --- 3. 로컬 데이터베이스 연결 및 초기 테이블 생성 ---
DB_NAME = "equipment_management.db"


def init_db():
  conn = sqlite3.connect(DB_NAME)
  cursor = conn.cursor()

  cursor.execute("""
        CREATE TABLE IF NOT EXISTS maintenance_logs (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            work_date TEXT NOT NULL,
            building_name TEXT NOT NULL,
            install_position TEXT,
            monitor_size TEXT,
            symptom TEXT NOT NULL,
            action_taken TEXT NOT NULL,
            notes TEXT
        )
    """)

  cursor.execute("""
        CREATE TABLE IF NOT EXISTS material_status (
            mat_id INTEGER PRIMARY KEY AUTOINCREMENT,
            inbound_date TEXT NOT NULL,
            building_name TEXT NOT NULL,
            install_position TEXT,
            material_name TEXT,
            old_sn TEXT,
            new_sn TEXT,
            symptom TEXT,
            notes TEXT
        )
    """)

  cursor.execute("""
        CREATE TABLE IF NOT EXISTS installation_local_additions (
            add_id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL,
            building_name TEXT NOT NULL,
            region_1 TEXT,
            region_2 TEXT,
            install_count TEXT,
            install_date TEXT,
            program TEXT,
            version TEXT,
            ev_android TEXT,
            notes TEXT
        )
    """)

  conn.commit()
  conn.close()


init_db()


# --- 4. 비밀번호 인증 로직 (0000 고정) ---
def check_password():

  def password_entered():
    if st.session_state["password"] == "0000":
      st.session_state["password_correct"] = True
      del st.session_state["password"]
    else:
      st.session_state["password_correct"] = False

  if "password_correct" not in st.session_state:
    st.text_input(
        "🔒 개발 기간 접속 암호를 입력하세요 (초기 비밀번호: 0000)",
        type="password",
        on_change=password_entered,
        key="password",
    )
    return False
  elif not st.session_state["password_correct"]:
    st.text_input(
        "🔒 개발 기간 접속 암호를 입력하세요 (초기 비밀번호: 0000)",
        type="password",
        on_change=password_entered,
        key="password",
    )
    st.error("😕 비밀번호가 틀렸습니다. (0000 입력)")
    return False
  else:
    return True


def render_top_row_filter(df: pd.DataFrame, key_prefix: str) -> pd.DataFrame:
  """목록 상단 1행에 [열 선택] + [값 선택] 드롭다운을 배치하여 필터링합니다."""
  df = normalize_table(df)
  if df.empty:
    return set_index_from_one(df)

  filterable_cols = list(df.columns)
  if not filterable_cols:
    return set_index_from_one(df)

  col_sel, val_sel, count_box = st.columns([2, 3, 2])
  with col_sel:
    target_col = st.selectbox(
        "필터 열",
        options=["선택 안함"] + filterable_cols,
        key=f"{key_prefix}_col",
        label_visibility="collapsed",
    )

  filtered = df.copy()
  with val_sel:
    if target_col == "선택 안함":
      st.selectbox(
          "필터 값",
          options=["전체"],
          key=f"{key_prefix}_val_disabled",
          disabled=True,
          label_visibility="collapsed",
      )
    else:
      unique_vals = sorted(
          [
              str(v).strip()
              for v in filtered[target_col].unique()
              if str(v).strip() != ""
          ]
      )
      selected_val = st.selectbox(
          f"{target_col} 값",
          options=["전체"] + unique_vals,
          key=f"{key_prefix}_val_{target_col}",
          label_visibility="collapsed",
      )
      if selected_val != "전체":
        filtered = filtered[
            filtered[target_col].astype(str).str.strip() == selected_val
        ]

  filtered = set_index_from_one(filtered)

  with count_box:
    st.markdown(
        f"<div style='padding-top: 6px; font-weight: 600;'>조회: {len(filtered)}건</div>",
        unsafe_allow_html=True,
    )

  return filtered


if check_password():
  st.title("🖥️ 디지털 사이니지 통합 자산 및 AS 관리 시스템")
  st.markdown(
      "설치 현황, **TL(제조사)·FNT(조달청) 이원화 일련번호**, 그리고 AS"
      " 이력을 통합 관리하는 웹 프로그램입니다."
  )

  # --- 5. 사이드바 메인 메뉴 ---
  st.sidebar.markdown("### 📌 메인 메뉴")
  menu = st.sidebar.radio(
      "이동할 메뉴를 선택하세요:",
      [
          "📊 통합 현황 대시보드",
          "📝 현장 AS 일지 등록",
          "📦 자산관리",
          "🏢 설치이력관리",
      ],
  )

  # ==============================================================================
  # [메뉴 1] 통합 현황 대시보드
  # ==============================================================================
  if menu == "📊 통합 현황 대시보드":
    st.header("📊 업무용 공유 문서 통합 대시보드")

    conn = sqlite3.connect(DB_NAME)
    df_logs = pd.read_sql("SELECT * FROM maintenance_logs", conn)
    df_mat = pd.read_sql("SELECT * FROM material_status", conn)
    conn.close()

    df_office = load_google_sheet_by_name("오피스보드설치현황")
    df_build = load_google_sheet_by_name("구축설치현황")
    df_procure = load_google_sheet_by_name("조달설치")
    df_ari = load_google_sheet_by_name("ARI설치현황")

    total_sites = (
        len(df_office) + len(df_build) + len(df_procure) + len(df_ari)
    )

    col1, col2, col3, col4 = st.columns(4)
    with col1:
      st.metric(
          label="주요 설치 현장 (오피스/구축/조달/ARI)",
          value=f"{total_sites} 개소",
      )
    with col2:
      st.metric(
          label="자재 교체/입고 건수", value=f"{len(df_mat)} 건"
      )
    with col3:
      st.metric(label="누적 AS 처리 건수", value=f"{len(df_logs)} 건")
    with col4:
      st.metric(label="공유문서 연동 상태", value="실시간 동기화 🟢")

    st.divider()

    tab_a, tab_b = st.tabs(["📋 최근 AS 일지", "📦 최근 자재상태 변동"])
    with tab_a:
      if not df_logs.empty:
        df_logs_view = df_logs.sort_values(by="log_id", ascending=False).head(
            15
        )
        if "log_id" in df_logs_view.columns:
          df_logs_view = df_logs_view.drop(columns=["log_id"])
        df_logs_view = render_top_row_filter(df_logs_view, "dash_logs")
        st.dataframe(
            df_logs_view, use_container_width=True, hide_index=False
        )
      else:
        st.info("등록된 AS 이력이 없습니다.")

    with tab_b:
      if not df_mat.empty:
        df_mat_view = df_mat.sort_values(by="mat_id", ascending=False).head(15)
        if "mat_id" in df_mat_view.columns:
          df_mat_view = df_mat_view.drop(columns=["mat_id"])
        df_mat_view = render_top_row_filter(df_mat_view, "dash_mat")
        st.dataframe(
            df_mat_view, use_container_width=True, hide_index=False
        )
      else:
        st.info("등록된 자재 이력이 없습니다.")

  # ==============================================================================
  # [메뉴 2] 현장 AS 일지 등록
  # ==============================================================================
  elif menu == "📝 현장 AS 일지 등록":
    st.header("📝 현장 AS 및 작업일지 입력")
    st.markdown(
        "현장 AS 처리 내역을 기록합니다. **자재 교체가 동반된 경우** 일련번호를"
        " 입력하시면 `자산관리(자재상태)`에도 실시간 동시 반영됩니다."
    )

    with st.form("as_form"):
      col1, col2 = st.columns(2)
      with col1:
        work_date = st.date_input("작업일", datetime.today())
        building_name = st.text_input(
            "건물명", placeholder="예: 문정역테라타워"
        )
        install_position = st.text_input(
            "설치 위치", placeholder="예: ev13, L층, B1"
        )
        monitor_size = st.selectbox(
            "모니터( \" )",
            [
                "21.5\"",
                "25\"",
                "32\"",
                "34\"",
                "43\"",
                "49\"",
                "55\"",
                "65\"",
                "75\"",
                "셋탑/기타",
            ],
        )
      with col2:
        symptom = st.text_input(
            "증상", placeholder="예: 통신불량, 전원불량, 블랙스크린"
        )
        action_taken = st.text_input(
            "처리내용", placeholder="예: 모니터 교체, 라우터 전원 재연결"
        )
        old_sn = st.text_input(
            "교체전 일련번호 (회수 S/N - TL 또는 FNT)",
            placeholder="예: TL-202112160050",
        )
        new_sn = st.text_input(
            "교체후 일련번호 (투입 S/N - TL 또는 FNT)",
            placeholder="예: FNT-202512260001",
        )

      notes = st.text_area("비고", placeholder="추가 전달사항 입력")

      submitted = st.form_submit_button("AS 일지 저장하기")
      if submitted:
        if building_name and symptom and action_taken:
          conn = sqlite3.connect(DB_NAME)
          cursor = conn.cursor()

          cursor.execute(
              """
                        INSERT INTO maintenance_logs (work_date, building_name, install_position, monitor_size, symptom, action_taken, notes)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
              (
                  str(work_date),
                  building_name,
                  install_position,
                  monitor_size,
                  symptom,
                  action_taken,
                  notes,
              ),
          )

          if old_sn or new_sn:
            cursor.execute(
                """
                            INSERT INTO material_status (inbound_date, building_name, install_position, material_name, old_sn, new_sn, symptom, notes)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                (
                    str(work_date),
                    building_name,
                    install_position,
                    monitor_size.replace('"', ""),
                    old_sn,
                    new_sn,
                    symptom,
                    notes,
                ),
            )

          conn.commit()
          conn.close()
          st.success(
              f"✅ [{building_name}] AS 일지가 실시간 저장되었습니다!"
          )
        else:
          st.warning("⚠️ 건물명, 증상, 처리내용은 필수 입력 항목입니다.")

  # ==============================================================================
  # [메뉴 3] 자산관리
  # ==============================================================================
  elif menu == "📦 자산관리":
    st.header("📦 자산관리 (자재상태 및 일련번호 교체 원장)")
    st.markdown(
        "제조사 S/N(`TL-...`)과 조달청 납품 S/N(`FNT-...`)의 입출고 및 교체"
        " 이력을 실시간 관리합니다."
    )

    tab1, tab2 = st.tabs(["📋 자재상태 전체 조회 및 편집", "➕ 자재 입출고/교체 신규 등록"])

    with tab1:
      conn = sqlite3.connect(DB_NAME)
      query = """
                SELECT 
                    inbound_date AS "AS입고일",
                    building_name AS "건물명",
                    install_position AS "설치 위치",
                    material_name AS "자재명",
                    old_sn AS "교체전 일련번호",
                    new_sn AS "교체후 일련번호",
                    symptom AS "증상",
                    notes AS "비고"
                FROM material_status
                ORDER BY inbound_date DESC, mat_id DESC
            """
      df_mat = normalize_table(pd.read_sql(query, conn).fillna(""))
      conn.close()

      df_mat_filtered = render_top_row_filter(df_mat, "mat_top_filter")
      st.data_editor(
          df_mat_filtered,
          use_container_width=True,
          hide_index=False,
          num_rows="dynamic",
          key="mat_editor",
      )

    with tab2:
      st.subheader("➕ 자재상태 신규 등록")
      with st.form("material_form"):
        c1, c2 = st.columns(2)
        with c1:
          inbound_date = st.date_input("AS입고일", datetime.today())
          m_building = st.text_input("건물명", placeholder="예: 서울숲에이원")
          m_position = st.text_input("설치 위치", placeholder="예: B5층")
          m_name = st.text_input("자재명", placeholder="예: 34, 25, 셋탑")
        with c2:
          m_old_sn = st.text_input("교체전 일련번호", placeholder="예: TL-...")
          m_new_sn = st.text_input("교체후 일련번호", placeholder="예: FNT-...")
          m_symptom = st.text_input("증상", placeholder="예: 블랙스크린")
          m_notes = st.text_input("비고", placeholder="특이사항")

        if st.form_submit_button("자재상태 저장하기"):
          if m_building:
            conn = sqlite3.connect(DB_NAME)
            cursor = conn.cursor()
            cursor.execute(
                """
                            INSERT INTO material_status (inbound_date, building_name, install_position, material_name, old_sn, new_sn, symptom, notes)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                (
                    str(inbound_date),
                    m_building,
                    m_position,
                    m_name,
                    m_old_sn,
                    m_new_sn,
                    m_symptom,
                    m_notes,
                ),
            )
            conn.commit()
            conn.close()
            st.success("✅ 실시간 저장되었습니다!")
          else:
            st.warning("⚠️ 건물명은 필수입니다.")

  # ==============================================================================
  # [메뉴 4] 설치이력관리
  # ==============================================================================
  elif menu == "🏢 설치이력관리":
    st.header("🏢 설치이력관리 (설치현황 공유문서 실시간 연동)")

    SHEET_MENUS = [
        "오피스보드설치현황",
        "구축설치현황",
        "조달설치",
        "ARI설치현황",
        "칩방식설치현황",
        "타래커피설치현황",
        "전통시장설치현황",
        "식자재설치현황",
        "프로그램교체일정",
    ]

    st.sidebar.markdown("---")
    st.sidebar.markdown("### 📂 설치이력관리")
    selected_sheet = st.sidebar.radio(
        "하부 시트를 선택하세요:", SHEET_MENUS
    )

    col_title, col_btn = st.columns([4, 1])
    with col_title:
      st.subheader(f"📑 [설치이력관리 - {selected_sheet}] 전체 데이터")
    with col_btn:
      if st.button("🔄 공유문서 새로고침"):
        st.cache_data.clear()
        st.rerun()

    df_sheet = load_google_sheet_by_name(selected_sheet)

    conn = sqlite3.connect(DB_NAME)
    df_local = pd.read_sql(
        "SELECT * FROM installation_local_additions WHERE category = ? AND TRIM(COALESCE(building_name, '')) != ''",
        conn,
        params=(selected_sheet,),
    )
    conn.close()

    if not df_local.empty and not df_sheet.empty:
      local_rows = []
      for _, lrow in df_local.iterrows():
        new_entry = {col: "" for col in df_sheet.columns}
        if "건물명" in new_entry:
          new_entry["건물명"] = clean_cell(lrow.get("building_name", ""))
        if "지역1" in new_entry:
          new_entry["지역1"] = clean_cell(lrow.get("region_1", ""))
        if "지역2" in new_entry:
          new_entry["지역2"] = clean_cell(lrow.get("region_2", ""))
        if "설치대수" in new_entry:
          new_entry["설치대수"] = clean_cell(lrow.get("install_count", ""))
        if "설치일자" in new_entry:
          new_entry["설치일자"] = clean_cell(lrow.get("install_date", ""))
        if "프로그램" in new_entry:
          new_entry["프로그램"] = clean_cell(lrow.get("program", ""))
        if "version" in new_entry:
          new_entry["version"] = clean_cell(lrow.get("version", ""))
        if "E/V android" in new_entry:
          new_entry["E/V android"] = clean_cell(lrow.get("ev_android", ""))
        if "비고" in new_entry:
          new_entry["비고"] = clean_cell(lrow.get("notes", ""))
        local_rows.append(new_entry)

      if local_rows:
        df_sheet = normalize_table(
            pd.concat(
                [df_sheet, pd.DataFrame(local_rows)], ignore_index=True
            ).fillna("")
        )

    df_sheet = normalize_table(df_sheet)

    tab_list, tab_add = st.tabs(
        [f"📋 {selected_sheet} 목록 ({len(df_sheet)}건)", "➕ 신규 현장 추가"]
    )

    with tab_list:
      if not df_sheet.empty:
        filtered_sheet_df = render_top_row_filter(
            df_sheet, f"inst_{selected_sheet}"
        )
        st.data_editor(
            filtered_sheet_df,
            use_container_width=True,
            hide_index=False,
            num_rows="dynamic",
            key=f"ed_{selected_sheet}",
        )
      else:
        st.warning(
            f"[{selected_sheet}] 시트에서 데이터를 불러오지 못했습니다."
            " 공유문서 링크 권한('링크가 있는 모든 사용자 보기')을"
            " 확인해주세요."
        )

    with tab_add:
      st.subheader(f"➕ [{selected_sheet}] 신규 현장 데이터 추가")
      with st.form(f"f_{selected_sheet}"):
        c1, c2, c3 = st.columns(3)
        with c1:
          i_b = st.text_input("건물명", placeholder="건물명 입력")
          i_r1 = st.text_input("지역1", placeholder="시/도 (예: 서울)")
          i_r2 = st.text_input("지역2", placeholder="구/군 (예: 강남구)")
        with c2:
          i_c = st.text_input("설치대수", value="1")
          i_d = st.text_input("설치일자", placeholder="예: 2026. 11. 18")
          i_p = st.text_input("프로그램", placeholder="예: ARV, I-Vision")
        with c3:
          i_v = st.text_input("version", placeholder="예: 2.0.11")
          i_a = st.text_input("E/V android", placeholder="예: 5.0, 7.0")

        i_n = st.text_area("비고", placeholder="상세 내용 입력")

        if st.form_submit_button("저장하기"):
          if i_b.strip():
            conn = sqlite3.connect(DB_NAME)
            cursor = conn.cursor()
            cursor.execute(
                """
                            INSERT INTO installation_local_additions (
                                category, building_name, region_1, region_2, install_count,
                                install_date, program, version, ev_android, notes
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                (
                    selected_sheet,
                    i_b.strip(),
                    i_r1.strip(),
                    i_r2.strip(),
                    i_c.strip(),
                    i_d.strip(),
                    i_p.strip(),
                    i_v.strip(),
                    i_a.strip(),
                    i_n.strip(),
                ),
            )
            conn.commit()
            conn.close()
            st.success("✅ 추가되었습니다! 목록 탭에서 바로 확인됩니다.")
          else:
            st.warning("⚠️ 건물명은 필수 입력 항목입니다.")
