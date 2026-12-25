"""Small hand-made flow tables where the right answer is known in advance."""
import copy

import pandas as pd
import pytest

from src.binning import make_bins
from src.loader import add_label_columns, load_config

CFG = load_config()


def flows(rows):
    """rows: (time 'HH:MM:SS', src, dst, port, label, duration)."""
    df = pd.DataFrame(rows, columns=["t", "Src IP", "Dst IP", "Dst Port", "Label", "Flow Duration"])
    df["Timestamp"] = pd.to_datetime("2017-07-05 " + df.pop("t"))
    df["Total Fwd Packet"] = 2
    df["Total Bwd packets"] = 1
    df["Total Length of Fwd Packet"] = 100
    df["Total Length of Bwd Packet"] = 50
    df["SYN Flag Count"] = 1
    df["RST Flag Count"] = 0
    return add_label_columns(df, CFG)


SAMPLE = flows([
    ("09:00:01", "a", "x", 80, "BENIGN", 10),
    ("09:00:09", "b", "x", 443, "BENIGN", 30),
    # 09:00:10 - 09:00:19 has no flows -> empty bin
    ("09:00:25", "c", "y", 80, "DoS Hulk", 0),
    ("09:00:26", "c", "y", 80, "DoS Hulk - Attempted", 0),
])


def test_counts_and_unique_values():
    b = make_bins(SAMPLE, CFG, "10s")
    first = b.loc[pd.Timestamp("2017-07-05 09:00:00")]
    assert first["flows"] == 2
    assert first["fwd_pkts"] == 4 and first["fwd_bytes"] == 200
    assert first["mean_dur_us"] == 20
    assert first["uniq_src_ip"] == 2 and first["uniq_dst_ip"] == 1 and first["uniq_dst_port"] == 2
    assert first["label"] == 0


def test_empty_bin_is_zero_filled_and_marked():
    b = make_bins(SAMPLE, CFG, "10s")
    assert list(b.index.strftime("%H:%M:%S")) == ["09:00:00", "09:00:10", "09:00:20"]
    empty = b.loc[pd.Timestamp("2017-07-05 09:00:10")]
    assert empty["is_empty"] == 1 and empty["flows"] == 0 and empty["label"] == 0
    assert b["is_empty"].sum() == 1


def test_attempted_counts_as_attack_by_default():
    b = make_bins(SAMPLE, CFG, "10s")
    last = b.loc[pd.Timestamp("2017-07-05 09:00:20")]
    assert last["attack_flows"] == 2 and last["attempted_flows"] == 1
    assert last["label"] == 1
    assert last["attack_labels"] == "DoS Hulk"


def test_attempted_policy_switch():
    cfg = copy.deepcopy(CFG)
    cfg["labels"]["attempted_as_attack"] = False
    b = make_bins(add_label_columns(SAMPLE.copy(), cfg), cfg, "10s")
    assert b.loc[pd.Timestamp("2017-07-05 09:00:20"), "attack_flows"] == 1


def test_only_attempted_bin_is_negative_when_switch_is_off():
    cfg = copy.deepcopy(CFG)
    cfg["labels"]["attempted_as_attack"] = False
    df = add_label_columns(flows([("09:00:01", "a", "x", 80, "DoS Hulk - Attempted", 0)]), cfg)
    assert make_bins(df, cfg, "10s")["label"].sum() == 0


def test_no_flow_is_lost():
    for size in ["10s", "60s"]:
        b = make_bins(SAMPLE, CFG, size)
        assert b["flows"].sum() == len(SAMPLE)
        assert b["attack_flows"].sum() == SAMPLE["is_attack"].sum()


def test_flow_on_bin_edge_goes_to_the_bin_it_starts_in():
    b = make_bins(flows([("09:00:00", "a", "x", 80, "BENIGN", 1),
                         ("09:00:10", "a", "x", 80, "BENIGN", 1)]), CFG, "10s")
    assert list(b["flows"]) == [1, 1]


def test_service_port_counts():
    cfg = copy.deepcopy(CFG)
    cfg["features"]["service_ports"] = [80]
    b = make_bins(SAMPLE, cfg, "10s")
    assert list(b["port_80"]) == [1, 0, 2]


def test_unknown_feature_name_is_rejected():
    from src.binning import feature_names
    cfg = copy.deepcopy(CFG)
    cfg["features"]["per_bin"] = ["flows", "typo"]
    with pytest.raises(ValueError):
        feature_names(cfg)


def test_median_duration_is_robust_to_one_long_flow():
    b = make_bins(flows([("09:00:01", "a", "x", 80, "BENIGN", 1), ("09:00:02", "a", "x", 80, "BENIGN", 2),
                         ("09:00:03", "a", "x", 80, "BENIGN", 300)]), CFG, "10s")
    row = b.iloc[0]
    assert row["median_dur_us"] == 2 and row["mean_dur_us"] == 101
