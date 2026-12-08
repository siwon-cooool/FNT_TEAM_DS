import base64
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
import re
import sqlite3
import urllib.parse
import pandas as pd
from PIL import Image
import streamlit as st
import streamlit.components.v1 as components

# --- 1. 페이지 설정 (반드시 최상단 위치) ---
st.set_page_config(
    page_title="F&T홀딩스 DS개발팀 그룹웨어", page_icon="🖥️", layout="wide"
)

# --- 2. 공유문서 및 로고 설정 ---
INSTALL_SHEET_ID = "12-GkUyvORMFkPenI5OdGQnUbVZKHGDsp4g6zgKqapEg"
MATERIAL_SHEET_ID = "1KTOuJoxxBIVM6rCL3PrQgkt7jwd4vK-kI7v4O-9aK0E"
PROCUREMENT_SHEET_ID = "1HaSkhrMVXaxtRe7q7o__qq0dd1ggRwWGfL4iwLslcP4"
MONITOR_SIZE_COL = '모니터 사이즈( " )'
FNT_SERIAL_COL = "F&T 일련번호"
FNT_SERIAL_GUIDE = "[인치/0/생산년도/월/순번]"


def build_embedded_logo_data_uri() -> str:
  """로고 파일이 있으면 우선 사용하고, 없으면 내장 로고 이미지를 생성하여 Data URI로 반환합니다."""
  base_dir = Path(__file__).resolve().parent
  file_candidates = [
      base_dir / "F&T 로고 정방형.jpg",
      base_dir / "assets" / "F&T 로고 정방형.jpg",
      base_dir / "images" / "F&T 로고 정방형.jpg",
      Path("F&T 로고 정방형.jpg"),
  ]
  for path in file_candidates:
    if path.exists():
      raw_bytes = path.read_bytes()
      encoded = base64.b64encode(raw_bytes).decode("ascii")
      return f"data:image/jpeg;base64,{encoded}"

  # 정방형 로고 캔버스(600x600) 생성: 상단 그라데이션 원형 + 곡선 'f' 심볼 + F&T HOLDINGS + (주)에프앤티홀딩스
  size = 600
  img = Image.new("RGB", (size, size), "#ffffff")
  mask = Image.new("L", (size, size), 0)

  cx, cy, r = 300, 215, 118
  for y in range(cy - r - 2, cy + r + 3):
    for x in range(cx - r - 2, cx + r + 3):
      dx = x - cx
      dy = y - cy
      if dx * dx + dy * dy <= r * r:
        # 좌상단 청록(#48b5c4) -> 우하단 블루(#2789d6) 그라데이션
        t = max(0.0, min(1.0, ((dx + r) / (2 * r)) * 0.65 + ((dy + r) / (2 * r)) * 0.35))
        red = int(72 * (1 - t) + 39 * t)
        green = int(181 * (1 - t) + 137 * t)
        blue = int(196 * (1 - t) + 214 * t)
        img.putpixel((x, y), (red, green, blue))
        mask.putpixel((x, y), 255)

  # 흰색 수평선 및 세련된 'f' 곡선 형태 합성
  symbol = Image.new("RGBA", (size, size), (0, 0, 0, 0))
  for y in range(cy - r, cy + r + 1):
    for x in range(cx - r, cx + r + 1):
      dx = x - cx
      dy = y - cy
      if dx * dx + dy * dy > r * r:
        continue

      # 중앙 수평 컷라인
      if abs(dy) <= 5:
        symbol.putpixel((x, y), (255, 255, 255, 255))
        continue

      # 상단 후크(오른쪽으로 휘어지는 곡선)
      if -95 <= dy <= -25:
        u = (dy + 95) / 70.0
        hook_x = cx - 8 + (u ** 1.6) * 56
        thickness = 12 * (0.45 + 0.55 * u)
        if abs(x - hook_x) <= thickness:
          symbol.putpixel((x, y), (255, 255, 255, 255))

      # 중앙 사선 줄기
      if -45 <= dy <= 85:
        t_stem = (dy + 45) / 130.0
        stem_x = cx + 12 - t_stem * 44
        thickness = 13 + 3 * t_stem
        if abs(x - stem_x) <= thickness:
          symbol.putpixel((x, y), (255, 255, 255, 255))

      # 하단 꼬리(왼쪽 아래로 휘어지는 곡선)
      if 65 <= dy <= 115:
        v = (dy - 65) / 50.0
        tail_x = cx - 32 - (v ** 1.4) * 28
        thickness = 14 * (1.0 - 0.55 * v)
        if abs(x - tail_x) <= thickness:
          symbol.putpixel((x, y), (255, 255, 255, 255))

  img_rgba = img.convert("RGBA")
  composed = Image.alpha_composite(img_rgba, symbol).convert("RGB")

  buf = BytesIO()
  composed.save(buf, format="JPEG", quality=92)
  encoded = base64.b64encode(buf.getvalue()).decode("ascii")
  return f"data:image/jpeg;base64,{encoded}"


def render_sidebar_logo():
  """왼쪽 사이드바 최상단에 F&T HOLDINGS 로고를 출력합니다."""
  logo_uri = build_embedded_logo_data_uri()
  st.sidebar.markdown(
      f"""
      <style>
      [data-testid="stSidebar"] > div:first-child {{
          padding-top: 1.2rem;
      }}
      .fnt-sidebar-logo-card {{
          background-color: #ffffff;
          border: 1px solid #e2e8f0;
          border-radius: 10px;
          padding: 10px 12px 8px 12px;
          margin-bottom: 12px;
          text-align: center;
      }}
      .fnt-sidebar-logo-card img {{
          width: 148px;
          max-width: 100%;
          height: auto;
          display: block;
          margin: 0 auto 4px auto;
      }}
      .fnt-sidebar-brand-title {{
          font-size: 13px;
          font-weight: 700;
          color: #4b5563;
          letter-spacing: 0.4px;
          line-height: 1.25;
      }}
      .fnt-sidebar-brand-sub {{
          font-size: 11.5px;
          font-weight: 600;
          color: #1f2937;
          line-height: 1.3;
      }}
      </style>
      <div class="fnt-sidebar-logo-card">
          <img src="{logo_uri}" alt="F&amp;T HOLDINGS 로고" />
          <div class="fnt-sidebar-brand-title">F&amp;T HOLDINGS</div>
          <div class="fnt-sidebar-brand-sub">(주)에프앤티홀딩스</div>
      </div>
      """,
      unsafe_allow_html=True,
  )


# AS일지 공유문서의 '자재상태'를 제외한 연도별 시트 및 대표 연도 범위
AS_LOG_SHEET_YEAR_MAP = [
    ("26년", {2026}),
    ("25년", {2025}),
    ("24년", {2024}),
    ("22,23년", {2022, 2023}),
    ("20,21년", {2020, 2021}),
]
AS_LOG_STANDARD_COLS = [
    "작업일",
    "건물명",
    "설치 위치",
    '모니터( " )',
    "증상",
    "처리내용",
    "비고",
]


