"""가족 프로필 전환 로직 테스트 (Streamlit 없이 fake_streamlit의 session_state로 검증)."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
import fake_streamlit  # noqa: E402

fake_streamlit.install()
import family_profiles as FP  # noqa: E402
import utils as U  # noqa: E402


class FamilySwitchTests(unittest.TestCase):
    def setUp(self):
        U.ss.clear()  # utils가 쓰는 세션 객체를 그대로 비운다(다른 테스트 모듈과 객체가 달라도 안전)
        U.init_state()
        FP.init()

    def test_starts_empty_and_profile1_is_active(self):
        self.assertEqual(U.ss.meds, [])
        self.assertEqual(U.ss.allergies, [])
        self.assertEqual(U.ss.active_profile, "1")
        self.assertEqual(FP.label(), "아빠")

    def test_switch_isolates_meds_and_keeps_them_on_return(self):
        U.add_med(U.get_entry("타이레놀정500mg"), ["08:00", "20:00"], 20)
        FP.switch("2")                                   # 엄마로 전환
        self.assertEqual(U.ss.meds, [])                  # 엄마 데이터는 비어 있음
        self.assertEqual(FP.view("2")["n_meds"], 0)
        U.add_med(U.get_entry("지르텍정10mg"), ["20:00"], 10)
        self.assertEqual(FP.view("2")["n_meds"], 1)
        FP.switch("1")                                   # 아빠로 복귀: 기존 약 그대로
        self.assertEqual([m["name"] for m in U.ss.meds], ["타이레놀정500mg"])
        self.assertEqual(FP.view("1")["total"], 2)

    def test_dose_log_is_per_profile(self):
        U.add_med(U.get_entry("타이레놀정500mg"), ["08:00"], 20)
        mid = U.ss.meds[-1]["id"]
        U.set_slot(mid, "08:00", True, quiet=True)          # 아빠: 아침 복용 체크
        self.assertEqual(FP.view("1")["done"], 1)
        FP.switch("2")                                      # 엄마로 보면 체크가 없어야 함
        self.assertEqual(FP.view("2")["done"], 0)
        FP.switch("1")
        self.assertEqual(FP.view("1")["done"], 1)           # 아빠로 돌아오면 체크 유지

    def test_ids_unique_across_profiles(self):
        U.add_med(U.get_entry("타이레놀정500mg"), ["08:00"], 20)
        FP.switch("3")
        U.add_med(U.get_entry("지르텍정10mg"), ["20:00"], 10)
        # 활성 프로필의 저장본은 live 리스트와 같은 객체라 제외하고, 나머지 저장본 + live 를 합쳐 본다
        ids = [m["id"] for m in U.ss.meds] + [m["id"] for pid, p in U.ss.family_profiles.items()
                                               if pid != U.ss.active_profile for m in p["meds"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_group_summary_sums_children(self):
        FP.switch("3")
        U.add_med(U.get_entry("지르텍정10mg"), ["20:00"], 10)
        FP.switch("4")
        U.add_med(U.get_entry("타이레놀정500mg"), ["08:00", "20:00"], 20)
        g = FP.group_view("4")
        self.assertEqual(g["label"], "자녀 그룹")
        self.assertEqual(g["total"], 3)
        self.assertIsNone(FP.group_view("1"))

    def test_reset_and_sample(self):
        FP.fill_sample("2")
        self.assertEqual(FP.view("2")["n_meds"], 3)
        self.assertEqual(len(U.ss.allergies), 1)
        FP.reset("2")
        self.assertEqual(FP.view("2")["n_meds"], 0)
        self.assertEqual(U.ss.active_profile, "2")

    def test_switch_to_same_or_invalid_is_noop(self):
        FP.switch("1")
        FP.switch("9")
        self.assertEqual(U.ss.active_profile, "1")


if __name__ == "__main__":
    unittest.main()
