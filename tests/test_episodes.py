"""Reference-episode rules on small hand-made flow tables."""
import pandas as pd

from src.episodes import family_episodes, combine_overlapping, add_bins
from src.loader import add_label_columns, load_config

CFG = load_config()   # episode_gap_seconds = 20


def flows(rows):
    df = pd.DataFrame(rows, columns=["t", "Label"])
    df["Timestamp"] = pd.to_datetime("2017-07-05 " + df.pop("t"))
    return add_label_columns(df.sort_values("Timestamp").reset_index(drop=True), CFG)


def test_gap_of_20s_stays_together_21s_splits():
    f = flows([("09:00:00", "DoS Hulk"), ("09:00:20", "DoS Hulk"),   # gap 20 s -> same episode
               ("09:00:41", "DoS Hulk")])                            # gap 21 s -> new episode
    e = family_episodes(f, CFG)
    assert list(e["flows"]) == [2, 1]


def test_benign_flows_do_not_break_or_join_episodes():
    f = flows([("09:00:00", "DoS Hulk"), ("09:00:10", "BENIGN"), ("09:00:15", "DoS Hulk")])
    e = family_episodes(f, CFG)
    assert len(e) == 1 and e.loc[0, "flows"] == 2


def test_attempted_flows_join_their_family():
    f = flows([("09:00:00", "DoS Hulk"), ("09:00:05", "DoS Hulk - Attempted")])
    e = family_episodes(f, CFG)
    assert len(e) == 1 and e.loc[0, "attempted_flows"] == 1


def test_families_are_separate_then_combined_when_overlapping():
    f = flows([("09:00:00", "A"), ("09:00:30", "A"),     # A: 09:00:00-09:00:00 and 09:00:30-09:00:30
               ("09:00:25", "B"), ("09:00:35", "B"),     # B: 09:00:25-09:00:35 overlaps A's second episode
               ("09:05:00", "B")])
    e = family_episodes(f, CFG)
    assert len(e) == 4
    c = combine_overlapping(e)
    assert len(c) == 3
    assert c.loc[1, "families"] == "A|B" and c.loc[1, "flows"] == 3


def test_bins_of_an_episode():
    f = flows([("09:00:05", "A"), ("09:00:23", "A")])
    e = add_bins(family_episodes(f, CFG), "10s")
    assert e.loc[0, "first_bin"] == pd.Timestamp("2017-07-05 09:00:00")
    assert e.loc[0, "n_bins"] == 3