def estimate_notes_column_width(
    series: pd.Series,
    header_label: str,
    min_width: int = 180,
    max_width: int = 650,
) -> int:
  """비고 열의 가장 긴 텍스트에 맞춰 픽셀 너비를 계산합니다."""
  candidates = [str(header_label or "")]
  if series is not None and not series.empty:
    for val in series.dropna():
      s = str(val).strip()
      if s and s.lower() != "nan":
        longest_line = max((len(line) for line in s.splitlines()), default=0)
        candidates.append("가" * longest_line)

  max_visual_len = max((len(c) for c in candidates), default=0)
  estimated = int(max_visual_len * 14 + 60)
  return max(min_width, min(max_width, estimated))


def build_column_config(df: pd.DataFrame) -> dict:
  """표 열 설정을 구성합니다. 'F&T 일련번호'는 마우스오버 가이드 팝업을 표시하고, 비고란은 최대 길이에 맞춰 너비를 조절합니다."""
  config = {}
  if df is None or df.empty:
    return config

  wide_cols = {
      "발주처": 240,
      "건물명": 220,
      "설치 위치": 150,
      "제조년월": 120,
      "기존 일련번호": 190,
      "교체전 일련번호": 190,
      "교체후 일련번호": 190,
      "조달청 접수번호": 150,
      "증상": 210,
      "처리내용": 220,
  }

  for col in df.columns:
    c_clean = clean_cell(col)
    if col == FNT_SERIAL_COL or "F&T 일련번호" in col or "FNT 일련번호" in col:
      config[col] = st.column_config.TextColumn(
          FNT_SERIAL_COL,
          help=FNT_SERIAL_GUIDE,
          width=210,
      )
    elif c_clean == "비고" or re.fullmatch(r"비고(_\d+)?", c_clean):
      notes_width = estimate_notes_column_width(df[col], col)
      config[col] = st.column_config.TextColumn(
          col,
          width=notes_width,
      )
    elif col in wide_cols:
      config[col] = st.column_config.TextColumn(
          col,
          width=wide_cols[col],
      )
  return config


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


def parse_korean_or_any_date(val) -> pd.Timestamp:
  """날짜 문자열을 Timestamp로 변환합니다. 파싱 불가 시 NaT를 반환합니다."""
  s = clean_cell(val)
  if not s:
    return pd.NaT

  s_norm = re.sub(
      r"(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일?", r"\1-\2-\3", s
  )
  s_norm = re.sub(r"[./]", "-", s_norm)
  s_norm = re.sub(r"-+", "-", s_norm).strip("-")

  if re.fullmatch(r"\d{8}", s_norm):
    s_norm = f"{s_norm[:4]}-{s_norm[4:6]}-{s_norm[6:8]}"

  dt = pd.to_datetime(s_norm, errors="coerce")
  if pd.isna(dt):
    dt = pd.to_datetime(s, errors="coerce")
  return dt


def sort_by_latest_date_col(
    df: pd.DataFrame, date_col_name: str
) -> pd.DataFrame:
  """지정된 날짜 열을 기준으로 최신일자 순(내림차순) 정렬합니다."""
  if df is None or df.empty:
    return set_index_from_one(df)

  out = df.copy().reset_index(drop=True)
  if date_col_name in out.columns:
    parsed_dates = out[date_col_name].map(parse_korean_or_any_date)
    out["_parsed_date"] = parsed_dates
    out["_has_date"] = out["_parsed_date"].notna()
    out["_orig_order"] = range(len(out))
    out = out.sort_values(
        by=["_has_date", "_parsed_date", "_orig_order"],
        ascending=[False, False, True],
        kind="mergesort",
    ).drop(columns=["_parsed_date", "_has_date", "_orig_order"])

  return set_index_from_one(out)


def filter_df_by_date_range(
    df: pd.DataFrame,
    date_col_name: str,
    start_date,
    end_date,
) -> pd.DataFrame:
  """날짜 열 기준으로 start_date ~ end_date 범위 내 행만 필터링하고 최신순 정렬합니다."""
  if df is None or df.empty:
    return set_index_from_one(
        pd.DataFrame(columns=df.columns if df is not None else [])
    )

  if start_date > end_date:
    start_date, end_date = end_date, start_date

  start_ts = pd.Timestamp(start_date)
  end_ts = pd.Timestamp(end_date)

  out = df.copy().reset_index(drop=True)
  if date_col_name in out.columns:
    parsed = out[date_col_name].map(parse_korean_or_any_date)
    mask = parsed.notna() & (parsed >= start_ts) & (parsed <= end_ts)
    out = out[mask].copy()

  return sort_by_latest_date_col(out, date_col_name)


def sort_material_by_latest_date(df: pd.DataFrame) -> pd.DataFrame:
  """자재상태 데이터를 AS입고일 기준 최신일자 순(내림차순)으로 정렬합니다."""
  return sort_by_latest_date_col(df, "AS입고일")


@st.dialog("📋 일자별 상세 AS 내역", width="large")
def show_day_as_detail_dialog(target_date, day_rows: list):
  """선택한 날짜의 상세 AS 내역을 팝업 창으로 출력합니다."""
  st.markdown(f"### 📅 {target_date.strftime('%Y-%m-%d')} ({len(day_rows)}건)")
  if not day_rows:
    st.info("해당 일자에 등록된 현장 AS 내역이 없습니다.")
    return

  formatted_rows = []
  for r in day_rows:
    formatted_rows.append({
        col: clean_cell(r.get(col, "")) for col in AS_LOG_STANDARD_COLS
    })
  detail_df = set_index_from_one(
      pd.DataFrame(formatted_rows, columns=AS_LOG_STANDARD_COLS)
  )
  st.dataframe(
      detail_df,
      use_container_width=True,
      hide_index=False,
      column_config=build_column_config(detail_df),
  )


def escape_markdown_line(text: str) -> str:
  """Streamlit 버튼 마크다운 렌더링 시 특수문자가 의도치 않게 변환되지 않도록 이스케이프합니다."""
  if not text or text == "\u00A0":
    return "\u00A0"
  return re.sub(r"([\\`*_{}\[\]()#+\-.!~|])", r"\\\1", text)


