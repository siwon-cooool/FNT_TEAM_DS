def get_date_column_name(df: pd.DataFrame):
  """메뉴별 기준 날짜 열 이름을 반환합니다."""
  if df is None or df.empty:
    return None
  for candidate in ["작업일", "AS입고일", "설치일자", "납품일자", "일자"]:
    if candidate in df.columns:
      return candidate
  return None


def prepend_pending_rows_and_sort(
    df: pd.DataFrame,
    editor_key: str,
    date_col: str = None,
) -> pd.DataFrame:
  """저장 전까지는 첫 줄에 추가된 행을 유지하고, 기준 날짜 열이 있으면 기존 행은 최신순으로 정렬합니다."""
  base_df = set_index_from_one(df if df is not None else pd.DataFrame())
  target_date_col = date_col or get_date_column_name(base_df)
  if target_date_col and not base_df.empty:
    base_df = sort_by_latest_date_col(base_df, target_date_col)

  pending_key = f"{editor_key}_pending_top_rows"
  pending_rows = st.session_state.get(pending_key, [])
  if not pending_rows:
    return base_df

  cols = list(base_df.columns)
  normalized_pending = []
  for row in pending_rows:
    normalized_pending.append({c: clean_cell(row.get(c, "")) for c in cols})

  merged = pd.concat(
      [pd.DataFrame(normalized_pending, columns=cols), base_df],
      ignore_index=True,
  ).fillna("")
  return set_index_from_one(merged)


def render_top_insert_and_save_bar(
    df_view: pd.DataFrame,
    editor_key: str,
    menu_type: str,
    sub_context: str = "",
):
  """목록 상단에서 첫 줄에 신규 행을 추가하고, 편집/추가 내용을 DB에 저장한 뒤 날짜순으로 재정렬합니다."""
  pending_key = f"{editor_key}_pending_top_rows"
  st.session_state.setdefault(pending_key, [])

  col_add, col_save, col_clear, col_info = st.columns([1.4, 1.4, 1.2, 3.0])
  with col_add:
    if st.button("⬆️ 첫 줄에 행 추가", key=f"{editor_key}_add_top_btn", use_container_width=True):
      blank_row = {col: "" for col in df_view.columns}
      today_str = datetime.today().strftime("%Y-%m-%d")
      if "작업일" in blank_row:
        blank_row["작업일"] = today_str
      elif "AS입고일" in blank_row:
        blank_row["AS입고일"] = today_str
      elif "설치일자" in blank_row:
        blank_row["설치일자"] = datetime.today().strftime("%Y. %m. %d")
      st.session_state[pending_key].insert(0, blank_row)
      st.rerun()

  with col_save:
    save_clicked = st.button(
        "💾 저장 및 날짜순 정렬",
        key=f"{editor_key}_save_sort_btn",
        use_container_width=True,
    )

  with col_clear:
    if st.session_state[pending_key] and st.button(
        "↩️ 미저장 행 취소",
        key=f"{editor_key}_clear_pending_btn",
        use_container_width=True,
    ):
      st.session_state[pending_key] = []
      st.rerun()

  with col_info:
    if st.session_state[pending_key]:
      st.caption(f"첫 줄 대기 행 {len(st.session_state[pending_key])}건 — 입력 후 '저장 및 날짜순 정렬'을 누르세요.")

  if not save_clicked:
    return

  state = st.session_state.get(editor_key, {})
  edited_rows = state.get("edited_rows", {})
  added_rows = state.get("added_rows", [])

  # 현재 표(대기 행 + 기존 행) 기준으로 최종 행 목록 구성
  working_rows = [
      {col: clean_cell(r.get(col, "")) for col in df_view.columns}
      for _, r in df_view.iterrows()
  ]
  for idx_str, changes in edited_rows.items():
    idx = int(idx_str)
    if 0 <= idx < len(working_rows):
      for col, val in changes.items():
        working_rows[idx][col] = clean_cell(val)
  for add_row in added_rows:
    working_rows.append({col: clean_cell(add_row.get(col, "")) for col in df_view.columns})

  pending_count = len(st.session_state[pending_key])
  candidate_new_rows = working_rows[:pending_count] + added_rows

  saved_count = 0
  conn = sqlite3.connect(DB_NAME)
  cursor = conn.cursor()
  try:
    for row in candidate_new_rows:
      building = clean_cell(row.get("건물명", ""))
      if not building:
        continue

      if menu_type == "as":
        cursor.execute(
            """
            INSERT INTO maintenance_logs (
                work_date, building_name, install_position, monitor_size,
                symptom, action_taken, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                clean_cell(row.get("작업일", "")) or datetime.today().strftime("%Y-%m-%d"),
                building,
                clean_cell(row.get("설치 위치", "")),
                clean_cell(row.get('모니터( " )', "")),
                clean_cell(row.get("증상", "")) or "현장 입력",
                clean_cell(row.get("처리내용", "")) or "현장 입력",
                clean_cell(row.get("비고", "")),
            ),
        )
        saved_count += 1
      elif menu_type == "material":
        cursor.execute(
            """
            INSERT INTO material_status (
                inbound_date, building_name, install_position, material_name,
                old_sn, new_sn, symptom, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                clean_cell(row.get("AS입고일", "")) or datetime.today().strftime("%Y-%m-%d"),
                building,
                clean_cell(row.get("설치 위치", "")),
                clean_cell(row.get(MONITOR_SIZE_COL, "")),
                clean_cell(row.get("교체전 일련번호", "")),
                clean_cell(row.get("교체후 일련번호", "")),
                clean_cell(row.get("증상", "")),
                clean_cell(row.get("비고", "")),
            ),
        )
        saved_count += 1
      elif menu_type == "install":
        cursor.execute(
            """
            INSERT INTO installation_local_additions (
                category, building_name, region_1, region_2, install_count,
                install_date, program, version, ev_android, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sub_context,
                building,
                clean_cell(row.get("지역1", "")),
                clean_cell(row.get("지역2", "")),
                clean_cell(row.get("설치대수", "")) or "1",
                clean_cell(row.get("설치일자", "")),
                clean_cell(row.get("프로그램", "")),
                clean_cell(row.get("version", "")),
                clean_cell(row.get("E/V android", "")),
                clean_cell(row.get("비고", "")),
            ),
        )
        saved_count += 1
    conn.commit()
  finally:
    conn.close()

  st.session_state[pending_key] = []
  st.cache_data.clear()
  if saved_count > 0:
    st.success(f"✅ {saved_count}건 저장 후 날짜순으로 재정렬했습니다.")
  else:
    st.info("저장할 신규 행(건물명 입력)이 없어 기존 목록을 날짜순으로 재정렬했습니다.")
  st.rerun()
