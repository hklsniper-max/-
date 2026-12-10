"""가족 프로필 (v6.0.7) — 1 아빠 · 2 엄마 · 3 자녀1 · 4 자녀2

[설계]
- 활성 프로필의 데이터는 기존 세션 키(ss.meds, ss.allergies, ss.dose_log, ss.points, ss.alg_next_id)에 그대로 둔다.
  그래서 engine·utils·화면 코드는 바꾸지 않고, '지금 선택된 가족 구성원의 데이터'를 그대로 사용한다.
- 프로필을 바꿀 때만 현재 키 값을 ss.family_profiles[현재]에 저장(stash)하고, 목표 프로필 값을 기존 키로 옮긴다.
- 저장 구조(ss.family_profiles):
    {"1": {"name": "아빠", "role": "보호자", "shared_group": None,
           "watch_connected": False, "meds": [...], "allergies": [...],
           "alg_next_id": 1, "dose_log": {...}, "points": 0}, "2": ..., "3": ..., "4": ...}
  shared_group이 같은 프로필(예: "children")은 상태 카드에서 그룹 합계로 함께 보여 준다. 데이터는 각자 분리된다.
- 세션 안에서만 유지된다(기존 앱과 같은 저장 범위).
"""
import streamlit as st

import dose_log as DL
from utils import add_med, day_now, get_entry, sync_done_from_log, ss

FAMILY_IDS = ["1", "2", "3", "4"]
LIVE_KEYS = ("meds", "allergies", "alg_next_id", "dose_log", "points")  # 활성 프로필과 주고받는 기존 세션 키
DEFAULT_PROFILES = {"1": ("아빠", "보호자", None), "2": ("엄마", "보호자", None),
                    "3": ("자녀1", "자녀", "children"), "4": ("자녀2", "자녀", "children")}
GROUP_LABEL = {"children": "자녀 그룹"}
GROUP_CHOICES = ["없음", "children"]
SAMPLE_MEDS = [("타이레놀정500mg", ["08:00", "20:00"], 20, 3), ("지르텍정10mg", ["20:00"], 10, 6),
               ("훼마틴에이연질캡슐", ["08:00"], 30, 8)]


def _blank(name, role, group):
    return {"name": name, "role": role, "shared_group": group, "watch_connected": False,
            "meds": [], "allergies": [], "alg_next_id": 1, "dose_log": {}, "points": 0}


def init():
    """utils.init_state() 다음에 한 번 호출. 1번 프로필은 지금의 기존 세션 데이터를 물려받는다."""
    if "family_profiles" not in ss:
        ss.family_profiles = {pid: _blank(*v) for pid, v in DEFAULT_PROFILES.items()}
        ss.family_profiles["1"].update({k: ss[k] for k in LIVE_KEYS})
    ss.setdefault("active_profile", "1")
    ss.setdefault("fam_ver", 0)


def label():
    """화면 부제에 붙이는 현재 프로필 이름 (예: '아빠')."""
    return ss.family_profiles[ss.active_profile]["name"]


def view(pid):
    """프로필 하나의 요약. 활성 프로필은 기존 세션 키를, 나머지는 저장본을 읽는다."""
    p = ss.family_profiles[pid]
    live = pid == ss.active_profile
    meds = ss.meds if live else p["meds"]
    log = ss.dose_log if live else p["dose_log"]
    day = day_now()
    total = sum(len(m["times"]) for m in meds)
    done = sum(DL.is_taken(log, day, m["id"], t) for m in meds for t in m["times"])
    return {"pid": pid, "name": p["name"], "role": p["role"], "watch": p["watch_connected"], "done": done, "total": total,
            "n_meds": len(meds), "points": ss.points if live else p["points"],
            "allergies": ss.allergies if live else p["allergies"]}


def group_view(pid):
    """같은 shared_group 구성원의 합계. 그룹이 없으면 None."""
    g = ss.family_profiles[pid]["shared_group"]
    if not g:
        return None
    members = [view(x) for x in FAMILY_IDS if ss.family_profiles[x]["shared_group"] == g]
    return {"label": GROUP_LABEL.get(g, g), "done": sum(v["done"] for v in members),
            "total": sum(v["total"] for v in members), "n": len(members)}