def render_30day_as_calendar(df_as: pd.DataFrame, end_date):
  """최근 30일(end_date - 29일 ~ end_date)의 AS 일지를 일~토 달력 그리드로 출력하고 카드 자체를 클릭하면 팝업을 띄웁니다."""
  start_date = end_date - timedelta(days=29)
  all_days = [start_date + timedelta(days=i) for i in range(30)]

  by_day = {d: [] for d in all_days}
  if df_as is not None and not df_as.empty and "작업일" in df_as.columns:
    for _, row in df_as.iterrows():
      dt = parse_korean_or_any_date(row.get("작업일", ""))
      if pd.notna(dt):
        d_key = dt.date()
        if d_key in by_day:
          by_day[d_key].append(row.to_dict())

  weekday_names = ["일", "월", "화", "수", "목", "금", "토"]
  st.caption(
      f"조회 기간: {start_date.strftime('%Y-%m-%d')} ~"
      f" {end_date.strftime('%Y-%m-%d')} (총 30일 · 카드를 클릭하면 상세"
      " 팝업이 열립니다)"
  )

  st.markdown(
      """
      <style>
      :root {
          --as-card-font-size: 11px;
          --as-card-height: 118px;
      }
      .as-cal-header-wrap {
          margin-bottom: 14px;
      }
      .as-cal-header-cell {
          text-align: center;
          font-weight: 700;
          font-size: 13px;
          padding: 7px 0;
          border-radius: 6px;
          background: #f1f5f9;
      }
      .as-cal-blank {
          height: var(--as-card-height);
          background: #f8fafc;
          border: 1px dashed #e2e8f0;
          border-radius: 8px;
          margin-bottom: 10px;
      }
      /* 달력 그리드 내 카드 버튼: 고정 높이, 좌측 정렬, overflow 차단 */
      [data-testid="stHorizontalBlock"] [data-testid="stButton"] > button {
          height: var(--as-card-height) !important;
          min-height: var(--as-card-height) !important;
          max-height: var(--as-card-height) !important;
          width: 100% !important;
          border-radius: 8px !important;
          padding: 8px 9px !important;
          display: flex !important;
          flex-direction: column !important;
          align-items: flex-start !important;
          justify-content: flex-start !important;
          text-align: left !important;
          background-color: #ffffff !important;
          border: 1px solid #e2e8f0 !important;
          color: #475569 !important;
          box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04) !important;
          margin-bottom: 10px !important;
          overflow: hidden !important;
      }
      [data-testid="stHorizontalBlock"] [data-testid="stButton"] > button > div,
      [data-testid="stHorizontalBlock"] [data-testid="stButton"] > button > div > div {
          width: 100% !important;
          text-align: left !important;
          margin: 0 !important;
          overflow: hidden !important;
      }
      /* 마크다운 줄바꿈(  \\n)으로 생성된 4개의 개별 <p> 줄: 각각 한 줄 말줄임(...) 적용 */
      [data-testid="stHorizontalBlock"] [data-testid="stButton"] > button p {
          display: block !important;
          width: 100% !important;
          max-width: 100% !important;
          margin: 0 0 2px 0 !important;
          padding: 0 !important;
          text-align: left !important;
          white-space: nowrap !important;
          overflow: hidden !important;
          text-overflow: ellipsis !important;
          font-size: var(--as-card-font-size) !important;
          line-height: 1.4 !important;
      }
      [data-testid="stHorizontalBlock"] [data-testid="stButton"] > button p:last-child {
          margin-bottom: 0 !important;
      }
      [data-testid="stHorizontalBlock"] [data-testid="stButton"] > button:hover {
          background-color: #f8fafc !important;
          border-color: #cbd5e1 !important;
      }
      /* AS 내역이 있는 카드(secondary 버튼): 붉은 테두리 + 푸른색 글씨 */
      [data-testid="stHorizontalBlock"] [data-testid="stButton"] > button[kind="secondary"] {
          background-color: #ffffff !important;
          border: 2px solid #dc2626 !important;
          color: #1d4ed8 !important;
          font-weight: 600 !important;
      }
      [data-testid="stHorizontalBlock"] [data-testid="stButton"] > button[kind="secondary"]:hover {
          background-color: #f8fafc !important;
          border: 2px solid #dc2626 !important;
          color: #1d4ed8 !important;
      }
      </style>
      """,
      unsafe_allow_html=True,
  )

  # 브라우저 가로·세로 크기 변경에 따라 폰트 크기와 카드 높이를 자동 조정
  components.html(
      """
      <script>
      (function() {
          const parentWin = window.parent;
          const parentDoc = parentWin.document;

          function updateCardDimensions() {
              const w = parentWin.innerWidth || 1280;
              const h = parentWin.innerHeight || 800;

              const widthScale = w / 1440;
              const heightScale = h / 860;
              const combinedScale = Math.min(widthScale, Math.pow(heightScale, 0.7));

              const fontPx = Math.max(8.5, Math.min(11.8, 11.2 * combinedScale));
              const cardHeight = Math.round(Math.max(102, Math.min(132, 118 * Math.max(0.86, Math.min(1.12, combinedScale)))));

              parentDoc.documentElement.style.setProperty(
                  '--as-card-font-size',
                  fontPx.toFixed(2) + 'px'
              );
              parentDoc.documentElement.style.setProperty(
                  '--as-card-height',
                  cardHeight + 'px'
              );
          }

          updateCardDimensions();
          parentWin.removeEventListener('resize', parentWin.__asCardResizeHandler || (() => {}));
          parentWin.__asCardResizeHandler = updateCardDimensions;
          parentWin.addEventListener('resize', updateCardDimensions);

          if (parentWin.__asCardResizeObserver) {
              parentWin.__asCardResizeObserver.disconnect();
          }
          if (typeof ResizeObserver !== 'undefined') {
              const ro = new ResizeObserver(updateCardDimensions);
              ro.observe(parentDoc.documentElement);
              if (parentDoc.body) {
                  ro.observe(parentDoc.body);
              }
              parentWin.__asCardResizeObserver = ro;
          }
      })();
      </script>
      """,
      height=0,
  )

  # 요일 헤더 (일 ~ 토) 및 첫 주와의 여백
  st.markdown("<div class='as-cal-header-wrap'>", unsafe_allow_html=True)
  header_cols = st.columns(7)
  for idx, wname in enumerate(weekday_names):
    color = (
        "#dc2626" if idx == 0 else ("#1d4ed8" if idx == 6 else "#334155")
    )
    header_cols[idx].markdown(
        f"<div class='as-cal-header-cell' style='color:{color};'>{wname}</div>",
        unsafe_allow_html=True,
    )
  st.markdown("</div>", unsafe_allow_html=True)

  # 일요일 시작 기준(0=일 ~ 6=토) 앞 빈칸 채우기
  first_sun_offset = (start_date.weekday() + 1) % 7
  grid_cells = [None] * first_sun_offset + all_days
  while len(grid_cells) % 7 != 0:
    grid_cells.append(None)

  today_date = datetime.today().date()

  for week_start in range(0, len(grid_cells), 7):
    week_days = grid_cells[week_start : week_start + 7]
    cols = st.columns(7)
    for c_idx, d_item in enumerate(week_days):
      with cols[c_idx]:
        if d_item is None:
          st.markdown("<div class='as-cal-blank'></div>", unsafe_allow_html=True)
        else:
          items = by_day[d_item]
          cnt = len(items)
          is_today = d_item == today_date
          day_prefix = "☀️ " if is_today else ""

          # 고정 순서 4줄 (각 줄은 독립된 단락으로 분리되어 한 줄씩 ellipsis 처리됨)
          # 1: 일자(총 N건)
          # 2: 건물명
          # 3: 건물명
          # 4: +N건 더 있음(3건 이상 되는 경우 출력)
          line1 = escape_markdown_line(
              f"{day_prefix}{d_item.strftime('%m/%d')}(총 {cnt}건)"
          )
          line2 = (
              escape_markdown_line(
                  clean_cell(items[0].get("건물명", "")) or "건물미상"
              )
              if cnt >= 1
              else "\u00A0"
          )
          line3 = (
              escape_markdown_line(
                  clean_cell(items[1].get("건물명", "")) or "건물미상"
              )
              if cnt >= 2
              else "\u00A0"
          )
          line4 = (
              escape_markdown_line(f"+{cnt - 2}건 더 있음")
              if cnt >= 3
              else "\u00A0"
          )

          # 빈 줄 두 개(\n\n)로 구분하면 Streamlit 버튼 마크다운이 각각 독립된 <p> 블록으로 렌더링함
          card_text = "\n\n".join([line1, line2, line3, line4])
          btn_type = "secondary" if cnt > 0 else "tertiary"

          if st.button(
              card_text,
              key=f"cal_card_{d_item.strftime('%Y%m%d')}",
              type=btn_type,
              use_container_width=True,
          ):
            show_day_as_detail_dialog(d_item, items)


