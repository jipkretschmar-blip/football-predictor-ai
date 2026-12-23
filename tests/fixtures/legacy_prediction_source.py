"""Frozen baseline of prediction functions from the original Bundesliga app."""
import math


def bouw_model(data):
    gem_thuis = data["FTHG"].mean()
    gem_uit = data["FTAG"].mean()
    gem = (gem_thuis + gem_uit) / 2
    stats = {}
    for team in sorted(set(data["HomeTeam"]) | set(data["AwayTeam"])):
        thuis = data[data["HomeTeam"] == team]
        uit = data[data["AwayTeam"] == team]
        n = len(thuis) + len(uit)
        voor = thuis["FTHG"].sum() + uit["FTAG"].sum()
        tegen = thuis["FTAG"].sum() + uit["FTHG"].sum()
        stats[team] = {
            "aanval": (voor / n) / gem,
            "verdediging": (tegen / n) / gem,
        }
    return gem_thuis, gem_uit, stats


def poisson_kans(lam, k):
    return math.exp(-lam) * lam ** k / math.factorial(k)


def voorspel(thuis, uit, gem_thuis, gem_uit, stats, max_goals=10):
    lam_h = stats[thuis]["aanval"] * stats[uit]["verdediging"] * gem_thuis
    lam_a = stats[uit]["aanval"] * stats[thuis]["verdediging"] * gem_uit
    p_thuis = p_gelijk = p_uit = 0.0
    beste = (0, 0, 0.0)
    for i in range(max_goals + 1):
        for j in range(max_goals + 1):
            p = poisson_kans(lam_h, i) * poisson_kans(lam_a, j)
            if i > j:
                p_thuis += p
            elif i == j:
                p_gelijk += p
            else:
                p_uit += p
            if p > beste[2]:
                beste = (i, j, p)
    return lam_h, lam_a, p_thuis, p_gelijk, p_uit, beste
