"""
Reference attack episodes (Objective 4, used for episode-level evaluation).

Proposal rule: attack flows are grouped by start timestamp; a gap of more than episode_gap_seconds (20 s) between
consecutive attack flows of the same attack family starts a new episode. Episodes are then mapped to bins.
For the primary episode-level evaluation, episodes that overlap in time (different families at once) are combined.

family_episodes   -> one row per episode of one attack family
combine_overlapping -> one row per combined episode (families joined with "|")
"""
import pandas as pd


def family_episodes(flows, cfg):
    """Episodes per attack family (base_label) for one day's sorted flow table."""
    gap = pd.Timedelta(seconds=cfg["evaluation"]["episode_gap_seconds"])
    att = flows[flows["is_attack"] == 1]
    rows = []
    for family, f in att.groupby("base_label", sort=True):
        t = f["Timestamp"].sort_values()
        episode_id = (t.diff() > gap).cumsum()
        for _, e in f.loc[t.index].groupby(episode_id.values):
            rows.append({
                "family": family,
                "start": e["Timestamp"].min(),
                "end": e["Timestamp"].max(),
                "flows": len(e),
                "attempted_flows": int(e["is_attempted"].sum()),
            })
    out = pd.DataFrame(rows, columns=["family", "start", "end", "flows", "attempted_flows"])
    return out.sort_values(["start", "family"]).reset_index(drop=True)


def combine_overlapping(episodes):
    """Merge episodes whose [start, end] intervals overlap or touch (any family)."""
    if episodes.empty:
        return episodes.assign(families=pd.Series(dtype=str), n_family_episodes=pd.Series(dtype=int))
    e = episodes.sort_values("start").reset_index(drop=True)
    group = (e["start"] > e["end"].cummax().shift()).cumsum()
    out = e.groupby(group).agg(
        start=("start", "min"), end=("end", "max"), flows=("flows", "sum"),
        attempted_flows=("attempted_flows", "sum"),
        families=("family", lambda s: "|".join(sorted(s.unique()))),
        n_family_episodes=("family", "size"),
    )
    return out.reset_index(drop=True)


def add_bins(episodes, bin_size):
    """First and last bin (bin start times) of each episode, and the number of bins it spans."""
    e = episodes.copy()
    e["first_bin"] = e["start"].dt.floor(bin_size)
    e["last_bin"] = e["end"].dt.floor(bin_size)
    e["n_bins"] = ((e["last_bin"] - e["first_bin"]) / pd.Timedelta(bin_size)).astype(int) + 1
    e["duration_s"] = (e["end"] - e["start"]).dt.total_seconds()
    return e