def is_general_row_number_series(series: pd.Series) -> bool:
  """열 값이 일반 행의 연속 숫자 순번(1, 2, 3...)인지 판별합니다."""
  non_empty = [clean_cell(v) for v in series if clean_cell(v) != ""]
  if not non_empty:
    return False
  int_vals = []
  for v in non_empty:
    if re.fullmatch(r"\d+", v):
      int_vals.append(int(v))
    else:
      return False
  return int_vals[0] == 1 and all(
      int_vals[i] >= int_vals[i - 1] for i in range(1, len(int_vals))
  )


def normalize_table(df: pd.DataFrame) -> pd.DataFrame:
  """'비고_5' -> '설치대수', '비고_6'(및 '설치일'/'설치일자') -> '설치일자'로 매핑하고 불필요/순번 열을 제거합니다."""
  if df is None or df.empty:
    return set_index_from_one(df)

  out = df.copy()
  rename_map = {}
  drop_cols = []

  for col in out.columns:
    c = clean_cell(col)
    c_nospace = c.replace(" ", "")

    if c in ["비고_1", "No."] or re.fullmatch(r"\d+", c):
      drop_cols.append(col)
    elif is_general_row_number_series(out[col]):
      drop_cols.append(col)
    elif c == "비고_5" or c_nospace in ["설치대수", "대수"]:
      rename_map[col] = "설치대수"
    elif c == "비고_6" or c_nospace in ["설치일", "설치일자"]:
      rename_map[col] = "설치일자"
    elif "F&T일련번호" in c_nospace or "FNT일련번호" in c_nospace:
      rename_map[col] = FNT_SERIAL_COL

  if drop_cols:
    out = out.drop(columns=drop_cols)
  if rename_map:
    out = out.rename(columns=rename_map)

  for target_col in ["설치대수", "설치일자", FNT_SERIAL_COL]:
    dup_cols = [
        c
        for c in out.columns
        if c == target_col or c.startswith(f"{target_col}_")
    ]
    if len(dup_cols) > 1:
      base = out[dup_cols[0]].astype(str).map(clean_cell)
      for extra in dup_cols[1:]:
        extra_vals = out[extra].astype(str).map(clean_cell)
        base = base.where(base != "", extra_vals)
      out = out.drop(columns=dup_cols)
      out[target_col] = base

  for col in out.columns:
    out[col] = out[col].astype(str).map(clean_cell)

  return set_index_from_one(out)


@st.cache_data(ttl=60)
def load_google_sheet_by_name(
    sheet_name: str, spreadsheet_id: str = INSTALL_SHEET_ID
) -> pd.DataFrame:
  """공유문서에서 지정된 시트의 표 데이터를 그대로 읽어옵니다."""
  encoded_name = urllib.parse.quote(sheet_name)
  url = f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/gviz/tq?tqx=out:csv&sheet={encoded_name}"

  try:
    raw_df = pd.read_csv(url, header=None, dtype=str, keep_default_na=False)
  except Exception as e:
    st.error(f"시트 데이터를 불러오는 중 오류가 발생했습니다 ({sheet_name}): {e}")
    return set_index_from_one(pd.DataFrame())

  if raw_df.empty:
    return set_index_from_one(pd.DataFrame())

  header_idx = None
  for idx, row in raw_df.iterrows():
    vals = [clean_cell(v) for v in row.values]
    if "건물명" in vals:
      header_idx = idx
      break

  if header_idx is None:
    return set_index_from_one(pd.DataFrame())

  headers = [clean_cell(c) for c in raw_df.iloc[header_idx]]
  body = raw_df.iloc[header_idx + 1 :].copy()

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


@st.cache_data(ttl=60)
def load_single_as_log_sheet(sheet_name: str) -> pd.DataFrame:
  """AS일지 공유문서의 개별 연도별 탭을 표준 열 구조로 읽어옵니다."""
  encoded_name = urllib.parse.quote(sheet_name)
  url = f"https://docs.google.com/spreadsheets/d/{MATERIAL_SHEET_ID}/gviz/tq?tqx=out:csv&sheet={encoded_name}"

  try:
    raw_df = pd.read_csv(url, header=None, dtype=str, keep_default_na=False)
  except Exception:
    return pd.DataFrame(columns=AS_LOG_STANDARD_COLS)

  if raw_df.empty:
    return pd.DataFrame(columns=AS_LOG_STANDARD_COLS)

  header_idx = None
  for idx, row in raw_df.iterrows():
    vals = [clean_cell(v) for v in row.values]
    if "작업일" in vals and ("건물명" in vals or "장소" in vals):
      header_idx = idx
      break

  if header_idx is None:
    return pd.DataFrame(columns=AS_LOG_STANDARD_COLS)

  headers = [clean_cell(c) for c in raw_df.iloc[header_idx]]
  body = raw_df.iloc[header_idx + 1 :].copy()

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
    return pd.DataFrame(columns=AS_LOG_STANDARD_COLS)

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

  standardized = pd.DataFrame(index=df.index)
  standardized["작업일"] = df["작업일"] if "작업일" in df.columns else ""

  if "건물명" in df.columns:
    standardized["건물명"] = df["건물명"]
  elif "장소" in df.columns:
    standardized["건물명"] = df["장소"]
  else:
    standardized["건물명"] = ""

  if "설치 위치" in df.columns:
    standardized["설치 위치"] = df["설치 위치"]
  elif "모니터" in df.columns and '모니터( " )' not in df.columns:
    standardized["설치 위치"] = df["모니터"]
  else:
    standardized["설치 위치"] = ""

  if '모니터( " )' in df.columns:
    standardized['모니터( " )'] = df['모니터( " )']
  elif "파손" in df.columns:
    standardized['모니터( " )'] = df["파손"]
  else:
    standardized['모니터( " )'] = ""

  if "증상" in df.columns:
    standardized["증상"] = df["증상"]
  elif "내용1" in df.columns:
    standardized["증상"] = df["내용1"]
  else:
    standardized["증상"] = ""

  if "처리내용" in df.columns:
    standardized["처리내용"] = df["처리내용"]
  elif "내용2" in df.columns:
    standardized["처리내용"] = df["내용2"]
  else:
    standardized["처리내용"] = ""

  standardized["비고"] = df["비고"] if "비고" in df.columns else ""

  standardized = standardized[
      ~((standardized["작업일"] == "") & (standardized["건물명"] == ""))
  ]
  standardized = standardized[
      ~standardized["건물명"].isin(["합계", "총계", "소계", "계"])
  ]

  return standardized[AS_LOG_STANDARD_COLS]