def switch(pid):
    """프로필 전환: 현재 값을 저장하고 목표 프로필 값을 기존 키로 옮긴 뒤, 화면 위젯·확인 상자 상태를 맞춘다."""
    if not pid or pid not in FAMILY_IDS or pid == ss.active_profile:
        return
    cur = ss.family_profiles[ss.active_profile]               # 1) 현재 활성 값을 저장(stash)
    for k in LIVE_KEYS:
        cur[k] = ss[k]
    tgt = ss.family_profiles[pid]                             # 2) 목표 프로필 값을 기존 키로 복사
    for k in LIVE_KEYS:
        ss[k] = tgt[k]
    ss.active_profile = pid
    ss.fam_switch = pid                                       # 스위처 위젯 값도 같이 맞춘다
    ss.slot_confirm, ss.group_confirm, ss.toasted = None, None, []   # 3) 프로필별 임시 상태 초기화
    ss.form_ver += 1
    ss.alg_ver += 1
    sync_done_from_log()                                      # 4) 오늘 체크 상태를 새 프로필 기준으로 다시 계산


def switcher():
    """[상태 카드 헤더 우측] 1·2·3·4 번호형 세그먼트. 선택은 'fam_switch' 위젯 값이고, 바뀌면 switch()가 데이터를 옮긴다."""
    with st.container(key="famsw"):
        st.segmented_control("가족 프로필", FAMILY_IDS, key="fam_switch", default=ss.active_profile,
                             label_visibility="collapsed", on_change=lambda: switch(ss.get("fam_switch")))


def reset(pid):
    """프로필 비우기(빈 상태). 활성 프로필이면 기존 키를, 아니면 저장본을 비운다."""
    if pid == ss.active_profile:
        ss.meds, ss.allergies, ss.alg_next_id, ss.dose_log, ss.points = [], [], 1, {}, 0
    else:
        ss.family_profiles[pid].update(meds=[], allergies=[], alg_next_id=1, dose_log={}, points=0)
    ss.fam_ver += 1


def fill_sample(pid):
    """데모 데이터 채우기: 해당 프로필로 바꾼 뒤 샘플 약·알레르기를 넣는다(기존 샘플과 같은 값)."""
    switch(pid)
    for name, times, total, taken in SAMPLE_MEDS:
        add_med(get_entry(name), times, total, "샘플")
        ss.meds[-1]["taken"] = taken
    ss.allergies.append({"id": ss.alg_next_id, "name": "페니실린계 항생제", "kind": "약물", "reaction": "두드러기",
                         "severity": "보통", "memo": "샘플"})
    ss.alg_next_id += 1
    ss.fam_ver += 1


def render_manage():
    """[내 정보] 가족 프로필 관리: 이름·역할·공유 그룹·워치 연결·샘플 채우기·비우기."""
    with st.expander("가족 프로필 관리 · 이름·역할·그룹·초기화", icon=":material/family_restroom:"):
        for pid in FAMILY_IDS:
            p = ss.family_profiles[pid]
            v = ss.fam_ver  # 초기화 뒤 위젯을 새로 그리기 위한 버전
            st.markdown(f"**{pid}번** · {p['name']}" + (" · 현재 보는 중" if pid == ss.active_profile else ""))
            c1, c2 = st.columns(2)
            p["name"] = c1.text_input("이름", value=p["name"], key=f"fam_name_{pid}_{v}")
            p["role"] = c2.text_input("역할", value=p["role"], key=f"fam_role_{pid}_{v}")
            cur_g = p["shared_group"] or "없음"
            g = st.selectbox("공유 그룹", GROUP_CHOICES, index=GROUP_CHOICES.index(cur_g), key=f"fam_grp_{pid}_{v}")
            p["shared_group"] = None if g == "없음" else g  # 워치 연결은 내 정보 › 스마트워치에서
            c5, c6 = st.columns(2)
            c5.button("샘플 채우기", key=f"fam_sample_{pid}", on_click=fill_sample, args=(pid,), use_container_width=True)
            c6.button("비우기(빈 상태)", key=f"fam_reset_{pid}", on_click=reset, args=(pid,), use_container_width=True)
        st.caption("3·4번은 공유 그룹 'children'으로 묶여 있어 상태 카드에서 그룹 합계를 함께 보여요. 데이터는 프로필마다 따로 저장돼요.")
