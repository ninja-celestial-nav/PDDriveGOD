import numpy as np

from app import biomech, shots
from app.pose import clean_keypoints
from app.synthetic import forehand, multi_shot


def test_joint_angle():
    a, b, c = np.array([1.0, 0]), np.array([0.0, 0]), np.array([0.0, 1])
    assert abs(biomech.joint_angle(a, b, c) - 90) < 1e-6


def test_window_half_scales_with_fps():
    assert biomech.window_half(30) == 15
    assert biomech.window_half(120) == 60


def test_peak_time_subframe():
    x = np.array([0, 1, 4, 3, 0], float)
    assert 1.9 < biomech.peak_time(x) < 2.4


def test_clean_keypoints_filters_low_confidence():
    kps = forehand()
    kps[10:13, 10, 2] = 0.1
    out, valid = clean_keypoints(kps, 30.0)
    assert not valid[11, 10]
    assert not np.isnan(out[11, 10]).any()


def test_auto_contact_near_truth():
    kps, _ = clean_keypoints(forehand(contact=30), 30.0)
    c = shots.detect_shot_candidates(kps, 30.0, "right")
    assert len(c) == 1 and abs(c[0] - 30) <= 3


def test_multi_shot_segmentation():
    raw, _ = multi_shot(300, 30.0)
    kps, _ = clean_keypoints(raw, 30.0)
    c = shots.detect_shot_candidates(kps, 30.0, "right")
    assert len(c) == 5
    assert all(abs(x - (30 + 60 * i)) <= 3 for i, x in enumerate(c))


def test_high_fps_same_scores():
    """原始 120fps 與 30fps 同一動作，分數應接近（時間窗以秒換算）。"""
    k30, v30 = clean_keypoints(forehand(n=61, contact=30, fps=30.0), 30.0)
    k120, v120 = clean_keypoints(forehand(n=241, contact=120, fps=120.0), 120.0)
    r30 = biomech.analyze(k30, 30.0, "right", "side", 30, valid=v30)
    r120 = biomech.analyze(k120, 120.0, "right", "side", 120, valid=v120)
    assert abs(r30["total_score"] - r120["total_score"]) <= 8


def test_good_swing_scores_higher_than_bad():
    good, vg = clean_keypoints(forehand(good=True), 30.0)
    bad, vb = clean_keypoints(forehand(good=False), 30.0)
    rg = biomech.analyze(good, 30.0, "right", "side", 30, valid=vg)
    rb = biomech.analyze(bad, 30.0, "right", "side", 30, valid=vb)
    assert rg["total_score"] > rb["total_score"] + 20
    assert len(rg["metrics"]) == 5
    for m in rg["metrics"]:
        assert 0 <= m["score"] <= 100 and m["feedback"]
        assert m["confidence"]["level"] == "high"
    bm = {m["key"]: m for m in rb["metrics"]}
    assert any("站得太直" in s for s in bm["lower_body"]["feedback"])
    assert bm["low_to_high"]["score"] < 70
    assert bm["kinetic_chain"]["values"]["lag_ms"] < 0  # 壞動作：肩先轉
    gm = {m["key"]: m for m in rg["metrics"]}
    assert gm["kinetic_chain"]["values"]["lag_ms"] > 0
    assert len(rg["series"]) > 30


def test_knee_angle_measured_from_synthetic():
    kps, _ = clean_keypoints(forehand(good=True), 30.0)
    r = biomech.analyze(kps, 30.0, "right", "side", 30)
    lb = next(m for m in r["metrics"] if m["key"] == "lower_body")
    assert abs(lb["values"]["min_knee_angle"] - 135) < 5
    assert lb["score"] >= 90


def test_missing_keypoints_reported_and_low_confidence():
    kps = forehand()
    kps[:, 13:17, 2] = 0.0
    kps[20:40, 10, 2] = 0.2  # 手腕多數為補值
    clean, valid = clean_keypoints(kps, 30.0)
    r = biomech.analyze(clean, 30.0, "right", "side", 30, valid=valid)
    m = {x["key"]: x for x in r["metrics"]}
    assert m["lower_body"]["score"] is None
    assert m["low_to_high"]["confidence"]["level"] == "low"
    assert r["total_score"] > 0


def test_aggregate_consistency():
    good, _ = clean_keypoints(forehand(good=True), 30.0)
    bad, _ = clean_keypoints(forehand(good=False), 30.0)
    rs = [biomech.analyze(good, 30.0, "right", "side", 30), biomech.analyze(bad, 30.0, "right", "side", 30)]
    agg = biomech.aggregate(rs)
    assert agg["consistency"] is not None and agg["consistency"] < 60
    assert agg["metrics"][0]["per_shot"] and "共 2 次擊球" in agg["summary"]


def test_ball_contact_detection():
    """球慢速下落 → 第 20 幀被擊出（連續高速同方向）。"""
    L = 150.0
    track = {}
    for i in range(10, 21):
        track[i] = np.array([700 + 2 * i, 400 + 3 * i], float)
    for i in range(21, 26):
        track[i] = track[20] + np.array([200.0, -50.0]) * (i - 20)
    track[17] = np.array([300.0, 600.0])  # 誤偵測
    wrist = np.full((40, 2), np.nan)
    wrist[:, 0], wrist[:, 1] = 720, 460
    t = shots._ball_contact(shots._drop_outliers(track), wrist, {}, L, 30.0, 19)
    assert t == 20


def test_paddle_estimate_extends_forearm():
    s = biomech.side_indices("right")
    th = {"paddle_reach_forearm": 1.0, "min_forearm": 0.25}
    k = np.full((17, 2), np.nan)
    k[s["el"]] = [100.0, 200.0]
    k[s["wr"]] = [140.0, 200.0]
    p, why = biomech.estimate_paddle(k, s, 100.0, None, th)
    assert why == "" and np.allclose(p, [180.0, 200.0])
    # 前臂朝鏡頭（投影太短）→ 退回手腕
    k[s["wr"]] = [110.0, 200.0]
    p, why = biomech.estimate_paddle(k, s, 100.0, None, th)
    assert p is None and "前臂" in why
    # 關鍵點為補值 → 退回手腕
    k[s["wr"]] = [140.0, 200.0]
    valid = np.ones(17, bool)
    valid[s["wr"]] = False
    assert biomech.estimate_paddle(k, s, 100.0, valid, th)[0] is None


def test_contact_point_uses_paddle_and_keeps_wrist_reference():
    kps, valid = clean_keypoints(forehand(contact=30), 30.0)
    r = biomech.analyze(kps, 30.0, "right", "side", 30, valid=valid, with_series=False)
    m = next(x for x in r["metrics"] if x["key"] == "contact_point")
    v = m["values"]
    assert v["basis"] == "paddle" and v["paddle_point"] is not None
    assert v["ahead_of_torso"] > v["wrist_ahead_of_torso"]
    assert "推估拍面" in m["measured"]