@st.cache_data(ttl=60)
def load_as_logs_by_date_range(start_date, end_date) -> pd.DataFrame:
  """선택한 조회일 범위(start_date ~ end_date)에 해당하는 AS일지 시트만 읽어 최신순으로 반환합니다."""
  if start_date > end_date:
    start_date, end_date = end_date, start_date

  target_years = set(range(start_date.year, end_date.year + 1))
  sheets_to_load = [
      sname
      for sname, syears in AS_LOG_SHEET_YEAR_MAP
      if syears & target_years
  ]
  if not sheets_to_load:
    sheets_to_load = [AS_LOG_SHEET_YEAR_MAP[0][0]]

  frames = []
  for sname in sheets_to_load:
    part = load_single_as_log_sheet(sname)
    if not part.empty:
      frames.append(part)

  if not frames:
    return set_index_from_one(pd.DataFrame(columns=AS_LOG_STANDARD_COLS))

  merged = pd.concat(frames, ignore_index=True).fillna("")
  return filter_df_by_date_range(merged, "작업일", start_date, end_date)


@st.cache_data(ttl=60)
def load_material_status_sheet(
    sheet_name: str = "자재상태",
) -> pd.DataFrame:
  """AS일지 공유문서의 '자재상태' 시트(2행 병합 헤더 포함)를 읽어옵니다."""
  encoded_name = urllib.parse.quote(sheet_name)
  url = f"https://docs.google.com/spreadsheets/d/{MATERIAL_SHEET_ID}/gviz/tq?tqx=out:csv&sheet={encoded_name}"

  try:
    raw_df = pd.read_csv(url, header=None, dtype=str, keep_default_na=False)
  except Exception as e:
    st.error(
        f"자재상태 시트를 불러오는 중 오류가 발생했습니다 ({sheet_name}): {e}"
    )
    return set_index_from_one(pd.DataFrame())

  if raw_df.empty:
    return set_index_from_one(pd.DataFrame())

  header_idx = None
  for idx, row in raw_df.iterrows():
    vals = [clean_cell(v) for v in row.values]
    if "AS입고일" in vals and "건물명" in vals:
      header_idx = idx
      break

  if header_idx is None:
    return set_index_from_one(pd.DataFrame())

  prev_row = (
      [clean_cell(c) for c in raw_df.iloc[header_idx - 1]]
      if header_idx > 0
      else []
  )
  headers = [clean_cell(c) for c in raw_df.iloc[header_idx]]
  body = raw_df.iloc[header_idx + 1 :].copy()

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
    upper_h = prev_row[i] if i < len(prev_row) else ""

    if h == "일련번호":
      if "교체전" in upper_h:
        base_name = "교체전 일련번호"
      elif "교체후" in upper_h:
        base_name = "교체후 일련번호"
      else:
        base_name = "일련번호"
    elif h == "자재명":
      base_name = MONITOR_SIZE_COL
    elif h != "":
      base_name = h
    else:
      base_name = f"비고_{i + 1}"

    if base_name in seen:
      seen[base_name] += 1
      final_name = f"{base_name}_{seen[base_name]}"
    else:
      seen[base_name] = 0
      final_name = base_name
    col_names.append(final_name)

  df.columns = col_names

  for col in df.columns:
    df[col] = df[col].astype(str).map(clean_cell)

  if "건물명" in df.columns and "AS입고일" in df.columns:
    df = df[~((df["건물명"] == "") & (df["AS입고일"] == ""))]
    df = df[~df["건물명"].isin(["합계", "총계", "소계", "계"])]

  return set_index_from_one(df)


@st.cache_data(ttl=60)
def load_procurement_delivery_sheet(sheet_name: str) -> pd.DataFrame:
  """조달납품현황 공유문서의 품목 시트(25인치, 32인치, 55인치, 셋톱박스)를 읽어옵니다."""
  encoded_name = urllib.parse.quote(sheet_name)
  url = f"https://docs.google.com/spreadsheets/d/{PROCUREMENT_SHEET_ID}/gviz/tq?tqx=out:csv&sheet={encoded_name}"

  try:
    raw_df = pd.read_csv(url, header=None, dtype=str, keep_default_na=False)
  except Exception as e:
    st.error(
        f"조달납품현황 시트를 불러오는 중 오류가 발생했습니다 ({sheet_name}): {e}"
    )
    return set_index_from_one(pd.DataFrame())

  if raw_df.empty:
    return set_index_from_one(pd.DataFrame())

  header_idx = None
  for idx, row in raw_df.iterrows():
    vals = [clean_cell(v) for v in row.values]
    if any(
        any(
            k in v
            for k in ["물품식별번호", "발주처", "기존 일련번호", "F&T 일련번호"]
        )
        for v in vals
    ):
      header_idx = idx
      break

  if header_idx is None:
    return set_index_from_one(pd.DataFrame())

  headers = [clean_cell(c) for c in raw_df.iloc[header_idx]]
  body = raw_df.iloc[header_idx + 1 :].copy()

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
    h_nospace = h.replace(" ", "")
    if "F&T일련번호" in h_nospace or "FNT일련번호" in h_nospace:
      base_name = FNT_SERIAL_COL
    elif h != "":
      base_name = h
    else:
      base_name = "구분" if i == 0 else f"비고_{i + 1}"

    if base_name in seen:
      seen[base_name] += 1
      final_name = f"{base_name}_{seen[base_name]}"
    else:
      seen[base_name] = 0
      final_name = base_name
    col_names.append(final_name)

  df.columns = col_names

  for col in df.columns:
    df[col] = df[col].astype(str).map(clean_cell)

  drop_cols = []
  for col in df.columns:
    if col == "구분":
      non_empty = [clean_cell(v) for v in df[col] if clean_cell(v) != ""]
      if not non_empty or all(re.fullmatch(r"\d+", v) for v in non_empty):
        drop_cols.append(col)
    elif is_general_row_number_series(df[col]):
      drop_cols.append(col)

  if drop_cols:
    df = df.drop(columns=drop_cols)

  df = df[df.apply(lambda r: any(clean_cell(v) != "" for v in r), axis=1)]

  return set_index_from_one(df)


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


