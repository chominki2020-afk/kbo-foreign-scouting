"""Streamlit 대시보드(app.py) 렌더링 및 필터 상호작용 스모크 테스트"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from streamlit.testing.v1 import AppTest


def main():
    at = AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=90)
    at.run()
    assert not at.exception, f"Initial render exceptions: {[e.value for e in at.exception]}"
    assert len(at.tabs) == 4, f"Expected 4 tabs, got {len(at.tabs)}"
    assert len(at.dataframe) >= 3, f"Expected dataframes across tabs, got {len(at.dataframe)}"
    # 투수·타자 지표별 상위 % 카드 렌더링 확인
    assert any("전체 투수 후보" in m.value and "지표별 상위 %" in m.value for m in at.markdown), "Missing pitcher percentile card"
    assert any("전체 타자 후보" in m.value and "지표별 상위 %" in m.value for m in at.markdown), "Missing batter percentile card"
    # 투수·타자 검색 하이라이트(차트·순위표·상세 리포트 자동 선택) 동작 확인
    at.text_input(key="p_search").set_value("Richardson, Velasquez").run()
    assert not at.exception, f"Pitcher search highlight exceptions: {[e.value for e in at.exception]}"
    assert any("Lyon Richardson" in s.value for s in at.success), "Expected Richardson highlight banner"
    assert at.selectbox(key="p_sel").value in ("Lyon Richardson", "Vince Velasquez")
    at.text_input(key="p_search").set_value("elvin rodriguez").run()
    assert not at.exception, f"Accent-insensitive pitcher search exceptions: {[e.value for e in at.exception]}"
    assert any("Elvin Rodríguez" in s.value for s in at.success), "Expected accent-insensitive Rodriguez match"
    at.text_input(key="p_search").set_value("").run()
    at.text_input(key="b_search").set_value("Severino").run()
    assert not at.exception, f"Batter search highlight exceptions: {[e.value for e in at.exception]}"
    assert any("Yunior Severino" in s.value for s in at.success), "Expected Severino highlight banner"
    assert at.selectbox(key="b_sel").value == "Yunior Severino"
    at.text_input(key="b_search").set_value("").run()
    # 투수 로스터·구종·나이 필터 조정 후 재실행 확인
    at.multiselect(key="p_tier").select("MLB 40인 로스터").run()
    assert not at.exception, f"After pitcher tier toggle exceptions: {[e.value for e in at.exception]}"
    at.slider(key="p_velo").set_value(147.0).run()
    assert not at.exception, f"After pitcher velo filter exceptions: {[e.value for e in at.exception]}"
    at.slider(key="p_age").set_value(29).run()
    assert not at.exception, f"After pitcher filter exceptions: {[e.value for e in at.exception]}"
    # 타자 필터 조정 후 재실행 확인
    at.slider(key="b_k").set_value(21.0).run()
    assert not at.exception, f"After batter filter exceptions: {[e.value for e in at.exception]}"
    # 신규 투수 체력(IP/GS) · RPM · 90% 구간 확률/이탈 신호 및 타자 수비 포지션 · 타구속도 · 90% 신호 필터 확인
    at.slider(key="p_ipgs").set_value(4.5).run()
    assert not at.exception, f"After pitcher IP/GS filter exceptions: {[e.value for e in at.exception]}"
    at.slider(key="p_prob").set_value(70).run()
    assert not at.exception, f"After pitcher prob filter exceptions: {[e.value for e in at.exception]}"
    at.multiselect(key="p_pi90").set_value(["✅ 구간 안정", "⬆️ 상방 잠재(하이IVB)"]).run()
    assert not at.exception, f"After pitcher pi90 filter exceptions: {[e.value for e in at.exception]}"
    at.multiselect(key="b_pos").set_value(["코너 외야 (LF/RF)", "중견수 (CF)"]).run()
    assert not at.exception, f"After batter position filter exceptions: {[e.value for e in at.exception]}"
    at.slider(key="b_ev").set_value(140.0).run()
    assert not at.exception, f"After batter EV filter exceptions: {[e.value for e in at.exception]}"
    at.multiselect(key="b_pi90").set_value(["✅ 구간 안정", "⬆️ 상방 잠재(강타·상승세)"]).run()
    assert not at.exception, f"After batter pi90 filter exceptions: {[e.value for e in at.exception]}"
    # 불펜 전환(25년 0선발) 전용 필터에서도 NaN 크래시 없이 렌더링되는지 확인
    at.multiselect(key="p_stam").set_value(["불펜 전환 (25년 0선발 · 과거 선발)"]).run()
    assert not at.exception, f"Bullpen-convert only filter exceptions: {[e.value for e in at.exception]}"
    # 빈 결과 필터(0명) 안전 처리 확인
    at.slider(key="p_k").set_value(28.0)
    at.slider(key="p_bb").set_value(6.0)
    at.run()
    assert not at.exception, f"Empty pitcher filter exceptions: {[e.value for e in at.exception]}"
    assert any("조건을 만족하는 투수 후보가 없습니다" in i.value for i in at.info), "Expected empty-state info banner"
    # Tab 4: 2026 블라인드 검증 / 2019~2025 역대·현역 대조 / 모델 비교 전환 확인
    at.checkbox(key="v26_small").set_value(True).run()
    assert not at.exception, f"2026 small-sample toggle exceptions: {[e.value for e in at.exception]}"
    at.segmented_control(key="val_view").set_value("🔄 2027 재계약 진단 & 심화 검증").run()
    assert not at.exception, f"2027 resign & deep-dive exceptions: {[e.value for e in at.exception]}"
    at.segmented_control(key="val_view").set_value("🔎 2019~2025 역대·현역 대조").run()
    assert not at.exception, f"Historical pitcher OOF exceptions: {[e.value for e in at.exception]}"
    at.text_input(key="hist_q").set_value("치리노스").run()
    assert not at.exception, f"Historical pitcher search exceptions: {[e.value for e in at.exception]}"
    at.radio(key="hist_role").set_value("타자 (PA ≥ 100)").run()
    assert not at.exception, f"Historical batter OOF exceptions: {[e.value for e in at.exception]}"
    at.text_input(key="hist_q").set_value("케이브").run()
    assert not at.exception, f"Historical batter search exceptions: {[e.value for e in at.exception]}"
    at.segmented_control(key="val_view").set_value("📐 모델 비교 & 기각 가설").run()
    assert not at.exception, f"Model comparison tab exceptions: {[e.value for e in at.exception]}"
    print("APP_TEST_OK", "tabs=", len(at.tabs), "dfs=", len(at.dataframe))


if __name__ == "__main__":
    main()
