"""
Build reference attack episodes for Tuesday-Friday and audit their sizes (D3).

Run from the project folder:
    python scripts/make_episodes.py

Writes (git-ignored, regenerated):
    results/episodes_family.csv     one row per episode of one attack family (gap rule, 20 s)
    results/episodes_combined.csv   overlapping episodes combined (primary episode-level evaluation)
    results/episodes_audit.md       counts per family, size distribution, small episodes, CIC-window check

This uses labels and timestamps only (no detector output), as the proposal requires for fixing D3.
"""
import sys
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.loader import load_config, load_day  # noqa: E402
from src.episodes import family_episodes, combine_overlapping, add_bins  # noqa: E402

SIZE_GROUPS = [(1, 1, "1"), (2, 4, "2-4"), (5, 9, "5-9"), (10, 99, "10-99"), (100, 10**9, ">=100")]


def size_group(n):
    return next(name for lo, hi, name in SIZE_GROUPS if lo <= n <= hi)


def md(df):
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(f"{v:,}" if isinstance(v, int) else str(v) for v in r) + " |"
              for r in df.itertuples(index=False)]
    return "\n".join(lines)


def main():
    cfg = load_config()
    size = cfg["binning"]["bin_size"]
    res = ROOT / cfg["data"]["results_dir"]
    with open(ROOT / "configs" / "attack_schedule.yaml", encoding="utf-8") as f:
        schedule = {(a["day"], a["label"]): a for a in yaml.safe_load(f)["attacks"]}

    fam, comb = [], []
    for day in cfg["data"]["days"]:
        flows, _ = load_day(day, cfg)
        e = family_episodes(flows, cfg)
        if e.empty:
            print(f"{day}: no attack flows")
            continue
        c = add_bins(combine_overlapping(e), size)
        e = add_bins(e, size)
        e.insert(0, "day", day)
        c.insert(0, "day", day)
        # inside the documented CIC window? (whole episode)
        def in_cic(r):
            a = schedule[(day, r["family"])]
            date = r["start"].normalize()
            lo, hi = (date + pd.Timedelta(a["cic"][0] + ":00"), date + pd.Timedelta(a["cic"][1] + ":59"))
            return bool(r["start"] >= lo and r["end"] <= hi)
        e["inside_cic_window"] = e.apply(in_cic, axis=1)
        e["size_group"] = e["flows"].map(size_group)
        fam.append(e)
        comb.append(c)
        print(f"{day}: {len(e)} family episodes, {len(c)} combined")

    fam = pd.concat(fam, ignore_index=True)
    comb = pd.concat(comb, ignore_index=True)
    min_flows = cfg["evaluation"]["min_flows_per_episode"]
    comb["primary"] = comb["flows"] >= min_flows   # D3: small episodes are reported separately
    fam.to_csv(res / "episodes_family.csv", index=False)
    comb.to_csv(res / "episodes_combined.csv", index=False)

    # ---------------- audit ----------------
    per_family = (fam.groupby(["day", "family"], sort=False)
                  .agg(episodes=("flows", "size"), flows=("flows", "sum"),
                       largest=("flows", "max"), outside_cic=("inside_cic_window", lambda s: int((~s).sum())))
                  .reset_index())
    sizes = (pd.crosstab([fam["day"], fam["family"]], fam["size_group"])
             .reindex(columns=[g[2] for g in SIZE_GROUPS], fill_value=0).reset_index())
    sizes.columns.name = None
    small = fam[fam["flows"] < 10][["day", "family", "start", "end", "flows", "attempted_flows", "inside_cic_window"]]
    small = small.assign(start=small["start"].dt.strftime("%H:%M:%S"), end=small["end"].dt.strftime("%H:%M:%S"))
    comb_view = comb.assign(start=comb["start"].dt.strftime("%H:%M:%S"), end=comb["end"].dt.strftime("%H:%M:%S"),
                            duration_min=(comb["duration_s"] / 60).round(1))[
        ["day", "families", "start", "end", "duration_min", "flows", "n_bins", "primary"]]
    per_day = (comb.groupby("day", sort=False)
               .agg(combined=("flows", "size"), primary=("primary", "sum"),
                    small=("primary", lambda s: int((~s).sum())))
               .astype(int).reset_index())

    out = ["# Reference episodes — audit (D3)\n",
           f"Rule: attack flows of one family, sorted by start time; a gap > {cfg['evaluation']['episode_gap_seconds']} s "
           f"starts a new episode. Attempted flows count as attack (D1 = {cfg['labels']['attempted_as_attack']}). "
           f"Bins: {size}.\n",
           f"Family episodes: **{len(fam)}**; combined (overlapping merged): **{len(comb)}**.\n",
           f"D3: combined episodes with < {min_flows} attack flows are *small* (reported separately, excluded from "
           f"primary episode recall). Primary: **{int(comb['primary'].sum())}**, small: **{int((~comb['primary']).sum())}**.\n",
           md(per_day), "",
           "## Per family\n", md(per_family), "",
           "`outside_cic`: episodes not fully inside the CIC-page window (all are inside the Engelen windows, see offset check).\n",
           "## Episode sizes (number of flows per episode)\n", md(sizes), "",
           "## Small episodes (< 10 flows)\n", md(small) if len(small) else "None.", "",
           "## Combined episodes\n", md(comb_view), ""]
    (res / "episodes_audit.md").write_text("\n".join(out), encoding="utf-8")
    pd.set_option("display.width", 220)
    print("\n" + per_day.to_string(index=False))
    print("\n" + per_family.to_string(index=False))
    print("\n" + sizes.to_string(index=False))
    print(f"\nsmall episodes (<10 flows): {len(small)}")
    print(small.to_string(index=False))
    print("\n" + comb_view.to_string(index=False))


if __name__ == "__main__":
    main()