def get_as_logs_for_period(start_date, end_date) -> pd.DataFrame:
  """지정된 조회 기간(start_date ~ end_date)의 공유문서 + 로컬 DB AS일지를 최신순으로 반환합니다."""
  df_sheet_as = load_as_logs_by_date_range(start_date, end_date)

  conn = sqlite3.connect(DB_NAME)
  df_local_as = pd.read_sql(
      "SELECT * FROM maintenance_logs ORDER BY work_date DESC, log_id DESC",
      conn,
  ).fillna("")
  conn.close()

  if not df_local_as.empty:
    local_rows = []
    for _, lrow in df_local_as.iterrows():
      local_rows.append({
          "작업일": clean_cell(lrow.get("work_date", "")),
          "건물명": clean_cell(lrow.get("building_name", "")),
          "설치 위치": clean_cell(lrow.get("install_position", "")),
          '모니터( " )': clean_cell(lrow.get("monitor_size", "")),
          "증상": clean_cell(lrow.get("symptom", "")),
          "처리내용": clean_cell(lrow.get("action_taken", "")),
          "비고": clean_cell(lrow.get("notes", "")),
      })
    df_local_std = filter_df_by_date_range(
        pd.DataFrame(local_rows, columns=AS_LOG_STANDARD_COLS),
        "작업일",
        start_date,
        end_date,
    )
    if not df_local_std.empty:
      df_combined = pd.concat(
          [df_local_std, df_sheet_as], ignore_index=True
      ).fillna("")
    else:
      df_combined = df_sheet_as.copy()
  else:
    df_combined = df_sheet_as.copy()

  return sort_by_latest_date_col(df_combined, "작업일")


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


def render_top_row_filter(
    df: pd.DataFrame,
    key_prefix: str,
    exclude_cols=None,
    allowed_cols=None,
) -> pd.DataFrame:
  """목록 상단 1행에 [열 선택] + [값 선택] 드롭다운을 배치하여 필터링합니다."""
  if df is None or df.empty:
    return set_index_from_one(df)

  df = set_index_from_one(df)

  if allowed_cols is not None:
    allowed_set = {clean_cell(c).replace(" ", "") for c in allowed_cols}
    filterable_cols = [
        col
        for col in df.columns
        if clean_cell(col).replace(" ", "") in allowed_set
    ]
  else:
    excluded_set = {clean_cell(c).replace(" ", "") for c in (exclude_cols or [])}
    filterable_cols = []
    for col in df.columns:
      c_clean = clean_cell(col)
      c_nospace = c_clean.replace(" ", "")
      if c_nospace in excluded_set or (
          "비고" in excluded_set and re.fullmatch(r"비고(_\d+)?", c_clean)
      ):
        continue
      filterable_cols.append(col)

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
  st.title("F&T홀딩스 DS개발팀 그룹웨어")

  # --- 5. 사이드바 상단 로고 및 메인 메뉴 ---
  render_sidebar_logo()
  st.sidebar.markdown("### 📌 메인 메뉴")
  menu = st.sidebar.radio(
      "이동할 메뉴를 선택하세요:",
      [
          "📊 통합 현황 대시보드",
          "📝 현장 AS 일지",
          "📦 자산관리",
          "🏢 설치이력관리",
      ],
  )

  # ==============================================================================
  # [메뉴 1] 통합 현황 대시보드
  # ==============================================================================
  if menu == "📊 통합 현황 대시보드":
    st.header("DS개발팀 업무 현황")

    today = datetime.today().date()
    default_start = today - timedelta(days=29)

    conn = sqlite3.connect(DB_NAME)
    df_mat_local = pd.read_sql("SELECT * FROM material_status", conn)
    conn.close()

    df_office = load_google_sheet_by_name("오피스보드설치현황")
    df_build = load_google_sheet_by_name("구축설치현황")
    df_procure = load_google_sheet_by_name("조달설치")
    df_ari = load_google_sheet_by_name("ARI설치현황")
    df_mat_sheet = load_material_status_sheet("자재상태")
    df_recent_as = get_as_logs_for_period(default_start, today)

    total_sites = (
        len(df_office) + len(df_build) + len(df_procure) + len(df_ari)
    )
    total_mat_count = len(df_mat_sheet) + len(df_mat_local)

    col1, col2, col3, col4 = st.columns(4)
    with col1:
      st.metric(
          label="주요 설치 현장 (오피스/구축/조달/ARI)",
          value=f"{total_sites} 개소",
      )
    with col2:
      st.metric(label="자재상태 누적 건수", value=f"{total_mat_count} 건")
    with col3:
      st.metric(
          label="최근 30일 AS 처리 건수", value=f"{len(df_recent_as)} 건"
      )
    with col4:
      st.metric(label="공유문서 연동 상태", value="실시간 동기화 🟢")

    st.divider()

    tab_a, tab_b = st.tabs(["📅 최근 30일 AS 일지", "📦 최근 자재상태 변동"])
    with tab_a:
      render_30day_as_calendar(df_recent_as, today)

    with tab_b:
      if not df_mat_sheet.empty:
        df_mat_merged = df_mat_sheet.copy()
        if not df_mat_local.empty:
          local_mat_rows = []
          for _, lrow in df_mat_local.iterrows():
            new_entry = {col: "" for col in df_mat_sheet.columns}
            if "AS입고일" in new_entry:
              new_entry["AS입고일"] = clean_cell(lrow.get("inbound_date", ""))
            if "건물명" in new_entry:
              new_entry["건물명"] = clean_cell(lrow.get("building_name", ""))
            if "설치 위치" in new_entry:
              new_entry["설치 위치"] = clean_cell(
                  lrow.get("install_position", "")
              )
            if MONITOR_SIZE_COL in new_entry:
              new_entry[MONITOR_SIZE_COL] = clean_cell(
                  lrow.get("material_name", "")
              )
            if "교체전 일련번호" in new_entry:
              new_entry["교체전 일련번호"] = clean_cell(lrow.get("old_sn", ""))
            if "교체후 일련번호" in new_entry:
              new_entry["교체후 일련번호"] = clean_cell(lrow.get("new_sn", ""))
            if "증상" in new_entry:
              new_entry["증상"] = clean_cell(lrow.get("symptom", ""))
            if "비고" in new_entry:
              new_entry["비고"] = clean_cell(lrow.get("notes", ""))
            local_mat_rows.append(new_entry)
          if local_mat_rows:
            df_mat_merged = pd.concat(
                [pd.DataFrame(local_mat_rows), df_mat_merged],
                ignore_index=True,
            ).fillna("")

        df_mat_view = filter_df_by_date_range(
            df_mat_merged, "AS입고일", default_start, today
        )
        st.caption(
            f"조회 기간: {default_start.strftime('%Y-%m-%d')} ~"
            f" {today.strftime('%Y-%m-%d')} (최근 30일 자재상태 변동)"
        )
        df_mat_view = render_top_row_filter(
            df_mat_view,
            "dash_mat",
            exclude_cols=[
                "AS입고일",
                "설치 위치",
                "교체전 일련번호",
                "교체후 일련번호",
                "비고",
            ],
        )
        st.dataframe(
            df_mat_view,
            use_container_width=True,
            hide_index=False,
            column_config=build_column_config(df_mat_view),
        )
      else:
        st.info("자재상태 공유문서 데이터를 불러오지 못했습니다.")

  # ==============================================================================
  # [메뉴 2] 현장 AS 일지
  # ==============================================================================
  elif menu == "📝 현장 AS 일지":
    col_title, col_btn = st.columns([4, 1])
    with col_title:
      st.header("📝 현장 AS 일지")
    with col_btn:
      if st.button("🔄 공유문서 새로고침", key="refresh_as_log_sheet"):
        st.cache_data.clear()
        st.rerun()

    st.markdown(
        "조회 시작일과 종료일을 선택한 뒤 **조회** 버튼을 누르면 해당 기간의"
        " AS 일지가 최신순으로 출력됩니다."
    )

    today = datetime.today().date()
    default_start = today - timedelta(days=30)

    if "as_start_date_input" not in st.session_state:
      st.session_state["as_start_date_input"] = default_start
    if "as_end_date_input" not in st.session_state:
      st.session_state["as_end_date_input"] = today
    if "as_applied_start" not in st.session_state:
      st.session_state["as_applied_start"] = default_start
    if "as_applied_end" not in st.session_state:
      st.session_state["as_applied_end"] = today

    def apply_as_search_callback():
      s_val = st.session_state.get("as_start_date_input", default_start)
      e_val = st.session_state.get("as_end_date_input", today)
      if s_val > e_val:
        s_val, e_val = e_val, s_val
        st.session_state["as_start_date_input"] = s_val
        st.session_state["as_end_date_input"] = e_val
      st.session_state["as_applied_start"] = s_val
      st.session_state["as_applied_end"] = e_val

    def reset_as_30d_callback():
      st.session_state["as_start_date_input"] = default_start
      st.session_state["as_end_date_input"] = today
      st.session_state["as_applied_start"] = default_start
      st.session_state["as_applied_end"] = today

    d_col1, d_col2, d_col3, d_col4 = st.columns([2, 2, 1.3, 1.7])
    with d_col1:
      st.date_input("조회 시작일", key="as_start_date_input")
    with d_col2:
      st.date_input("조회 종료일", key="as_end_date_input")
    with d_col3:
      st.markdown("<div style='padding-top: 28px;'></div>", unsafe_allow_html=True)
      st.button(
          "🔍 조회",
          key="apply_as_search_btn",
          on_click=apply_as_search_callback,
          use_container_width=True,
      )
    with d_col4:
      st.markdown("<div style='padding-top: 28px;'></div>", unsafe_allow_html=True)
      st.button(
          "🗓️ 최근 30일로 초기화",
          key="reset_as_30d",
          on_click=reset_as_30d_callback,
          use_container_width=True,
      )

    applied_start = st.session_state["as_applied_start"]
    applied_end = st.session_state["as_applied_end"]

    df_period_as = get_as_logs_for_period(applied_start, applied_end)

    tab_as_list, tab_as_add = st.tabs(
        [
            f"📋 조회 결과 목록 ({len(df_period_as)}건)",
            "➕ 현장 AS 일지 신규 입력",
        ]
    )

    with tab_as_list:
      if not df_period_as.empty:
        df_as_filtered = render_top_row_filter(
            df_period_as,
            f"as_log_{applied_start}_{applied_end}",
            exclude_cols=["작업일", "설치 위치", "비고"],
        )
        st.data_editor(
            df_as_filtered,
            use_container_width=True,
            hide_index=False,
            height=420,
            num_rows="dynamic",
            column_config=build_column_config(df_as_filtered),
            key=f"as_log_editor_{applied_start}_{applied_end}",
        )
      else:
        st.info(
            f"선택한 조회 기간({applied_start} ~ {applied_end})에 해당하는 현장"
            " AS 일지가 없습니다. 일자를 변경한 뒤 '조회' 버튼을 눌러주세요."
        )

    with tab_as_add:
      st.subheader("➕ 현장 AS 및 작업일지 신규 입력")
      with st.form("as_form"):
        col1, col2 = st.columns(2)
        with col1:
          work_date = st.date_input("작업일", datetime.today())
          building_name = st.text_input("건물명", placeholder="예: 문정역테라타워")
          install_position = st.text_input(
              "설치 위치", placeholder="예: ev13, L층, B1"
          )
          monitor_size = st.selectbox(
              '모니터( " )',
              [
                  '21.5"',
                  '25"',
                  '32"',
                  '34"',
                  '43"',
                  '49"',
                  '55"',
                  '65"',
                  '75"',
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
          notes = st.text_area(
              "비고", placeholder="추가 전달사항 입력", height=108
          )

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

            conn.commit()
            conn.close()
            st.success(f"✅ [{building_name}] AS 일지가 실시간 저장되었습니다!")
          else:
            st.warning("⚠️ 건물명, 증상, 처리내용은 필수 입력 항목입니다.")

  # ==============================================================================
  # [메뉴 3] 자산관리
  # ==============================================================================
  elif menu == "📦 자산관리":
    st.header("📦 자산관리 (자재상태 및 조달납품 일련번호 원장)")
    st.markdown(
        "제조사 S/N(`TL-...`)과 조달청 납품 S/N(`FNT-...`)의 입출고 및 교체"
        " 이력을 공유문서와 실시간 동기화하여 관리합니다."
    )

    st.sidebar.markdown("---")
    st.sidebar.markdown("### 📂 자산관리")
    selected_asset_sub = st.sidebar.radio(
        "하부 메뉴를 선택하세요:", ["자재상태", "조달납품현황"]
    )

    if selected_asset_sub == "자재상태":
      col_title, col_btn = st.columns([4, 1])
      with col_title:
        st.subheader("📑 [자산관리 > 자재상태] 전체 데이터")
      with col_btn:
        if st.button("🔄 공유문서 새로고침", key="refresh_material_sheet"):
          st.cache_data.clear()
          st.rerun()

      df_sheet_mat = load_material_status_sheet("자재상태")

      conn = sqlite3.connect(DB_NAME)
      df_local_mat = pd.read_sql(
          "SELECT * FROM material_status ORDER BY inbound_date DESC, mat_id DESC",
          conn,
      ).fillna("")
      conn.close()

      if not df_local_mat.empty and not df_sheet_mat.empty:
        local_rows = []
        for _, lrow in df_local_mat.iterrows():
          new_entry = {col: "" for col in df_sheet_mat.columns}
          if "AS입고일" in new_entry:
            new_entry["AS입고일"] = clean_cell(lrow.get("inbound_date", ""))
          if "건물명" in new_entry:
            new_entry["건물명"] = clean_cell(lrow.get("building_name", ""))
          if "설치 위치" in new_entry:
            new_entry["설치 위치"] = clean_cell(lrow.get("install_position", ""))
          if MONITOR_SIZE_COL in new_entry:
            new_entry[MONITOR_SIZE_COL] = clean_cell(
                lrow.get("material_name", "")
            )
          if "교체전 일련번호" in new_entry:
            new_entry["교체전 일련번호"] = clean_cell(lrow.get("old_sn", ""))
          if "교체후 일련번호" in new_entry:
            new_entry["교체후 일련번호"] = clean_cell(lrow.get("new_sn", ""))
          if "증상" in new_entry:
            new_entry["증상"] = clean_cell(lrow.get("symptom", ""))
          if "비고" in new_entry:
            new_entry["비고"] = clean_cell(lrow.get("notes", ""))
          local_rows.append(new_entry)

        if local_rows:
          df_sheet_mat = pd.concat(
              [pd.DataFrame(local_rows), df_sheet_mat], ignore_index=True
          ).fillna("")

      df_sheet_mat = sort_material_by_latest_date(df_sheet_mat)

      tab1, tab2 = st.tabs(
          [f"📋 자재상태 목록 ({len(df_sheet_mat)}건)", "➕ 자재 입출고/교체 신규 등록"]
      )

      with tab1:
        if not df_sheet_mat.empty:
          parsed_col = (
              df_sheet_mat["AS입고일"].map(parse_korean_or_any_date)
              if "AS입고일" in df_sheet_mat.columns
              else pd.Series([pd.NaT] * len(df_sheet_mat))
          )
          year_labels = parsed_col.map(
              lambda d: f"{int(d.year)}년" if pd.notna(d) else "연도 미상"
          )
          available_years = sorted(
              [y for y in year_labels.unique() if y != "연도 미상"],
              reverse=True,
          )
          if "연도 미상" in year_labels.values:
            available_years.append("연도 미상")

          year_options = available_years + ["전체"]
          selected_year = st.radio(
              "연도별 구분 보기:",
              options=year_options,
              horizontal=True,
              key="mat_year_selector",
          )

          if selected_year == "전체":
            df_year_view = df_sheet_mat.copy()
          else:
            df_year_view = df_sheet_mat[year_labels == selected_year].copy()

          df_year_view = sort_material_by_latest_date(df_year_view)

          df_mat_filtered = render_top_row_filter(
              df_year_view,
              f"mat_자재상태_{selected_year}",
              exclude_cols=[
                  "AS입고일",
                  "설치 위치",
                  "교체전 일련번호",
                  "교체후 일련번호",
                  "비고",
              ],
          )
          st.data_editor(
              df_mat_filtered,
              use_container_width=True,
              hide_index=False,
              height=420,
              num_rows="dynamic",
              column_config=build_column_config(df_mat_filtered),
              key=f"mat_editor_자재상태_{selected_year}",
          )
        else:
          st.warning(
              "[자재상태] 시트에서 데이터를 불러오지 못했습니다. 공유문서"
              " 링크 권한('링크가 있는 모든 사용자 보기')을 확인해주세요."
          )

      with tab2:
        st.subheader("➕ 자재상태 신규 등록")
        with st.form("material_form"):
          c1, c2 = st.columns(2)
          with c1:
            inbound_date = st.date_input("AS입고일", datetime.today())
            m_building = st.text_input("건물명", placeholder="예: 서울숲에이원")
            m_position = st.text_input("설치 위치", placeholder="예: B5층")
            m_name = st.text_input(
                MONITOR_SIZE_COL, placeholder="예: 34, 25, 셋탑"
            )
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

    elif selected_asset_sub == "조달납품현황":
      PROCUREMENT_ITEMS = ["25인치", "32인치", "55인치", "셋톱박스"]
      st.sidebar.markdown("#### ↳ 조달납품현황 품목")
      selected_proc_item = st.sidebar.radio(
          "품목을 선택하세요:", PROCUREMENT_ITEMS, key="proc_item_radio"
      )

      col_title, col_btn = st.columns([4, 1])
      with col_title:
        st.subheader(
            f"📑 [자산관리 > 조달납품현황 > {selected_proc_item}] 전체 데이터"
        )
      with col_btn:
        if st.button("🔄 공유문서 새로고침", key="refresh_proc_sheet"):
          st.cache_data.clear()
          st.rerun()

      df_proc = load_procurement_delivery_sheet(selected_proc_item)

      if not df_proc.empty:
        df_proc_filtered = render_top_row_filter(
            df_proc,
            f"proc_{selected_proc_item}",
            allowed_cols=["발주처"],
        )
        st.data_editor(
            df_proc_filtered,
            use_container_width=True,
            hide_index=False,
            height=420,
            num_rows="dynamic",
            column_config=build_column_config(df_proc_filtered),
            key=f"proc_editor_{selected_proc_item}",
        )
      else:
        st.warning(
            f"[자산관리 > 조달납품현황 > {selected_proc_item}] 시트에서"
            " 데이터를 불러오지 못했습니다. 공유문서 링크 권한('링크가 있는"
            " 모든 사용자 보기')을 확인해주세요."
        )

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
    selected_sheet = st.sidebar.radio("하부 시트를 선택하세요:", SHEET_MENUS)

    col_title, col_btn = st.columns([4, 1])
    with col_title:
      st.subheader(f"📑 [설치이력관리 - {selected_sheet}] 전체 데이터")
    with col_btn:
      if st.button("🔄 공유문서 새로고침", key="refresh_install_sheet"):
        st.cache_data.clear()
        st.rerun()

    df_sheet = load_google_sheet_by_name(selected_sheet, INSTALL_SHEET_ID)

    conn = sqlite3.connect(DB_NAME)
    df_local = pd.read_sql(
        "SELECT * FROM installation_local_additions WHERE category = ? AND"
        " TRIM(COALESCE(building_name, '')) != ''",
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
            df_sheet,
            f"inst_{selected_sheet}",
            exclude_cols=["설치대수", "설치일자", "프로그램", "비고"],
        )
        st.data_editor(
            filtered_sheet_df,
            use_container_width=True,
            hide_index=False,
            height=420,
            num_rows="dynamic",
            column_config=build_column_config(filtered_sheet_df),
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
